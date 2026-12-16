"""
Login flow:  POST /api/auth/login/      username + password  -> pre-MFA session
             POST /api/auth/mfa/setup/  first login: create TOTP device, return QR
             POST /api/auth/mfa/email/  officers only: send e-mail code
             POST /api/auth/mfa/verify/ 6-digit code -> full session
MFA is mandatory for every user; Mayor, Deputy Mayor and Administrator must use TOTP.
Wrong passwords and wrong codes both count towards the 5-attempt lockout.
"""
import base64
import io
import time

import qrcode
import qrcode.image.svg
from django.contrib.auth import authenticate, login, logout, password_validation
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from django.utils import timezone
from django_otp import login as otp_login
from django_otp.plugins.otp_email.models import EmailDevice
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.service import log_event
from apps.common.i18n import norm_lang, t

from .models import STRICT_MFA_ROLES, User

PRE_MFA_TTL = 5 * 60


def _lang(request, user=None):
    return norm_lang(getattr(user, "language", None) or request.headers.get("Accept-Language"))


class LoginThrottle(ScopedRateThrottle):
    scope_attr = "throttle_scope"


class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


def _pre_mfa_user(request):
    uid, at = request.session.get("pre_mfa_user"), request.session.get("pre_mfa_at", 0)
    if not uid or time.time() - at > PRE_MFA_TTL:
        return None
    return User.objects.filter(pk=uid, is_active=True).first()


def _user_payload(user):
    return {
        "id": user.id, "username": user.username, "full_name": user.get_full_name() or user.username,
        "role": user.role, "language": user.language, "can_approve": user.can_approve(),
        "district": ({"id": user.district.id, "number": user.district.number, "code": user.district.code,
                      "name": {"so": user.district.name_so, "am": user.district.name_am,
                               "en": user.district.name_en}} if user.district_id else None),
    }


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]
    throttle_scope = "login"

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        username, password = s.validated_data["username"], s.validated_data["password"]
        candidate = User.objects.filter(username__iexact=username).first()
        lang = _lang(request, candidate)
        if candidate and candidate.is_locked():
            log_event("LOGIN_BLOCKED_LOCKED", request=request, user=candidate, outcome="DENIED")
            return Response({"detail": t("err.locked", lang), "code": "locked",
                             "locked_until": candidate.locked_until}, status=status.HTTP_403_FORBIDDEN)
        user = authenticate(request, username=candidate.username if candidate else username, password=password)
        if user is None:
            if candidate:
                candidate.register_failed_login()
                log_event("LOGIN_FAILED", request=request, user=candidate, outcome="FAILURE",
                          details={"attempt": candidate.failed_login_count})
                if candidate.is_locked():
                    log_event("ACCOUNT_LOCKED", request=request, user=candidate, outcome="DENIED")
                    from apps.notifications.service import notify_admins

                    notify_admins("security", "Account locked", f"Account {candidate.username} locked after "
                                  "5 failed login attempts.")
                    return Response({"detail": t("err.locked", lang), "code": "locked"}, status=403)
            else:
                log_event("LOGIN_FAILED", request=request, outcome="FAILURE", details={"username": username[:150]})
            return Response({"detail": t("err.credentials", lang), "code": "invalid_credentials"}, status=403)

        request.session.cycle_key()
        request.session["pre_mfa_user"] = user.pk
        request.session["pre_mfa_at"] = time.time()
        enrolled = TOTPDevice.objects.filter(user=user, confirmed=True).exists()
        methods = ["totp"] if user.role in STRICT_MFA_ROLES else ["totp", "email"]
        log_event("LOGIN_PASSWORD_OK", request=request, user=user)
        return Response({"mfa_required": True, "totp_enrolled": enrolled, "methods": methods})


class MfaSetupView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = _pre_mfa_user(request)
        if not user:
            return Response({"detail": "Login first", "code": "no_pre_mfa"}, status=403)
        if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
            return Response({"detail": "TOTP already enrolled; ask the administrator to reset it."}, status=409)
        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        device = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=False)
        uri = device.config_url
        svg = io.BytesIO()
        qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage).save(svg)
        log_event("MFA_ENROLMENT_STARTED", request=request, user=user)
        return Response({"otpauth_uri": uri,
                         "qr_svg_data_uri": "data:image/svg+xml;base64," + base64.b64encode(svg.getvalue()).decode()})


class MfaEmailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = _pre_mfa_user(request)
        if not user:
            return Response({"detail": "Login first"}, status=403)
        if user.role in STRICT_MFA_ROLES or not user.email:
            return Response({"detail": "E-mail codes are not available for this account."}, status=403)
        device, _ = EmailDevice.objects.get_or_create(user=user, name="email", defaults={"confirmed": True})
        device.generate_challenge()
        return Response({"sent": True})


class MfaVerifyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = _pre_mfa_user(request)
        if not user:
            return Response({"detail": "Login first", "code": "no_pre_mfa"}, status=403)
        lang = _lang(request, user)
        if user.is_locked():
            return Response({"detail": t("err.locked", lang), "code": "locked"}, status=403)
        token = str(request.data.get("token", "")).strip()
        device = None
        if token.isdigit() and 6 <= len(token) <= 8:
            for d in TOTPDevice.objects.filter(user=user):
                if d.verify_token(token):
                    device = d
                    break
            if device is None and user.role not in STRICT_MFA_ROLES:
                for d in EmailDevice.objects.filter(user=user, confirmed=True):
                    if d.verify_token(token):
                        device = d
                        break
        if device is None:
            user.register_failed_login()
            log_event("MFA_FAILED", request=request, user=user, outcome="FAILURE")
            if user.is_locked():
                log_event("ACCOUNT_LOCKED", request=request, user=user, outcome="DENIED")
                return Response({"detail": t("err.locked", lang), "code": "locked"}, status=403)
            return Response({"detail": t("err.otp", lang), "code": "invalid_otp"}, status=403)
        if not device.confirmed:
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            log_event("MFA_ENROLLED", request=request, user=user)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        otp_login(request, device)
        request.session["last_activity"] = time.time()
        user.reset_failed_logins()
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        log_event("LOGIN_SUCCESS", request=request, user=user, details={"mfa": device.__class__.__name__})
        return Response({"user": _user_payload(user), "csrfToken": get_token(request)})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            log_event("LOGOUT", request=request)
        logout(request)
        return Response({"ok": True})


class MeView(APIView):
    def get(self, request):
        return Response(_user_payload(request.user))

    def patch(self, request):
        lang = request.data.get("language")
        if lang in ("so", "am", "en"):
            request.user.language = lang
            request.user.save(update_fields=["language"])
        return Response(_user_payload(request.user))


class PasswordChangeView(APIView):
    def post(self, request):
        user = request.user
        if not user.check_password(request.data.get("old_password", "")):
            log_event("PASSWORD_CHANGE_FAILED", request=request, outcome="FAILURE")
            return Response({"detail": "Wrong current password"}, status=400)
        new = request.data.get("new_password", "")
        try:
            password_validation.validate_password(new, user)
        except ValidationError as exc:
            return Response({"detail": list(exc.messages)}, status=400)
        user.set_password(new)
        user.password_changed_at = timezone.now()
        user.save()
        log_event("PASSWORD_CHANGED", request=request)
        from django.contrib.auth import update_session_auth_hash

        update_session_auth_hash(request, user)
        return Response({"ok": True})
