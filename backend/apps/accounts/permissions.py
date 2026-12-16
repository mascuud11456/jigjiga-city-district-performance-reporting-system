from rest_framework.permissions import BasePermission

from .models import Role


def _verified(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_verified())


class IsVerifiedUser(BasePermission):
    """Authenticated with password AND a second factor (django-otp)."""

    def has_permission(self, request, view):
        return _verified(request.user)


class IsLeadership(BasePermission):
    """Mayor, Deputy Mayor, System Administrator – the only roles that may read submitted data."""

    def has_permission(self, request, view):
        return _verified(request.user) and request.user.role in (Role.MAYOR, Role.DEPUTY_MAYOR, Role.ADMIN)


class IsOfficer(BasePermission):
    def has_permission(self, request, view):
        return _verified(request.user) and request.user.role == Role.OFFICER and request.user.district_id is not None


class IsSystemAdmin(BasePermission):
    def has_permission(self, request, view):
        return _verified(request.user) and request.user.role == Role.ADMIN


class IsMayor(BasePermission):
    def has_permission(self, request, view):
        return _verified(request.user) and request.user.role == Role.MAYOR


class CanApprove(BasePermission):
    """Mayor, or Deputy Mayor while delegated by the Mayor."""

    def has_permission(self, request, view):
        return _verified(request.user) and request.user.can_approve()
