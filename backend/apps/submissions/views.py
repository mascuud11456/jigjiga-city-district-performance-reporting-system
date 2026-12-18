import json
from datetime import date

from django.conf import settings
from django.core import signing
from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import CanApprove, IsLeadership, IsMayor, IsOfficer, IsSystemAdmin
from apps.audit.service import log_event
from apps.catalog.models import Frequency, Indicator, SystemSettings
from apps.common import storage
from apps.common.dbctx import system_context
from apps.common.ethcal import to_ethiopian
from apps.common.i18n import t

from . import service
from .attachments import AttachmentError
from .models import Attachment, CorrectionRequest, DeletionRequest, Submission, SubmissionValue
from .schedule import EAT, slot_for

DOWNLOAD_SALT = "jca.download"


def _error(exc: service.SubmissionError, lang="so"):
    detail = t("err.duplicate", lang) if exc.code == "duplicate" else exc.message
    return Response({"detail": detail, "code": exc.code, "errors": exc.errors}, status=exc.status)


def guard_district(request, model, pk, district_field="district_id"):
    """
    Return the object if the caller may see it. For officers, an object that
    exists but belongs to another district is a 403 (and is audited) – not a 404.
    """
    obj = model.objects.filter(pk=pk).first()
    if obj is not None:
        return obj
    with system_context():
        other = model.objects.filter(pk=pk).values_list(district_field, flat=True).first()
    if other is not None:
        log_event("CROSS_DISTRICT_DENIED", request=request, outcome="DENIED", object_type=model.__name__,
                  object_id=pk, details={"target_district": other})
        raise PermissionDenied(t("err.forbidden", getattr(request.user, "language", "so")))
    raise Http404


def eth(d: date):
    e = to_ethiopian(d)
    return {"iso": e.iso(), "label_so": e.format("so"), "label_am": e.format("am"), "label_en": e.format("en")}


def receipt_payload(s: Submission):
    return {
        "id": s.id, "receipt_no": s.receipt_no, "form_type": s.form_type, "report_date": s.report_date,
        "report_date_ethiopian": eth(s.report_date), "slot": s.slot_key, "version": s.version,
        "is_current": s.is_current, "status": s.status, "submitted_at": s.submitted_at, "deadline_at": s.deadline_at,
        "is_late": s.is_late, "content_hash": s.content_hash, "district": s.district.code,
        "required_filled": s.required_filled, "required_expected": s.required_expected,
    }


# --- Officer ------------------------------------------------------------------

def day_targets(indicators, district_id, day, cfg):
    """Target of each indicator for one day (the "Daily Target" column), or None."""
    from apps.analytics.evaluation import resolve_target
    from apps.catalog.models import Target
    from apps.common import periods as P

    with system_context():  # targets are configuration, read for the caller's own district only
        targets = {(t.indicator_id, t.district_id, t.period_key): (t.value, t.per_day)
                   for t in Target.objects.filter(district_id=district_id, indicator__in=indicators)}
    period = P.period_for(day, P.DAY)
    return {i.id: resolve_target(period, i, district_id, targets, cfg, day) for i in indicators}


def sectors_payload(indicators, targets=None):
    """Indicators grouped by sector, with each sector's layout for the report form."""
    out = {}
    for i in indicators:
        sec = i.sector
        if sec.code not in out:
            out[sec.code] = {"code": sec.code, "name_so": sec.name_so, "name_am": sec.name_am,
                             "name_en": sec.name_en, "layout": sec.layout, "layout_meta": sec.layout_meta or {},
                             "indicators": []}
        target = (targets or {}).get(i.id)
        out[sec.code]["indicators"].append({
            "id": i.id, "code": i.code, "name_so": i.name_so, "name_am": i.name_am, "name_en": i.name_en,
            "unit": i.unit, "required": i.required, "min_value": i.min_value, "max_value": i.max_value,
            "direction": i.direction, "row": i.layout_row, "col": i.layout_col,
            "target": None if target is None else str(target),
        })
    return list(out.values())


