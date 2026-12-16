from django.conf import settings

from .dbctx import clear_db_context, context_for_user, set_db_context


class SecurityHeadersMiddleware:
    """CSP and hardening headers (Nginx sets them too; this is defence in depth)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.setdefault("X-Content-Type-Options", "nosniff")
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "no-store"
            response["Pragma"] = "no-cache"
        return response


class DBSecurityContextMiddleware:
    """Bind the authenticated user's role/district to the DB connection for RLS."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        verified = bool(user and user.is_authenticated and user.is_verified())
        if verified and user.is_active:
            set_db_context(*context_for_user(user))
        else:
            clear_db_context()
        try:
            return self.get_response(request)
        finally:
            clear_db_context()
