import time

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse

from apps.audit.service import client_ip, log_event

from .models import Role


class IdleTimeoutMiddleware:
    """Server-side 15-minute inactivity timeout (in addition to the sliding cookie expiry)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        now = time.time()
        session = request.session
        last = session.get("last_activity")
        timed_out = last is not None and now - last > settings.IDLE_TIMEOUT_SECONDS
        if timed_out:
            user = request.user if request.user.is_authenticated else None
            if user:
                log_event("SESSION_TIMEOUT", request=request, user=user)
            logout(request)  # flushes the session
            if request.path.startswith("/api/"):
                return JsonResponse({"detail": "Session expired", "code": "session_expired"}, status=401)
        elif request.user.is_authenticated or session.get("pre_mfa_user"):
            session["last_activity"] = now
        return self.get_response(request)


class AdminIPAllowlistMiddleware:
    """Optional: restrict System Administrator accounts and /admin/ to an IP allowlist."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        allow = settings.ADMIN_IP_ALLOWLIST
        if allow:
            is_admin = request.user.is_authenticated and getattr(request.user, "role", None) == Role.ADMIN
            if (is_admin or request.path.startswith("/admin/")) and client_ip(request) not in allow:
                log_event("ADMIN_IP_BLOCKED", request=request, outcome="DENIED")
                return JsonResponse({"detail": "Forbidden"}, status=403)
        return self.get_response(request)
