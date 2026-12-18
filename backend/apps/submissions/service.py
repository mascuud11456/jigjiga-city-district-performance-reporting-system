"""
Submission, correction and deletion workflows.

All writes run inside the request transaction. The DB security context is
the caller's own (officer -> own district only, enforced again by RLS);
steps that act on behalf of the system after an approval run under
system_context().
"""
import hashlib
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, connection, transaction
from django.db.models import Avg
from django.utils import timezone

from apps.audit.service import log_event
from apps.catalog.models import Indicator, SystemSettings
from apps.common.dbctx import system_context

from .models import (Attachment, CorrectionRequest, CorrectionStatus, DeletionRequest, DeletionStatus, Submission,
                     SubmissionStatus, SubmissionValue)
from .schedule import EAT, slot_for


class SubmissionError(Exception):
    def __init__(self, code, message, errors=None, status=400):
        super().__init__(message)
        self.code, self.message, self.errors, self.status = code, message, errors or {}, status


# --- validation -----------------------------------------------------------

def form_indicators(form_type):
    return list(Indicator.objects.filter(is_active=True, sector__is_active=True, frequency=form_type)
                .select_related("sector"))


def parse_values(indicators, raw_values):
    """Validate values for the given indicators. Returns {indicator_id: Decimal|None}."""
    by_id = {str(i.id): i for i in indicators}
    errors, parsed = {}, {}
    unknown = [k for k in (raw_values or {}) if str(k) not in by_id]
    if unknown:
        errors["values"] = f"Unknown or inactive indicators for this form: {', '.join(map(str, unknown))}"
    for sid, ind in by_id.items():
        raw = (raw_values or {}).get(sid, (raw_values or {}).get(ind.id))
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            if ind.required:
                errors[sid] = "required"
            parsed[ind.id] = None
            continue
        try:
            value = Decimal(str(raw).strip())
        except InvalidOperation:
            errors[sid] = "invalid_number"
            continue
        if not value.is_finite() or abs(value) >= Decimal("1e14"):
            errors[sid] = "invalid_number"
            continue
        if (ind.min_value is not None and value < ind.min_value) or \
           (ind.max_value is not None and value > ind.max_value):
            errors[sid] = "out_of_range"
            continue
        parsed[ind.id] = value.quantize(Decimal("0.0001"))
    if errors:
        raise SubmissionError("validation", "Validation failed", errors)
    return parsed


INCIDENT_FIELDS = {"when": 40, "type": 120, "location": 200, "description": 1000, "action": 1000,
                   "institution": 200, "status": 20}
INCIDENT_STATUSES = {"OPEN", "IN_PROGRESS", "RESOLVED"}
MAX_INCIDENTS = 50


def remark_keys(indicators):
    """Rows that may carry a remark: indicator codes (target tables) and row codes (matrix sectors)."""
    keys = set()
    for i in indicators:
        layout = i.sector.layout
        if layout == "TARGET_REMARKS":
            keys.add(i.code)
        elif layout == "MATRIX" and i.layout_row:
            keys.add(f"{i.sector.code}:{i.layout_row}")
    return keys


def parse_details(indicators, raw):
    """Validate the structured parts of a report. Unknown keys are dropped; text is trimmed and capped."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise SubmissionError("validation", "Validation failed", {"details": "invalid"})
    out, errors = {}, {}
    allowed = remark_keys(indicators)
    remarks = raw.get("remarks") or {}
    if not isinstance(remarks, dict):
        errors["remarks"] = "invalid"
    else:
        clean = {str(k): str(v).strip()[:500] for k, v in remarks.items()
                 if str(k) in allowed and v is not None and str(v).strip()}
        if clean:
            out["remarks"] = dict(sorted(clean.items()))
    incidents = raw.get("incidents") or []
    if not isinstance(incidents, list) or len(incidents) > MAX_INCIDENTS:
        errors["incidents"] = "invalid"
    else:
        rows = []
        for n, row in enumerate(incidents):
            if not isinstance(row, dict):
                errors[f"incidents.{n}"] = "invalid"
                continue
            item = {f: str(row.get(f) or "").strip()[:limit] for f, limit in INCIDENT_FIELDS.items()}
            if not any(v for f, v in item.items() if f != "status"):
                continue  # blank row
            if not item["type"]:
                errors[f"incidents.{n}.type"] = "required"
            if item["status"] not in INCIDENT_STATUSES:
                item["status"] = "OPEN"
            rows.append(item)
        if rows:
            out["incidents"] = rows
    prepared = str(raw.get("prepared_by") or "").strip()[:120]
    if prepared:
        out["prepared_by"] = prepared
    if errors:
        raise SubmissionError("validation", "Validation failed", errors)
    return out


def outlier_flags(district_id, report_date, values, multiplier):
    """Flag values > multiplier x the district's average over the previous 3 months."""
    start = report_date - timedelta(days=90)
    avgs = dict(
        SubmissionValue.objects.filter(district_id=district_id, report_date__gte=start,
                                       report_date__lt=report_date, submission__is_current=True,
                                       indicator_id__in=list(values), value__isnull=False)
        .values("indicator_id").annotate(a=Avg("value")).values_list("indicator_id", "a")
    )
    flags = {}
    for ind_id, value in values.items():
        avg = avgs.get(ind_id)
        flags[ind_id] = bool(value is not None and avg and avg > 0 and value > Decimal(multiplier) * avg)
    return flags


