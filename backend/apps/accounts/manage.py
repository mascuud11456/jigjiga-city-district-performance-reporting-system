"""Account management for the System Administrator, the Mayor and the Deputy Mayor.

Rules:
* The Mayor and the Deputy Mayor manage district officer accounts only.
* The System Administrator manages every account.
* Nobody uses these actions on their own account (use "change password" instead).
* Accounts are never deleted – they are deactivated, so submissions and the audit trail keep
  their author. A deactivated account cannot log in and its open sessions stop working.
* Every action is written to the audit log (never the password itself).
"""
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django_otp.plugins.otp_email.models import EmailDevice
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.service import log_event
from apps.catalog.models import District

from .models import Role, User
from .permissions import _verified

MANAGERS = (Role.ADMIN, Role.MAYOR, Role.DEPUTY_MAYOR)


class IsAccountManager(BasePermission):
    def has_permission(self, request, view):
        return _verified(request.user) and request.user.role in MANAGERS


def _creatable_roles(actor):
    return [r.value for r in Role] if actor.role == Role.ADMIN else [Role.OFFICER.value]


def _can_manage(actor, target):
    if actor.pk == target.pk:
        return False
    return actor.role == Role.ADMIN or target.role == Role.OFFICER


def _district_payload(d):
    return {"id": d.id, "number": d.number, "name": {"so": d.name_so, "am": d.name_am, "en": d.name_en}}


def _payload(actor, u, enrolled):
    return {
        "id": u.id, "username": u.username, "first_name": u.first_name, "last_name": u.last_name,
        "role": u.role, "is_active": u.is_active, "locked": u.is_locked(),
        "mfa_enrolled": u.id in enrolled,
        "last_login": u.last_login.isoformat() if u.last_login else None,
        "district": _district_payload(u.district) if u.district_id else None,
        "can_manage": _can_manage(actor, u),
    }


def _errors(exc):
    return " ".join(exc.messages)


def _clean_username(username, exclude_pk=None):
    username = (username or "").strip().lower()
    if not username:
        return None, "Username is required."
    try:
        UnicodeUsernameValidator()(username)
    except ValidationError as exc:
        return None, _errors(exc)
    if len(username) > 150:
        return None, "Username is too long."
    if User.objects.filter(username__iexact=username).exclude(pk=exclude_pk).exists():
        return None, "This username is already in use."
    return username, None


def _district(value):
    try:
        return District.objects.filter(pk=int(value), is_active=True).first()
    except (TypeError, ValueError):
        return None


class AccountListView(APIView):
    permission_classes = [IsAccountManager]

    def get(self, request):
        users = list(User.objects.select_related("district").order_by("role", "district__number", "username"))
        enrolled = set(TOTPDevice.objects.filter(confirmed=True).values_list("user_id", flat=True))
        return Response({
            "users": [_payload(request.user, u, enrolled) for u in users],
            "districts": [_district_payload(d) for d in District.objects.filter(is_active=True)],
            "creatable_roles": _creatable_roles(request.user),
        })

    @transaction.atomic
    def post(self, request):
        """Create an account. Mayor/Deputy: district officers only."""
        role = str(request.data.get("role") or Role.OFFICER)
        if role not in _creatable_roles(request.user):
            return Response({"detail": "You may not create this kind of account."}, status=403)
        username, err = _clean_username(request.data.get("username"))
        if err:
            return Response({"detail": err, "field": "username"}, status=400)
        district = None
        if role == Role.OFFICER:
            district = _district(request.data.get("district"))
            if not district:
                return Response({"detail": "Choose the district.", "field": "district"}, status=400)
        user = User(username=username, role=role, district=district, is_staff=role == Role.ADMIN,
                    first_name=str(request.data.get("first_name", ""))[:150],
                    last_name=str(request.data.get("last_name", ""))[:150])
        password = str(request.data.get("password", ""))
        try:
            validate_password(password, user)
        except ValidationError as exc:
            return Response({"detail": _errors(exc), "field": "password"}, status=400)
        user.set_password(password)
        user.password_changed_at = timezone.now()
        user.save()
        log_event("USER_CREATED", request=request, obj=user, district_id=user.district_id,
                  details={"username": user.username, "role": role})
        return Response(_payload(request.user, user, set()), status=201)


class AccountActionView(APIView):
    """POST {action: reset_mfa | set_password | deactivate | activate | unlock | update, ...}"""

    permission_classes = [IsAccountManager]

    @transaction.atomic
    def post(self, request, pk):
        target = User.objects.select_for_update().filter(pk=pk).first()
        if not target:
            return Response({"detail": "Account not found."}, status=404)
        if not _can_manage(request.user, target):
            log_event("ACCESS_DENIED", request=request, outcome="DENIED", obj=target,
                      details={"what": "account_action"})
            return Response({"detail": "You may not change this account."}, status=403)
        action = str(request.data.get("action", ""))
        details = {"username": target.username}

        if action == "reset_mfa":
            TOTPDevice.objects.filter(user=target).delete()
            EmailDevice.objects.filter(user=target).delete()
            event = "MFA_RESET"
        elif action == "set_password":
            password = str(request.data.get("password", ""))
            try:
                validate_password(password, target)
            except ValidationError as exc:
                return Response({"detail": _errors(exc), "field": "password"}, status=400)
            target.set_password(password)  # also ends the account's open sessions
            target.password_changed_at = timezone.now()
            target.failed_login_count = 0
            target.locked_until = None
            target.save()
            event = "PASSWORD_RESET_BY_MANAGER"
        elif action in ("deactivate", "activate"):
            target.is_active = action == "activate"
            target.save(update_fields=["is_active"])
            event = "USER_ACTIVATED" if target.is_active else "USER_DEACTIVATED"
        elif action == "unlock":
            target.failed_login_count = 0
            target.locked_until = None
            target.save(update_fields=["failed_login_count", "locked_until"])
            event = "ACCOUNT_UNLOCKED"
        elif action == "update":
            changes = {}
            if "username" in request.data:
                username, err = _clean_username(request.data.get("username"), exclude_pk=target.pk)
                if err:
                    return Response({"detail": err, "field": "username"}, status=400)
                if username != target.username:
                    changes["username"] = [target.username, username]
                    target.username = username
            if target.role == Role.OFFICER and "district" in request.data:
                district = _district(request.data.get("district"))
                if not district:
                    return Response({"detail": "Choose the district.", "field": "district"}, status=400)
                if district.id != target.district_id:
                    changes["district"] = [target.district_id, district.id]
                    target.district = district
            for f in ("first_name", "last_name"):
                if f in request.data:
                    target_value = str(request.data.get(f) or "")[:150]
                    if target_value != getattr(target, f):
                        changes[f] = True
                        setattr(target, f, target_value)
            target.save()
            details["changes"] = changes
            event = "USER_UPDATED"
        else:
            return Response({"detail": "Unknown action."}, status=400)

        log_event(event, request=request, obj=target, district_id=target.district_id, details=details)
        enrolled = set(TOTPDevice.objects.filter(user=target, confirmed=True).values_list("user_id", flat=True))
        return Response(_payload(request.user, target, enrolled))
