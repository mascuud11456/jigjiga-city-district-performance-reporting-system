from datetime import datetime

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.service import log_event

from .models import Role, User
from .permissions import IsMayor


class DelegationView(APIView):
    """Mayor delegates approval rights to a Deputy Mayor until a given time (or revokes them)."""

    permission_classes = [IsMayor]

    def get(self, request):
        now = timezone.now()
        return Response([{
            "id": u.id, "username": u.username, "name": u.get_full_name() or u.username,
            "delegated_until": u.approval_delegated_until,
            "active": bool(u.approval_delegated_until and u.approval_delegated_until > now),
        } for u in User.objects.filter(role=Role.DEPUTY_MAYOR, is_active=True).order_by("username")])

    def post(self, request):
        deputy = User.objects.filter(pk=request.data.get("deputy_id"), role=Role.DEPUTY_MAYOR, is_active=True).first()
        if not deputy:
            return Response({"detail": "Deputy Mayor not found"}, status=404)
        until = request.data.get("until")
        if until:
            try:
                until = datetime.fromisoformat(until)
            except ValueError:
                return Response({"detail": "Invalid date"}, status=400)
            if timezone.is_naive(until):
                until = timezone.make_aware(until)
            if until <= timezone.now():
                return Response({"detail": "Must be in the future"}, status=400)
        deputy.approval_delegated_until = until or None
        deputy.approval_delegated_by = request.user if until else None
        deputy.save(update_fields=["approval_delegated_until", "approval_delegated_by"])
        log_event("DELEGATION_SET" if until else "DELEGATION_REVOKED", request=request, obj=deputy,
                  details={"until": str(until) if until else None})
        return Response({"deputy": deputy.username, "delegated_until": deputy.approval_delegated_until})