def content_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
                          .encode()).hexdigest()


def next_receipt(district, report_date):
    """JJG-D{n}-YYYYMMDD-### — sequence per district per report date, serialised by an advisory lock."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [42, district.id])
    prefix = f"JJG-D{district.number}-{report_date:%Y%m%d}-"
    with system_context():  # the sequence must consider every version, whoever reads it
        last = (Submission.objects.filter(receipt_no__startswith=prefix).order_by("-receipt_no")
                .values_list("receipt_no", flat=True).first())
    seq = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{seq:03d}"


def _create_submission(*, district, form_type, report_date, slot, values, flags, comments, challenges, user, now,
                       is_late, version=1, previous=None, client_uuid=None, indicators, details=None):
    receipt = next_receipt(district, report_date)
    required = [i for i in indicators if i.required]
    filled = sum(1 for i in required if values.get(i.id) is not None)
    payload = {
        "district": district.code, "form_type": form_type, "report_date": report_date.isoformat(),
        "slot": slot.key, "version": version, "receipt": receipt,
        "values": {str(k): (str(v) if v is not None else None) for k, v in sorted(values.items())},
        "comments": comments, "challenges": challenges, "submitted_at": now.isoformat(),
        "submitted_by": user.username,
    }
    if details:
        payload["details"] = details  # left out when empty so older receipts still verify
    sub = Submission.objects.create(
        district=district, form_type=form_type, report_date=report_date, slot_key=slot.key, version=version,
        submitted_by=user, submitted_at=now, deadline_at=slot.deadline, is_late=is_late, receipt_no=receipt,
        content_hash=content_hash(payload), comments=comments, challenges=challenges, client_uuid=client_uuid,
        previous=previous, required_expected=len(required), required_filled=filled, details=details or {},
    )
    SubmissionValue.objects.bulk_create([
        SubmissionValue(submission=sub, indicator_id=ind_id, district=district, report_date=report_date,
                        value=val, is_outlier=flags.get(ind_id, False))
        for ind_id, val in values.items()
    ])
    return sub


@transaction.atomic
def submit(user, *, form_type, report_date, raw_values, comments="", challenges="", client_uuid=None,
           upload=None, now=None, request=None, raw_details=None):
    now = now or timezone.now()
    if not user.is_officer or not user.district_id:
        raise SubmissionError("forbidden", "Only district data officers can submit.", status=403)
    district = user.district  # bound to the account – never taken from the request
    cfg = SystemSettings.load()

    if client_uuid and Submission.objects.filter(client_uuid=client_uuid, district=district).exists():
        existing = Submission.objects.get(client_uuid=client_uuid, district=district)
        return existing, {"duplicate_sync": True}

    today = now.astimezone(EAT).date()
    if report_date > today:
        raise SubmissionError("validation", "Report date cannot be in the future.", {"report_date": "future"})
    if report_date < today - timedelta(days=cfg.backfill_days):
        raise SubmissionError("validation", "Report date is too old; use a correction request.",
                              {"report_date": "too_old"})

    slot = slot_for(form_type, report_date, cfg)
    if Submission.objects.filter(district=district, form_type=form_type, slot_key=slot.key, is_current=True).exists():
        raise SubmissionError("duplicate", "Already submitted for this period.", status=409)

    indicators = form_indicators(form_type)
    if not indicators:
        raise SubmissionError("validation", "No active indicators for this form.")
    values = parse_values(indicators, raw_values)
    details = parse_details(indicators, raw_details)
    flags = outlier_flags(district.id, report_date, values, cfg.outlier_multiplier)
    is_late = now > slot.deadline

    try:
        with transaction.atomic():
            sub = _create_submission(district=district, form_type=form_type, report_date=report_date, slot=slot,
                                     values=values, flags=flags, comments=comments.strip()[:5000],
                                     challenges=challenges.strip()[:5000], user=user, now=now, is_late=is_late,
                                     client_uuid=client_uuid, indicators=indicators, details=details)
    except IntegrityError as exc:
        raise SubmissionError("duplicate", "Already submitted for this period.", status=409) from exc

    quota_pct = None
    if upload is not None:
        from .attachments import process_upload

        fields, quota_pct = process_upload(upload, district, user)
        Attachment.objects.create(submission=sub, **fields)

    log_event("SUBMISSION_CREATED", request=request, user=user, obj=sub, district_id=district.id,
              details={"receipt": sub.receipt_no, "hash": sub.content_hash, "late": is_late,
                       "outliers": [k for k, v in flags.items() if v]})
    if quota_pct is not None and quota_pct >= 80:
        from apps.notifications.service import notify_admins

        notify_admins("storage", f"Attachment quota {quota_pct:.0f}% – {district.name_so}",
                      f"District {district.code} has used {quota_pct:.1f}% of its attachment quota.")
    return sub, {"outliers": [k for k, v in flags.items() if v], "late": is_late}


# --- corrections ------------------------------------------------------------

@transaction.atomic
def request_correction(user, submission, reason, request=None):
    if not user.is_officer or submission.district_id != user.district_id:
        raise SubmissionError("forbidden", "Not allowed.", status=403)
    if not submission.is_current:
        raise SubmissionError("validation", "Only the current version can be corrected.")
    if not reason or len(reason.strip()) < 10:
        raise SubmissionError("validation", "Give a reason (at least 10 characters).", {"reason": "too_short"})
    try:
        with transaction.atomic():
            corr = CorrectionRequest.objects.create(submission=submission, district_id=submission.district_id,
                                                    reason=reason.strip()[:2000], requested_by=user)
    except IntegrityError as exc:
        raise SubmissionError("duplicate", "A correction is already open for this submission.", status=409) from exc
    log_event("CORRECTION_REQUESTED", request=request, user=user, obj=corr, details={"receipt": submission.receipt_no})
    return corr


@transaction.atomic
def reopen_correction(admin, corr, request=None):
    if admin.role != "admin":
        raise SubmissionError("forbidden", "Only the System Administrator can reopen.", status=403)
    if corr.status != CorrectionStatus.REQUESTED:
        raise SubmissionError("state", f"Cannot reopen a {corr.status} request.", status=409)
    corr.status, corr.reopened_by, corr.reopened_at = CorrectionStatus.REOPENED, admin, timezone.now()
    corr.save(update_fields=["status", "reopened_by", "reopened_at"])
    log_event("CORRECTION_REOPENED", request=request, user=admin, obj=corr, district_id=corr.district_id)
    return corr


@transaction.atomic
def propose_correction(user, corr, raw_values, comments="", challenges="", request=None, raw_details=None):
    if not user.is_officer or corr.district_id != user.district_id:
        raise SubmissionError("forbidden", "Not allowed.", status=403)
    if corr.status != CorrectionStatus.REOPENED:
        raise SubmissionError("state", "The administrator must reopen the request first.", status=409)
    indicators = form_indicators(corr.submission.form_type)
    values = parse_values(indicators, raw_values)
    corr.proposed_details = None if raw_details is None else parse_details(indicators, raw_details)
    corr.proposed_values = {str(k): (str(v) if v is not None else None) for k, v in values.items()}
    corr.proposed_comments, corr.proposed_challenges = comments.strip()[:5000], challenges.strip()[:5000]
    corr.status, corr.proposed_at = CorrectionStatus.PENDING_APPROVAL, timezone.now()
    corr.save()
    log_event("CORRECTION_PROPOSED", request=request, user=user, obj=corr)
    return corr


@transaction.atomic
def decide_correction(approver, corr, approve: bool, note="", request=None):
    if not approver.can_approve():
        raise SubmissionError("forbidden", "Only the Mayor (or a delegated Deputy Mayor) can approve.", status=403)
    if corr.status != CorrectionStatus.PENDING_APPROVAL:
        raise SubmissionError("state", f"Cannot decide a {corr.status} request.", status=409)
    now = timezone.now()
    corr.decided_by, corr.decided_at, corr.decision_note = approver, now, note.strip()[:2000]
    if not approve:
        corr.status = CorrectionStatus.REJECTED
        corr.save()
        log_event("CORRECTION_REJECTED", request=request, user=approver, obj=corr, district_id=corr.district_id)
        return corr

    old = corr.submission
    with system_context():
        old = Submission.objects.select_for_update().get(pk=old.pk)
        if not old.is_current:
            raise SubmissionError("state", "Submission was already superseded.", status=409)
        indicators = form_indicators(old.form_type)
        values = {int(k): (Decimal(v) if v is not None else None) for k, v in corr.proposed_values.items()}
        flags = outlier_flags(old.district_id, old.report_date, values, SystemSettings.load().outlier_multiplier)
        cfg = SystemSettings.load()
        # Supersede first so the "one current submission per slot" constraint holds.
        Submission.objects.filter(pk=old.pk).update(is_current=False, status=SubmissionStatus.SUPERSEDED,
                                                    superseded_at=now)
        new = _create_submission(
            district=old.district, form_type=old.form_type, report_date=old.report_date,
            slot=slot_for(old.form_type, old.report_date, cfg), values=values, flags=flags,
            comments=corr.proposed_comments or old.comments, challenges=corr.proposed_challenges or old.challenges,
            user=corr.requested_by, now=now, is_late=old.is_late,  # timeliness follows the original submission
            version=old.version + 1, previous=old, indicators=indicators,
            details=old.details if corr.proposed_details is None else corr.proposed_details,
        )
    corr.status, corr.new_submission = CorrectionStatus.APPROVED, new
    corr.save()
    log_event("CORRECTION_APPROVED", request=request, user=approver, obj=corr, district_id=corr.district_id,
              details={"old_receipt": old.receipt_no, "new_receipt": new.receipt_no, "new_hash": new.content_hash})
    return corr


# --- two-person deletion ------------------------------------------------------

@transaction.atomic
def request_deletion(admin, object_type, object_id, reason, request=None):
    if admin.role != "admin":
        raise SubmissionError("forbidden", "Only the System Administrator can request deletion.", status=403)
    if object_type not in ("submission", "attachment"):
        raise SubmissionError("validation", "Unsupported object type.")
    if not reason or len(reason.strip()) < 10:
        raise SubmissionError("validation", "Give a reason (at least 10 characters).")
    req = DeletionRequest.objects.create(object_type=object_type, object_id=object_id, reason=reason.strip(),
                                         requested_by=admin)
    log_event("DELETION_REQUESTED", request=request, user=admin, obj=req,
              details={"object_type": object_type, "object_id": object_id})
    return req


@transaction.atomic
def decide_deletion(mayor, req, approve: bool, request=None):
    from django.conf import settings

    from apps.common import storage

    if mayor.role != "mayor":
        raise SubmissionError("forbidden", "Only the Mayor can approve deletions.", status=403)
    if req.requested_by_id == mayor.pk:
        raise SubmissionError("forbidden", "Requester and approver must be different people.", status=403)
    if req.status != DeletionStatus.PENDING:
        raise SubmissionError("state", "Already decided.", status=409)
    req.decided_by, req.decided_at = mayor, timezone.now()
    if not approve:
        req.status = DeletionStatus.REJECTED
        req.save()
        log_event("DELETION_REJECTED", request=request, user=mayor, obj=req)
        return req
    with system_context():
        if req.object_type == "attachment":
            att = Attachment.objects.get(pk=req.object_id)
            req.snapshot = {"attachment": {"name": att.original_name, "sha256": att.sha256,
                                           "submission": att.submission.receipt_no}}
            storage.backend().delete(settings.S3_BUCKET_ATTACHMENTS, att.storage_key)
            att.delete()
        else:
            sub = Submission.objects.get(pk=req.object_id)
            if sub.version > 1 or sub.corrections.exists() or Attachment.objects.filter(submission=sub).exists():
                raise SubmissionError("state", "Submission has versions, corrections or attachments; "
                                               "remove those first or use a correction.", status=409)
            vals = list(SubmissionValue.objects.filter(submission=sub, report_date=sub.report_date)
                        .values("indicator_id", "value"))
            req.snapshot = {"receipt": sub.receipt_no, "hash": sub.content_hash, "district": sub.district.code,
                            "report_date": sub.report_date.isoformat(),
                            "values": [{"indicator": v["indicator_id"], "value": str(v["value"])} for v in vals]}
            SubmissionValue.objects.filter(submission=sub, report_date=sub.report_date).delete()
            sub.delete()
        req.status = DeletionStatus.APPROVED
        req.save()
    log_event("DELETION_EXECUTED", request=request, user=mayor, obj=req, details=req.snapshot)
    return req