class FormView(APIView):
    """Indicators of a form (DAILY/WEEKLY/MONTHLY) for the officer's own district."""

    permission_classes = [IsOfficer]

    def get(self, request):
        form_type = request.query_params.get("form_type", Frequency.DAILY)
        if form_type not in Frequency.values:
            return Response({"detail": "Invalid form type"}, status=400)
        cfg = SystemSettings.load()
        today = timezone.now().astimezone(EAT).date()
        try:
            day = date.fromisoformat(request.query_params["date"]) if request.query_params.get("date") else today
        except ValueError:
            return Response({"detail": "Invalid date"}, status=400)
        slot = slot_for(form_type, today, cfg)
        current = Submission.objects.filter(district_id=request.user.district_id, form_type=form_type,
                                            slot_key=slot.key, is_current=True).first()
        indicators = service.form_indicators(form_type)
        targets = day_targets(indicators, request.user.district_id, day, cfg) if form_type == Frequency.DAILY \
            else {}
        available = sorted(set(Indicator.objects.filter(is_active=True, sector__is_active=True)
                               .values_list("frequency", flat=True)),
                           key=lambda f: Frequency.values.index(f))
        user = request.user
        return Response({
            "form_type": form_type, "district": user.district.code, "today": today,
            "today_ethiopian": eth(today), "slot": slot.key, "deadline": slot.deadline,
            "already_submitted": bool(current), "receipt_no": current.receipt_no if current else None,
            "backfill_days": cfg.backfill_days, "available_forms": available,
            "prepared_by": user.get_full_name() or user.username,
            "sectors": sectors_payload(indicators, targets),
            "indicators": [{
                "id": i.id, "code": i.code, "sector": {"code": i.sector.code, "name_so": i.sector.name_so,
                                                       "name_am": i.sector.name_am, "name_en": i.sector.name_en},
                "name_so": i.name_so, "name_am": i.name_am, "name_en": i.name_en, "unit": i.unit,
                "required": i.required, "min_value": i.min_value, "max_value": i.max_value,
            } for i in indicators],
        })


class SubmitView(APIView):
    permission_classes = [IsOfficer]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def post(self, request):
        data = request.data
        if "payload" in data:  # multipart: JSON payload + optional attachment
            try:
                data = json.loads(data["payload"])
            except (TypeError, ValueError):
                return Response({"detail": "Invalid payload"}, status=400)
        try:
            report_date = date.fromisoformat(str(data.get("report_date", "")))
        except ValueError:
            return Response({"detail": "Invalid report_date", "errors": {"report_date": "invalid"}}, status=400)
        form_type = data.get("form_type", Frequency.DAILY)
        if form_type not in Frequency.values:
            return Response({"detail": "Invalid form type"}, status=400)
        if "district" in data or "district_id" in data:
            log_event("DISTRICT_OVERRIDE_ATTEMPT", request=request, outcome="DENIED",
                      details={"sent": str(data.get("district") or data.get("district_id"))[:20]})
        try:
            sub, info = service.submit(
                request.user, form_type=form_type, report_date=report_date, raw_values=data.get("values") or {},
                comments=str(data.get("comments", "")), challenges=str(data.get("challenges", "")),
                client_uuid=data.get("client_uuid") or None, upload=request.FILES.get("attachment"),
                request=request, raw_details=data.get("details"),
            )
        except service.SubmissionError as exc:
            return _error(exc, request.user.language)
        except AttachmentError as exc:
            return Response({"detail": str(exc), "code": "attachment"}, status=400)
        warnings = [t("msg.outlier", request.user.language)] if info.get("outliers") else []
        return Response({"receipt": receipt_payload(sub), "warnings": warnings, **info},
                        status=status.HTTP_200_OK if info.get("duplicate_sync") else status.HTTP_201_CREATED)


class MySubmissionsView(APIView):
    """Officer: own district's submission status and receipts only (no values)."""

    permission_classes = [IsOfficer]

    def get(self, request):
        qs = Submission.objects.filter(district_id=request.user.district_id).select_related("district")[:200]
        return Response([receipt_payload(s) for s in qs])


class ReceiptView(APIView):
    permission_classes = [IsOfficer | IsLeadership]

    def get(self, request, pk):
        sub = guard_district(request, Submission, pk)
        log_event("RECEIPT_VIEW", request=request, obj=sub)
        return Response(receipt_payload(sub))


class CorrectionCreateView(APIView):
    permission_classes = [IsOfficer]

    def post(self, request, pk):
        sub = guard_district(request, Submission, pk)
        try:
            corr = service.request_correction(request.user, sub, str(request.data.get("reason", "")), request)
        except service.SubmissionError as exc:
            return _error(exc, request.user.language)
        return Response(correction_payload(corr), status=201)


