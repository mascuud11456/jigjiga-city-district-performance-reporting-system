"""Reports (monthly DOCX/PDF/PPTX, signed links, approval, verification) and storage operations."""
import io
import time
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from apps.analytics.aggregation import run_aggregation
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.ops import tasks as ops
from apps.ops.models import StorageAlertState
from apps.notifications.models import Notification
from apps.reports.models import Report, ReportFile

from .base import JCATestCase
from .test_aggregation import put_values


class ReportTests(JCATestCase):
    def setUp(self):
        super().setUp()
        period = P.parse_key("EM2019-03")
        with system_context():
            for d in P.iter_days(period.start, period.end):
                if d.weekday() < 5:
                    put_values(self.d1, self.officer1, d, {self.ind_sum.id: Decimal(100), self.ind_avg.id: Decimal(88)})
                    put_values(self.d2, self.officer2, d, {self.ind_sum.id: Decimal(40), self.ind_avg.id: Decimal(70)},
                               late=True)
            run_aggregation(period.start, period.end)
        for dist in (self.d1, self.d2):
            self.set_target(self.ind_sum, dist, "EM2019-03", 2000)
            self.set_target(self.ind_avg, dist, "EM2019-03", 90)
        self.login(self.mayor)
        r = self.client.post("/api/reports/", {"kind": "MONTHLY", "period": "EM2019-03", "language": "so"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.report = r.json()

    def download(self, fmt):
        r = self.client.post(f"/api/reports/{self.report['id']}/export/", {"format": fmt},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["expires_in"], 600)
        return self.client.get(r.json()["url"])

    def test_monthly_pdf_docx_pptx_generated_correctly(self):
        ref = self.report["ref_no"]
        self.assertRegex(ref, r"^JCA/DPRS/2019/MON/\d{4}$")
        pdf = self.download("pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        from pypdf import PdfReader  # noqa: PLC0415 (installed with weasyprint's deps? fallback below)

        text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
        for needle in (ref, "SIR / CONFIDENTIAL", "Kala horreynta Degmooyinka", "Saxiixyada", "Bogga 1 ee"):
            self.assertIn(needle, text)

        docx = self.download("docx")
        from docx import Document

        doc = Document(io.BytesIO(docx.content))
        body = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn(ref, body)
        self.assertIn("Soo koobid Fulineed", body)
        xml = zipfile.ZipFile(io.BytesIO(docx.content)).read("word/footer1.xml").decode()
        self.assertIn("NUMPAGES", xml)
        self.assertIn("Waxaa soo dejiyay", xml)  # downloader watermark
        self.assertGreaterEqual(len(doc.tables), 4)
        self.assertGreaterEqual(len(doc.inline_shapes), 3)  # logo, QR, charts

        pptx = self.download("pptx")
        from pptx import Presentation

        prs = Presentation(io.BytesIO(pptx.content))
        texts = [sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame]
        self.assertTrue(any(ref in t for t in texts))
        # title, KPI, ranking, bar, 2 districts, trend, challenges, recommendations
        self.assertGreaterEqual(len(prs.slides), 8)
        self.assertGreaterEqual(self.audit_count("FILE_DOWNLOAD", username="mayor"), 3)

    def test_daily_report_only_pdf(self):
        r = self.client.post("/api/reports/", {"kind": "DAILY", "period": "D2026-11-16"},
                             content_type="application/json")
        rid = r.json()["id"]
        r = self.client.post(f"/api/reports/{rid}/export/", {"format": "docx"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_kind_period_mismatch_rejected(self):
        r = self.client.post("/api/reports/", {"kind": "MONTHLY", "period": "EQ2019-2"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_download_link_expires_after_10_minutes(self):
        r = self.client.post(f"/api/reports/{self.report['id']}/export/", {"format": "pdf"},
                             content_type="application/json")
        url = r.json()["url"]
        with mock.patch("django.core.signing.time.time", return_value=time.time() + 9 * 60):
            self.assertEqual(self.client.get(url).status_code, 200)
        with mock.patch("django.core.signing.time.time", return_value=time.time() + 10 * 60 + 5):
            self.assertEqual(self.client.get(url).status_code, 410)

    def test_link_is_bound_to_user_and_tamper_proof(self):
        url = self.client.post(f"/api/reports/{self.report['id']}/export/", {"format": "pdf"},
                               content_type="application/json").json()["url"]
        self.client.logout()
        self.login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(url[:-5] + "XXXX/").status_code, 403)

    def test_approval_keeps_official_copies_and_verify_page(self):
        self.client.logout()
        self.login(self.deputy)  # not delegated
        self.assertEqual(self.client.post(f"/api/reports/{self.report['id']}/approve/").status_code, 403)
        self.client.logout()
        self.login(self.mayor)
        r = self.client.post(f"/api/reports/{self.report['id']}/approve/")
        self.assertEqual(r.status_code, 200)
        with system_context():
            rep = Report.objects.get(pk=self.report["id"])
            official = ReportFile.objects.filter(report=rep, is_official=True)
            self.assertEqual({f.fmt for f in official}, {"pdf", "docx", "pptx"})
            self.assertTrue(all(f.expires_at is None for f in official))
        self.client.logout()
        page = self.client.get(f"/verify/{rep.verify_token}/")  # public, no login
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, rep.ref_no)
        self.assertContains(page, rep.content_hash)
        self.assertNotContains(page, "Degmo 1")  # no report data leaks on the public page
        self.assertEqual(self.client.get("/verify/not-a-token/").status_code, 404)

    def test_cached_files_expire_after_30_days(self):
        self.download("pdf")
        with system_context():
            f = ReportFile.objects.get(is_official=False)
            self.assertAlmostEqual((f.expires_at - timezone.now()).days, 29, delta=1)
        with mock.patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(days=31)):
            ops.nightly_cleanup()
        with system_context():
            self.assertFalse(ReportFile.objects.filter(pk=f.pk).exists())


class StorageMonitoringTests(JCATestCase):
    def test_disk_alert_fires_at_70_85_95_once_each(self):
        target = "/data"
        with override_settings(DISK_MONITOR_PATHS=[target]):
            with mock.patch("apps.ops.tasks.usage_percent", return_value=69.9):
                self.assertEqual(ops.disk_monitor(), {target: None})
            with mock.patch("apps.ops.tasks.usage_percent", return_value=70.0):
                self.assertEqual(ops.disk_monitor(), {target: 70})
            with mock.patch("apps.ops.tasks.usage_percent", return_value=72.0):
                self.assertEqual(ops.disk_monitor(), {target: None})  # no repeat spam
            with mock.patch("apps.ops.tasks.usage_percent", return_value=86.0):
                self.assertEqual(ops.disk_monitor(), {target: 85})
            with mock.patch("apps.ops.tasks.usage_percent", return_value=96.0):
                self.assertEqual(ops.disk_monitor(), {target: 95})
            with mock.patch("apps.ops.tasks.usage_percent", return_value=50.0):
                ops.disk_monitor()  # re-armed after cleanup
            with mock.patch("apps.ops.tasks.usage_percent", return_value=71.0):
                self.assertEqual(ops.disk_monitor(), {target: 70})
        alerts = Notification.objects.filter(user=self.admin, category="storage", channel="inapp")
        self.assertEqual(alerts.count(), 4)
        self.assertIn("70", alerts.last().subject)
        self.assertEqual(StorageAlertState.objects.get(target=target).level, 70)
        self.assertGreaterEqual(self.audit_count("STORAGE_ALERT"), 4)

    def test_partition_maintenance_is_idempotent(self):
        ops.ensure_partitions()
        ops.ensure_partitions()

    def test_raw_data_archive_keeps_aggregates(self):
        old = date(timezone.now().year - 3, 6, 1)
        with system_context():
            from django.db import connection

            with connection.cursor() as cur:
                cur.execute(f"CREATE TABLE IF NOT EXISTS submission_value_y{old.year} PARTITION OF submission_value "
                            f"FOR VALUES FROM ('{old.year}-01-01') TO ('{old.year + 1}-01-01')")
            put_values(self.d1, self.officer1, old, {self.ind_sum.id: Decimal(77), self.ind_avg.id: Decimal(50)})
        archived = ops.archive_old_raw_data()
        self.assertIn(old.year, archived)
        with system_context():
            from apps.analytics.models import Aggregate
            from apps.ops.models import ArchiveRecord
            from apps.submissions.models import SubmissionValue

            self.assertEqual(SubmissionValue.objects.filter(report_date=old).count(), 0)
            self.assertEqual(Aggregate.objects.get(period_key=f"GY{old.year}", indicator=self.ind_sum,
                                                   district=self.d1).value, Decimal(77))
            rec = ArchiveRecord.objects.get(period=str(old.year))
        import gzip

        from apps.common import storage

        lines = gzip.decompress(storage.get_decrypted(settings.S3_BUCKET_ARCHIVE, rec.storage_key)).splitlines()
        self.assertEqual(len(lines), rec.row_count)
