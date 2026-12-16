from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLeadership

from .models import AuditLog
from .service import log_event, verify_chain


class AuditLogView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        q = request.query_params
        qs = AuditLog.objects.all().order_by("-id")
        for f in ("action", "username", "outcome"):
            if q.get(f):
                qs = qs.filter(**{f: q[f]})
        if q.get("district"):
            qs = qs.filter(district_id=q["district"])
        log_event("AUDIT_VIEW", request=request, details=dict(q.items()))
        return Response([{
            "id": a.id, "at": a.created_at, "user": a.username, "role": a.role, "district_id": a.district_id,
            "action": a.action, "outcome": a.outcome, "object": f"{a.object_type}:{a.object_id}".strip(":"),
            "ip": a.ip, "path": a.path, "details": a.details, "hash": a.hash,
        } for a in qs[: min(int(q.get("limit", 200)), 1000)]])


class AuditVerifyView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        ok, bad = verify_chain()
        return Response({"ok": ok, "first_bad_id": bad})