def correction_payload(c: CorrectionRequest, with_values=False):
    data = {
        "id": c.id, "submission": c.submission_id, "receipt_no": c.submission.receipt_no,
        "district": c.district_id, "status": c.status, "reason": c.reason, "requested_at": c.requested_at,
        "reopened_at": c.reopened_at, "proposed_at": c.proposed_at, "decided_at": c.decided_at,
        "decision_note": c.decision_note,
        "new_receipt_no": c.new_submission.receipt_no if c.new_submission_id else None,
    }
    if with_values:
        data["proposed_values"] = c.proposed_values
    return data


class MyCorrectionsView(APIView):
    permission_classes = [IsOfficer]

    def get(self, request):
        qs = CorrectionRequest.objects.filter(district_id=request.user.district_id).select_related(
            "submission", "new_submission")
        return Response([correction_payload(c) for c in qs])


class CorrectionProposeView(APIView):
    permission_classes = [IsOfficer]

    def post(self, request, pk):
        corr = guard_district(request, CorrectionRequest, pk)
        try:
            corr = service.propose_correction(request.user, corr, request.data.get("values") or {},
                                              str(request.data.get("comments", "")),
                                              str(request.data.get("challenges", "")), request,
                                              raw_details=request.data.get("details"))
        except service.SubmissionError as exc:
            return _error(exc, request.user.language)
        return Response(correction_payload(corr))


# --- Leadership -------------------------------------------------------------

def submission_detail(s: Submission):
    values = list(SubmissionValue.objects.filter(submission=s, report_date=s.report_date)
                  .select_related("indicator", "indicator__sector").order_by("indicator__sector__order",
                                                                             "indicator__order"))
    indicators = [v.indicator for v in values]
    targets = day_targets(indicators, s.district_id, s.report_date, SystemSettings.load()) \
        if s.form_type == Frequency.DAILY else {}
    return {
        **receipt_payload(s), "comments": s.comments, "challenges": s.challenges, "details": s.details or {},
        "district_name": {"so": s.district.name_so, "am": s.district.name_am, "en": s.district.name_en},
        "sectors": sectors_payload(indicators, targets),
        "submitted_by": s.submitted_by.get_full_name() or s.submitted_by.username,
        "values": [{"indicator_id": v.indicator_id, "code": v.indicator.code, "name_so": v.indicator.name_so,
                    "name_am": v.indicator.name_am, "name_en": v.indicator.name_en, "unit": v.indicator.unit,
                    "sector": v.indicator.sector.code, "value": v.value, "is_outlier": v.is_outlier} for v in values],
        "attachments": [{"id": a.id, "name": a.original_name, "content_type": a.content_type,
                         "size_bytes": a.size_bytes} for a in s.attachments.all()],
    }


class SubmissionListView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        qs = Submission.objects.select_related("district")
        p = request.query_params
        if p.get("district"):
            qs = qs.filter(district_id=p["district"])
        if p.get("form_type"):
            qs = qs.filter(form_type=p["form_type"])
        try:
            if p.get("date_from"):
                qs = qs.filter(report_date__gte=date.fromisoformat(p["date_from"]))
            if p.get("date_to"):
                qs = qs.filter(report_date__lte=date.fromisoformat(p["date_to"]))
        except ValueError:
            return Response({"detail": "Invalid date"}, status=400)
        if p.get("include_superseded") != "1":
            qs = qs.filter(is_current=True)
        log_event("SUBMISSIONS_LIST_VIEW", request=request, details=dict(p.items()))
        return Response([receipt_payload(s) for s in qs[:500]])


class SubmissionDetailView(APIView):
    """Submitted values: Mayor, Deputy Mayor and Administrator only (officers get 403)."""

    permission_classes = [IsLeadership]

    def get(self, request, pk):
        sub = guard_district(request, Submission, pk)
        log_event("SUBMISSION_VIEW", request=request, obj=sub, district_id=sub.district_id)
        return Response(submission_detail(sub))


class AttachmentLinkView(APIView):
    permission_classes = [IsLeadership]

    def post(self, request, pk):
        att = guard_district(request, Attachment, pk)
        token = signing.dumps({"k": "att", "id": att.id, "u": request.user.id}, salt=DOWNLOAD_SALT)
        log_event("ATTACHMENT_LINK_ISSUED", request=request, obj=att)
        return Response({"url": f"/api/files/{token}/", "expires_in": settings.DOWNLOAD_LINK_TTL_SECONDS})


