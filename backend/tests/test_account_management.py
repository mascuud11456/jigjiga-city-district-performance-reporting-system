"""Account management by the System Administrator, Mayor and Deputy Mayor."""
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import Role, User

from .base import PASSWORD, JCATestCase

NEW_PW = "Biyo-Cagaar#5821"


class AccountManagementTests(JCATestCase):
    def act(self, user, **body):
        return self.client.post(f"/api/accounts/{user.id}/", body, content_type="application/json")

    def test_officer_cannot_use_account_management(self):
        self.login(self.officer1)
        self.assertEqual(self.client.get("/api/accounts/").status_code, 403)
        self.assertEqual(self.act(self.officer2, action="deactivate").status_code, 403)

    def test_mayor_lists_accounts(self):
        self.login(self.mayor)
        r = self.client.get("/api/accounts/")
        self.assertEqual(r.status_code, 200)
        users = {u["username"]: u for u in r.json()["users"]}
        self.assertTrue(users["officer1"]["can_manage"])
        self.assertFalse(users["sysadmin"]["can_manage"])
        self.assertFalse(users["mayor"]["can_manage"])  # not on one's own account
        self.assertEqual(r.json()["creatable_roles"], ["officer"])

    def test_reset_mfa_removes_authenticator(self):
        self.login(self.deputy)
        r = self.act(self.officer1, action="reset_mfa")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["mfa_enrolled"])
        self.assertFalse(TOTPDevice.objects.filter(user=self.officer1).exists())
        self.assertEqual(self.audit_count("MFA_RESET"), 1)

    def test_set_password_validates_and_unlocks(self):
        self.login(self.mayor)
        self.assertEqual(self.act(self.officer1, action="set_password", password="officer1-2026").status_code, 400)
        User.objects.filter(pk=self.officer1.pk).update(failed_login_count=5)
        r = self.act(self.officer1, action="set_password", password=NEW_PW)
        self.assertEqual(r.status_code, 200)
        self.officer1.refresh_from_db()
        self.assertTrue(self.officer1.check_password(NEW_PW))
        self.assertEqual(self.officer1.failed_login_count, 0)

    def test_deactivate_blocks_login_and_reactivate(self):
        self.login(self.mayor)
        self.assertEqual(self.act(self.officer1, action="deactivate").status_code, 200)
        self.officer1.refresh_from_db()
        self.assertFalse(self.officer1.is_active)
        self.client.logout()
        r = self.client.post("/api/auth/login/", {"username": "officer1", "password": PASSWORD},
                             content_type="application/json")
        self.assertNotEqual(r.status_code, 200)
        self.login(self.mayor)
        self.assertEqual(self.act(self.officer1, action="activate").status_code, 200)

    def test_mayor_cannot_manage_admin_or_self(self):
        self.login(self.mayor)
        self.assertEqual(self.act(self.admin, action="deactivate").status_code, 403)
        self.assertEqual(self.act(self.mayor, action="reset_mfa").status_code, 403)
        self.assertEqual(self.audit_count("ACCESS_DENIED"), 2)

    def test_admin_can_manage_mayor(self):
        self.login(self.admin)
        self.assertEqual(self.act(self.mayor, action="reset_mfa").status_code, 200)

    def test_update_username_and_district(self):
        self.login(self.admin)
        r = self.act(self.officer1, action="update", username="Laaca", district=self.d2.id)
        self.assertEqual(r.status_code, 200)
        self.officer1.refresh_from_db()
        self.assertEqual(self.officer1.username, "laaca")
        self.assertEqual(self.officer1.district_id, self.d2.id)
        self.assertEqual(self.act(self.officer2, action="update", username="LAACA").status_code, 400)

    def test_mayor_creates_officer_only(self):
        self.login(self.mayor)
        r = self.client.post("/api/accounts/", {"username": "garabcase", "password": NEW_PW, "role": "officer",
                                                "district": self.d1.id}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        u = User.objects.get(username="garabcase")
        self.assertEqual((u.role, u.district_id), (Role.OFFICER, self.d1.id))
        r = self.client.post("/api/accounts/", {"username": "boss", "password": NEW_PW, "role": "admin"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/accounts/", {"username": "x2", "password": NEW_PW, "role": "officer"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)  # district required
