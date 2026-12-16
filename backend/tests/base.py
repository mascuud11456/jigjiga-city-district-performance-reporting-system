from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.catalog.models import District, Indicator, Sector, SystemSettings, Target
from apps.common.dbctx import set_db_context, system_context
from apps.submissions.schedule import EAT

PASSWORD = "Correct-Horse-2026!"


class JCATestCase(TestCase):
    databases = "__all__"

    @classmethod
    def setUpTestData(cls):
        with system_context():
            SystemSettings.load()
            cls.d1 = District.objects.create(number=1, code="D1", name_so="Degmo 1")
            cls.d2 = District.objects.create(number=2, code="D2", name_so="Degmo 2")
            cls.sector = Sector.objects.create(code="REV", name_so="Dakhli", order=1)
            cls.sector2 = Sector.objects.create(code="HLT", name_so="Caafimaad", order=2)
            cls.ind_sum = Indicator.objects.create(sector=cls.sector, code="SUM1", name_so="Dakhli", unit="ETB",
                                                   aggregation="SUM", weight=Decimal("2"), min_value=0,
                                                   max_value=1_000_000)
            cls.ind_avg = Indicator.objects.create(sector=cls.sector2, code="AVG1", name_so="Imaansho", unit="%",
                                                   aggregation="AVG", weight=Decimal("1"), min_value=0,
                                                   max_value=100)
            cls.ind_opt = Indicator.objects.create(sector=cls.sector2, code="OPT1", name_so="Ikhtiyaari",
                                                   unit="count", aggregation="MAX", required=False)
        cls.mayor = cls.make_user("mayor", Role.MAYOR)
        cls.deputy = cls.make_user("deputy", Role.DEPUTY_MAYOR)
        cls.admin = cls.make_user("sysadmin", Role.ADMIN)
        cls.officer1 = cls.make_user("officer1", Role.OFFICER, cls.d1)
        cls.officer2 = cls.make_user("officer2", Role.OFFICER, cls.d2)

    @classmethod
    def make_user(cls, username, role, district=None):
        u = User.objects.create_user(username=username, password=PASSWORD, role=role, district=district,
                                     first_name=username.title(), email=f"{username}@example.invalid")
        TOTPDevice.objects.create(user=u, name="t", confirmed=True)
        return u

    def setUp(self):
        super().setUp()
        from django.core.cache import cache

        cache.clear()  # rate-limit counters must not leak between tests

    def tearDown(self):
        set_db_context("")

    def login(self, user):
        """Full login: password session + verified second factor (as after /api/auth/mfa/verify/)."""
        self.client.force_login(user)
        session = self.client.session
        session["otp_device_id"] = TOTPDevice.objects.get(user=user).persistent_id
        import time as _t

        session["last_activity"] = _t.time()
        session.save()

    def audit_count(self, action, **filters):
        with system_context(using="audit"):
            return AuditLog.objects.using("audit").filter(action=action, **filters).count()

    @staticmethod
    def at(d: date, hh=12, mm=0):
        return datetime.combine(d, time(hh, mm), tzinfo=EAT)

    def submit_payload(self, d, sum_v="100", avg_v="90", opt=None, **extra):
        values = {str(self.ind_sum.id): sum_v, str(self.ind_avg.id): avg_v}
        if opt is not None:
            values[str(self.ind_opt.id)] = opt
        return {"form_type": "DAILY", "report_date": d.isoformat(), "values": values, **extra}

    def set_target(self, ind, district, key, value):
        with system_context():
            from apps.common.periods import parse_key

            Target.objects.update_or_create(indicator=ind, district=district, period_key=key,
                                            defaults={"value": Decimal(value), "period_type": parse_key(key).type})

    @staticmethod
    def last_weekday(before: date, weekday_set=(0, 1, 2, 3, 4)):
        d = before
        while d.weekday() not in weekday_set:
            d -= timedelta(days=1)
        return d
