from rest_framework import exceptions, status
from rest_framework.views import exception_handler

from apps.audit.service import log_event


def audited_exception_handler(exc, context):
    """Every denied attempt -> HTTP 403 + an audit entry (spec §1)."""
    response = exception_handler(exc, context)
    if isinstance(exc, (exceptions.PermissionDenied, exceptions.NotAuthenticated,
                        exceptions.AuthenticationFailed)):
        request = context.get("request")
        view = context.get("view")
        log_event("ACCESS_DENIED", request=request, outcome="DENIED",
                  details={"view": view.__class__.__name__ if view else "", "method": request.method,
                           "reason": str(exc.detail)[:200]})
        if response is not None:
            response.status_code = status.HTTP_403_FORBIDDEN
    return response
