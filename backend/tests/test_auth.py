"""Authentication: lockout, mandatory MFA, idle timeout (acceptance §12)."""
import time
from datetime import timedelta
from unittest import mock

from django.utils import timezone
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from .base import PASSWORD, JCATestCase


def totp_now(device):
    t = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
    t.time = time.time()
    return str(t.token()).zfill(device.digits)


class LockoutTests(JCATestCase):
    def login_post(self, password):
        return self.client.post("/api/auth/login/", {"username": "officer1", "password": password},
                                content_type="application/json")

    def test_five_wrong_passwords_lock_account_for_15_minutes(self):
        before_locked = self.audit_count("ACCOUNT_LOCKED", username="officer1")
        for i in range(5):
            r = self.login_post("wrong-password-123")
            self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["code"], "locked")
        self.assertEqual(self.audit_count("ACCOUNT_LOCKED", username="officer1"), before_locked + 1)
        # correct password is refused while locked
        r = self.login_post(PASSWORD)
        self.assertEqual((r.status_code, r.json()["code"]), (403, "locked"))
        self.officer1.refresh_from_db()
        remaining = self.officer1.locked_until - timezone.now()
        self.assertTrue(timedelta(minutes=14) < remaining <= timedelta(minutes=15))
        # 15 minutes later the account works again
        later = timezone.now() + timedelta(minutes=15, seconds=5)
        with mock.patch("django.utils.timezone.now", return_value=later):
            r = self.login_post(PASSWORD)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["mfa_required"])

    def test_four_failures_then_success_resets_counter_after_mfa(self):
        for _ in range(4):
            self.login_post("wrong-password-123")
        self.assertEqual(self.login_post(PASSWORD).status_code, 200)
        device = TOTPDevice.objects.get(user=self.officer1)
        r = self.client.post("/api/auth/mfa/verify/", {"token": totp_now(device)}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.officer1.refresh_from_db()
        self.assertEqual(self.officer1.failed_login_count, 0)

    def test_wrong_otp_codes_count_towards_lockout(self):
        self.login_post(PASSWORD)
        for _ in range(5):
            r = self.client.post("/api/auth/mfa/verify/", {"token": "000000"}, content_type="application/json")
        self.assertEqual(r.json()["code"], "locked")


class MfaFlowTests(JCATestCase):
    def test_password_alone_does_not_grant_access(self):
        r = self.client.post("/api/auth/login/", {"username": "mayor", "password": PASSWORD},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 403)

    def test_full_login_with_totp(self):
        self.client.post("/api/auth/login/", {"username": "mayor", "password": PASSWORD},
                         content_type="application/json")
        device = TOTPDevice.objects.get(user=self.mayor)
        r = self.client.post("/api/auth/mfa/verify/", {"token": totp_now(device)}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["user"]["role"], "mayor")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_first_login_enrolment(self):
        TOTPDevice.objects.filter(user=self.admin).delete()
        r = self.client.post("/api/auth/login/", {"username": "sysadmin", "password": PASSWORD},
                             content_type="application/json")
        self.assertFalse(r.json()["totp_enrolled"])
        r = self.client.post("/api/auth/mfa/setup/")
        self.assertIn("otpauth://", r.json()["otpauth_uri"])
        device = TOTPDevice.objects.get(user=self.admin)
        self.assertFalse(device.confirmed)
        r = self.client.post("/api/auth/mfa/verify/", {"token": totp_now(device)}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        device.refresh_from_db()
        self.assertTrue(device.confirmed)

    def test_strict_roles_cannot_use_email_codes(self):
        self.client.post("/api/auth/login/", {"username": "mayor", "password": PASSWORD},
                         content_type="application/json")
        self.assertEqual(self.client.post("/api/auth/mfa/email/").status_code, 403)

    def test_officer_can_use_email_code(self):
        from django.core import mail

        self.client.post("/api/auth/login/", {"username": "officer1", "password": PASSWORD},
                         content_type="application/json")
        self.assertEqual(self.client.post("/api/auth/mfa/email/").status_code, 200)
        self.assertEqual(len(mail.outbox), 1)


class SessionTimeoutTests(JCATestCase):
    def test_session_ends_after_15_minutes_idle(self):
        self.login(self.mayor)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        with mock.patch("apps.accounts.middleware.time.time", return_value=time.time() + 15 * 60 + 5):
            r = self.client.get("/api/auth/me/")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["code"], "session_expired")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 403)  # session is gone

    def test_activity_keeps_session_alive(self):
        self.login(self.mayor)
        base = time.time()
        for minutes in (10, 20, 30):  # a request every 10 minutes
            with mock.patch("apps.accounts.middleware.time.time", return_value=base + minutes * 60):
                self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_cookie_flags(self):
        from django.conf import settings

        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Strict")
        self.assertEqual(settings.SESSION_COOKIE_AGE, 900)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertEqual(settings.PASSWORD_HASHERS[0], "django.contrib.auth.hashers.Argon2PasswordHasher")

    def test_security_headers(self):
        r = self.client.get("/api/auth/csrf/")
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r["Cache-Control"], "no-store")
