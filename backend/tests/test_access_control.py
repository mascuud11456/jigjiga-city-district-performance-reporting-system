"""
Access-control tests (acceptance §12): district officers cannot read other
districts' data – at the API (403 + audit) AND in PostgreSQL RLS – and cannot
reach the dashboard or reports.
"""
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, ProgrammingError, connection, transaction
from django.db.utils import DatabaseError
from django.utils import timezone

from apps.analytics.models import Aggregate
from apps.common.dbctx import set_db_context, system_context, user_context
from apps.reports.models import Report
from apps.submissions import service
from apps.submissions.models import Submission, SubmissionValue
from apps.submissions.schedule import EAT

from .base import JCATestCase


class CrossDistrictTests(JCATestCase):
    def setUp(self):
        super().setUp()
        today = timezone.now().astimezone(EAT).date()
        with user_context(self.officer1):
            self.sub1, _ = service.submit(self.officer1, form_type="DAILY", report_date=today,
                                          raw_values={str(self.ind_sum.id): "10", str(self.ind_avg.id): "80"})
        with user_context(self.officer2):
            self.sub2, _ = service.submit(self.officer2, form_type="DAILY", report_date=today,
                                          raw_values={str(self.ind_sum.id): "20", str(self.ind_avg.id): "70"})

    def test_cross_district_receipt_returns_403_and_is_logged(self):
        self.login(self.officer1)
        before = self.audit_count("CROSS_DISTRICT_DENIED")
        before_denied = self.audit_count("ACCESS_DENIED")
        r = self.client.get(f"/api/submissions/{self.sub2.id}/receipt/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.audit_count("CROSS_DISTRICT_DENIED"), before + 1)
        self.assertEqual(self.audit_count("ACCESS_DENIED"), before_denied + 1)
        # own receipt works
        self.assertEqual(self.client.get(f"/api/submissions/{self.sub1.id}/receipt/").status_code, 200)

    def test_cross_district_correction_request_403(self):
        self.login(self.officer1)
        r = self.client.post(f"/api/submissions/{self.sub2.id}/corrections/",
                             {"reason": "Trying another district's data"}, content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_officer_list_contains_only_own_district_and_no_values(self):
        self.login(self.officer1)
        r = self.client.get("/api/submissions/mine/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual({row["district"] for row in r.json()}, {"D1"})
        self.assertNotIn("values", r.json()[0])

    def test_officer_cannot_read_values_even_of_own_district(self):
        self.login(self.officer1)
        self.assertEqual(self.client.get(f"/api/data/submissions/{self.sub1.id}/").status_code, 403)
        self.assertEqual(self.client.get("/api/data/submissions/").status_code, 403)

    def test_officer_cannot_reach_dashboard_reports_or_admin_endpoints(self):
        self.login(self.officer1)
        before = self.audit_count("ACCESS_DENIED", username="officer1")
        urls = ["/api/dashboard/", "/api/dashboard/drilldown/?district=1", "/api/dashboard/trend/",
                "/api/reports/", "/api/audit/", "/api/catalog/", "/api/ops/storage/", "/api/corrections/",
                "/api/deletions/"]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        r = self.client.post("/api/reports/", {"kind": "MONTHLY", "period": "EM2019-04"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.audit_count("ACCESS_DENIED", username="officer1"), before + len(urls) + 1)

    def test_officer_cannot_choose_district(self):
        """The district comes from the account; a district field in the payload is ignored and logged."""
        self.login(self.officer1)
        yesterday = self.sub1.report_date - timedelta(days=1)
        r = self.client.post("/api/submissions/", self.submit_payload(yesterday, district=self.d2.id,
                                                                      district_id=self.d2.id),
                             content_type="application/json")
        self.assertIn(r.status_code, (201, 400))  # 400 only if yesterday is out of the backfill window
        if r.status_code == 201:
            self.assertEqual(r.json()["receipt"]["district"], "D1")
        self.assertGreaterEqual(self.audit_count("DISTRICT_OVERRIDE_ATTEMPT"), 1)

    def test_leadership_can_read(self):
        for user in (self.mayor, self.deputy, self.admin):
            self.client.logout()
            self.login(user)
            r = self.client.get(f"/api/data/submissions/{self.sub2.id}/")
            self.assertEqual(r.status_code, 200, user.role)
            self.assertEqual(len(r.json()["values"]), 3)

    def test_unauthenticated_and_password_only_are_denied(self):
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 403)
        self.client.force_login(self.mayor)  # password only, no second factor
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 403)


class RowLevelSecurityTests(JCATestCase):
    """The database itself refuses cross-district access, independent of the API code."""

    def setUp(self):
        super().setUp()
        today = timezone.now().astimezone(EAT).date()
        with user_context(self.officer2):
            self.sub2, _ = service.submit(self.officer2, form_type="DAILY", report_date=today,
                                          raw_values={str(self.ind_sum.id): "20", str(self.ind_avg.id): "70"})

    def test_officer_context_sees_no_other_district_rows(self):
        with user_context(self.officer1):
            self.assertEqual(Submission.objects.count(), 0)
            self.assertEqual(SubmissionValue.objects.count(), 0)
            self.assertFalse(Submission.objects.filter(pk=self.sub2.pk).exists())
            with connection.cursor() as cur:  # raw SQL is filtered too
                cur.execute("SELECT count(*) FROM submission_value")
                self.assertEqual(cur.fetchone()[0], 0)
        with user_context(self.officer2):
            self.assertEqual(Submission.objects.count(), 1)

    def test_no_context_sees_nothing(self):
        set_db_context("")
        self.assertEqual(Submission.objects.count(), 0)
        self.assertEqual(Aggregate.objects.count(), 0)

    def test_officer_cannot_insert_for_other_district(self):
        with user_context(self.officer1), self.assertRaises(DatabaseError), transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(
                    "INSERT INTO submission_value (submission_id, indicator_id, district_id, report_date, value)"
                    " VALUES (%s, %s, %s, %s, 1)", [self.sub2.id, self.ind_sum.id, self.d2.id, self.sub2.report_date])

    def test_officer_cannot_read_aggregates_or_reports(self):
        from apps.analytics.aggregation import run_aggregation

        run_aggregation(self.sub2.report_date, self.sub2.report_date)
        with system_context():
            self.assertGreater(Aggregate.objects.count(), 0)
        with user_context(self.officer2):
            self.assertEqual(Aggregate.objects.count(), 0)
            self.assertEqual(Report.objects.count(), 0)

    def test_locked_submission_cannot_be_updated_even_by_system(self):
        with system_context():
            with self.assertRaises(DatabaseError), transaction.atomic():
                Submission.objects.filter(pk=self.sub2.pk).update(comments="tampered")
            with self.assertRaises(DatabaseError), transaction.atomic():
                SubmissionValue.objects.filter(submission=self.sub2).update(value=Decimal("999"))

    def test_admin_cannot_modify_submitted_data(self):
        with user_context(self.admin):
            self.assertEqual(Submission.objects.filter(pk=self.sub2.pk).update(is_current=False), 0)
            self.assertEqual(SubmissionValue.objects.filter(submission=self.sub2).delete()[0], 0)
            self.assertEqual(Submission.objects.filter(pk=self.sub2.pk).count(), 1)  # can read

    def test_audit_log_is_append_only(self):
        from apps.audit.models import AuditLog
        from apps.audit.service import log_event, verify_chain

        log_event("TEST_EVENT")
        # Layer 1: RLS has no UPDATE/DELETE policy on audit_log -> nothing is ever matched.
        # Layer 2 (for roles that bypass RLS, e.g. a DBA): BEFORE UPDATE/DELETE/TRUNCATE trigger raises.
        with system_context(using="audit"):
            qs = AuditLog.objects.using("audit").filter(action="TEST_EVENT")
            self.assertEqual(qs.update(action="X"), 0)
            self.assertEqual(qs.delete()[0], 0)
            self.assertTrue(qs.exists())
            with self.assertRaises(DatabaseError), transaction.atomic(using="audit"):
                from django.db import connections

                with connections["audit"].cursor() as cur:
                    cur.execute("TRUNCATE audit_log")
        ok, bad = verify_chain()
        self.assertTrue(ok, bad)