class CorrectionListView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        qs = CorrectionRequest.objects.select_related("submission", "new_submission")
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response([correction_payload(c, with_values=True) for c in qs[:300]])


class CorrectionReopenView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        corr = guard_district(request, CorrectionRequest, pk)
        try:
            return Response(correction_payload(service.reopen_correction(request.user, corr, request)))
        except service.SubmissionError as exc:
            return _error(exc)


class CorrectionDecideView(APIView):
    permission_classes = [CanApprove]

    def post(self, request, pk):
        corr = guard_district(request, CorrectionRequest, pk)
        try:
            corr = service.decide_correction(request.user, corr, bool(request.data.get("approve")),
                                             str(request.data.get("note", "")), request)
        except service.SubmissionError as exc:
            return _error(exc)
        return Response(correction_payload(corr, with_values=True))


def deletion_payload(d):
    return {"id": d.id, "object_type": d.object_type, "object_id": d.object_id, "reason": d.reason,
            "status": d.status, "requested_by": d.requested_by.username, "requested_at": d.requested_at,
            "decided_by": d.decided_by.username if d.decided_by_id else None, "decided_at": d.decided_at}


class DeletionRequestView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        return Response([deletion_payload(d) for d in DeletionRequest.objects.select_related(
            "requested_by", "decided_by").order_by("-requested_at")[:200]])

    def post(self, request):
        try:
            req = service.request_deletion(request.user, str(request.data.get("object_type", "")),
                                           int(request.data.get("object_id", 0)),
                                           str(request.data.get("reason", "")), request)
        except (TypeError, ValueError):
            return Response({"detail": "Invalid request"}, status=400)
        except service.SubmissionError as exc:
            return _error(exc)
        return Response(deletion_payload(req), status=201)


class DeletionDecideView(APIView):
    permission_classes = [IsMayor]

    def post(self, request, pk):
        req = DeletionRequest.objects.filter(pk=pk).first()
        if not req:
            raise Http404
        try:
            req = service.decide_deletion(request.user, req, bool(request.data.get("approve")), request)
        except service.SubmissionError as exc:
            return _error(exc)
        return Response(deletion_payload(req))


# --- Signed downloads (attachments and reports) -----------------------------

class SignedDownloadView(APIView):
    """GET /api/files/<token>/ – link is bound to the requesting user and expires after 10 minutes."""

    permission_classes = [IsLeadership]

    def get(self, request, token):
        try:
            data = signing.loads(token, salt=DOWNLOAD_SALT, max_age=settings.DOWNLOAD_LINK_TTL_SECONDS)
        except signing.SignatureExpired:
            log_event("DOWNLOAD_LINK_EXPIRED", request=request, outcome="DENIED")
            return Response({"detail": "Link expired", "code": "link_expired"}, status=410)
        except signing.BadSignature:
            log_event("DOWNLOAD_LINK_INVALID", request=request, outcome="DENIED")
            raise PermissionDenied("Invalid link")
        if data.get("u") != request.user.id:
            log_event("DOWNLOAD_LINK_WRONG_USER", request=request, outcome="DENIED")
            raise PermissionDenied("Link issued to another user")
        if data.get("k") == "att":
            att = Attachment.objects.filter(pk=data["id"]).first()
            if not att:
                raise Http404
            body, ctype = storage.get_decrypted(settings.S3_BUCKET_ATTACHMENTS, att.storage_key), att.content_type
            name = att.original_name.rsplit(".", 1)[0] + "." + ("pdf" if ctype == "application/pdf" else "webp")
            obj = att
        elif data.get("k") == "rep":
            from apps.reports.models import ReportFile
            from apps.reports.render import CONTENT_TYPES

            rf = ReportFile.objects.filter(pk=data["id"]).select_related("report").first()
            if not rf:
                raise Http404
            body = storage.get_decrypted(settings.S3_BUCKET_REPORTS, rf.storage_key)
            ctype, name, obj = CONTENT_TYPES[rf.fmt], f"{rf.report.ref_no.replace('/', '-')}.{rf.fmt}", rf
        else:
            raise PermissionDenied("Invalid link")
        log_event("FILE_DOWNLOAD", request=request, obj=obj)
        resp = HttpResponse(body, content_type=ctype)
        resp["Content-Disposition"] = f'attachment; filename="{name}"'
        return resp
