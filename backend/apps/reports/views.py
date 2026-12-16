import uuid
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import CanApprove, IsLeadership
from apps.audit.service import log_event
from apps.common import crypto, periods as P, storage
from apps.common.dbctx import system_context
from apps.common.i18n import norm_lang
from apps.submissions.views import DOWNLOAD_SALT

from .builder import ReportError, create_report
from .models import ALLOWED_FORMATS, Report, ReportFile, ReportKind, ReportStatus
from .render import RENDERERS, RenderContext


def report_payload(r: Report):
    return {"id": r.id, "ref_no": r.ref_no, "kind": r.kind, "period_key": r.period_key,
            "period_label": r.data.get("period", {}).get("label"), "district_id": r.district_id,
            "language": r.language, "status": r.status, "created_at": r.created_at,
            "created_by": r.created_by.get_full_name() or r.created_by.username,
            "approved_by": (r.approved_by.get_full_name() or r.approved_by.username) if r.approved_by_id else None,
            "approved_at": r.approved_at, "content_hash": r.content_hash,
            "formats": sorted(ALLOWED_FORMATS[r.kind])}


def generate_file(report: Report, fmt: str, user, official=False) -> ReportFile:
    """Render and store (encrypted). Personal copies are cached 30 days; official copies are kept forever."""
    if fmt not in ALLOWED_FORMATS[report.kind]:
        raise ReportError(f"{fmt.upper()} is not available for {report.kind} reports")
    if not official:
        cached = ReportFile.objects.filter(report=report, fmt=fmt, generated_for=user, is_official=False,
                                           expires_at__gt=timezone.now()).first()
        if cached:
            return cached
    name = (user.get_full_name() or user.username) if user else "—"
    ctx = RenderContext(report=report, downloader=name,
                        downloaded_at=timezone.localtime().strftime("%Y-%m-%d %H:%M EAT"), official=official)
    data = RENDERERS[fmt](ctx)
    key = f"{'official' if official else 'cache'}/{report.ref_no.replace('/', '-')}/{uuid.uuid4().hex}.{fmt}"
    storage.put_encrypted(settings.S3_BUCKET_REPORTS, key, data)
    return ReportFile.objects.create(
        report=report, fmt=fmt, storage_key=key, size_bytes=len(data), sha256=crypto.sha256_hex(data),
        generated_for=user, is_official=official,
        expires_at=None if official else timezone.now() + timedelta(days=settings.REPORT_CACHE_DAYS))


class ReportListCreateView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        qs = Report.objects.select_related("created_by", "approved_by")
        if request.query_params.get("kind"):
            qs = qs.filter(kind=request.query_params["kind"])
        return Response([report_payload(r) for r in qs[:200]])

    def post(self, request):
        kind = str(request.data.get("kind", ""))
        if kind not in ReportKind.values:
            return Response({"detail": "Invalid report kind"}, status=400)
        try:
            period = P.parse_key(str(request.data.get("period", "")))
        except ValueError:
            return Response({"detail": "Invalid period"}, status=400)
        lang = norm_lang(request.data.get("language") or request.user.language)
        try:
            with system_context():
                report = create_report(request.user, kind, period, lang,
                                       district_id=request.data.get("district") or None,
                                       district_ids=request.data.get("districts") or None)
        except ReportError as exc:
            return Response({"detail": str(exc)}, status=400)
        log_event("REPORT_CREATED", request=request, obj=report, details={"ref": report.ref_no, "kind": kind,
                                                                          "period": period.key})
        return Response(report_payload(report), status=201)


class ReportExportView(APIView):
    """One-click export: renders (or reuses the cached copy) and returns a 10-minute signed link."""

    permission_classes = [IsLeadership]

    def post(self, request, pk):
        report = Report.objects.filter(pk=pk).first()
        if not report:
            raise Http404
        fmt = str(request.data.get("format", "pdf")).lower()
        try:
            rf = generate_file(report, fmt, request.user)
        except ReportError as exc:
            return Response({"detail": str(exc)}, status=400)
        token = signing.dumps({"k": "rep", "id": rf.id, "u": request.user.id}, salt=DOWNLOAD_SALT)
        log_event("REPORT_EXPORTED", request=request, obj=report, details={"format": fmt, "file": rf.id})
        return Response({"url": f"/api/files/{token}/", "expires_in": settings.DOWNLOAD_LINK_TTL_SECONDS,
                         "format": fmt, "size_bytes": rf.size_bytes})


class ReportApproveView(APIView):
    """Mayor (or delegated Deputy) approves: official copies are generated and kept permanently."""

    permission_classes = [CanApprove]

    @transaction.atomic
    def post(self, request, pk):
        report = Report.objects.select_for_update().filter(pk=pk).first()
        if not report:
            raise Http404
        if report.status == ReportStatus.APPROVED:
            return Response({"detail": "Already approved"}, status=409)
        report.status, report.approved_by, report.approved_at = ReportStatus.APPROVED, request.user, timezone.now()
        report.save(update_fields=["status", "approved_by", "approved_at"])
        files = [generate_file(report, fmt, request.user, official=True) for fmt in sorted(ALLOWED_FORMATS[report.kind])]
        log_event("REPORT_APPROVED", request=request, obj=report,
                  details={"ref": report.ref_no, "hash": report.content_hash, "files": [f.sha256 for f in files]})
        from apps.notifications.service import notify_leaders

        notify_leaders("report_ready", f"Warbixin la ansixiyay: {report.ref_no}",
                       f"{report.data.get('title')} – {report.data.get('period', {}).get('label')}")
        return Response(report_payload(report))


@require_GET
def verify_page(request, token):
    """Public authenticity check reached from the QR code. Shows metadata only – never report data."""
    with system_context():
        report = Report.objects.filter(verify_token=token).select_related("approved_by").first()
    log_event("REPORT_VERIFY", request=request, outcome="SUCCESS" if report else "NOT_FOUND",
              details={"token": token[:32]})
    return render(request, "reports/verify.html", {"report": report}, status=200 if report else 404)
