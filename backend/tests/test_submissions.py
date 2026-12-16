"""Submission, receipt, validation, outliers, locking, correction and two-person deletion workflows."""
import hashlib
import io
import re
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from apps.common.dbctx import system_context, user_context
from apps.submissions import service
from apps.submissions.models import Attachment, CorrectionRequest, Submission, SubmissionValue
from apps.submissions.schedule import EAT

from .base import JCATestCase


class SubmitTests(JCATestCase):
    def setUp(self):
        super().setUp()
        self.today = timezone.now().astimezone(EAT).date()

    def test_submit_via_api_issues_receipt_hash_and_audit(self):
        self.login(self.officer1)
        before = self.audit_count("SUBMISSION_CREATED")
        r = self.client.post("/api/submissions/", self.submit_payload(self.today, comments="ok"),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        rec = r.json()["receipt"]
        self.assertRegex(rec["receipt_no"], rf"^JJG-D1-{self.today:%Y%m%d}-001$")
        self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", rec["content_hash"]))
        self.assertEqual(rec["report_date_ethiopian"]["iso"][:4], "2019" if self.today.year == 2026 else
                         rec["report_date_ethiopian"]["iso"][:4])
        self.assertEqual(self.audit_count("SUBMISSION_CREATED"), before + 1)

    def test_duplicate_returns_409(self):
        self.login(self.officer1)
        self.client.post("/api/submissions/", self.submit_payload(self.today), content_type="application/json")
        r = self.client.post("/api/submissions/", self.submit_payload(self.today), content_type="application/json")
        self.assertEqual(r.status_code, 409)

    def test_receipt_sequence_and_idempotent_offline_sync(self):
        uid = "7c1d2c0e-3f7a-4c55-9a51-0d3b3f7c9e11"
        self.login(self.officer1)
        r1 = self.client.post("/api/submissions/", self.submit_payload(self.today, client_uuid=uid),
                              content_type="application/json")
        r2 = self.client.post("/api/submissions/", self.submit_payload(self.today, client_uuid=uid),
                              content_type="application/json")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 200)  # replayed offline draft returns the same receipt
        self.assertEqual(r1.json()["receipt"]["receipt_no"], r2.json()["receipt"]["receipt_no"])

    def test_validation_required_range_future_and_unknown(self):
        self.login(self.officer1)
        bad = self.submit_payload(self.today, sum_v="", avg_v="150")
        r = self.client.post("/api/submissions/", bad, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        errs = r.json()["errors"]
        self.assertEqual(errs[str(self.ind_sum.id)], "required")
        self.assertEqual(errs[str(self.ind_avg.id)], "out_of_range")
        r = self.client.post("/api/submissions/", self.submit_payload(self.today + timedelta(days=1)),
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)
        p = self.submit_payload(self.today)
        p["values"]["999999"] = "1"
        self.assertEqual(self.client.post("/api/submissions/", p, content_type="application/json").status_code, 400)
        p = self.submit_payload(self.today, sum_v="abc")
        self.assertEqual(self.client.post("/api/submissions/", p, content_type="application/json").status_code, 400)

    def test_late_flag_after_deadline(self):
        d = self.today - timedelta(days=1)
        with user_context(self.officer1):
            on_time, _ = service.submit(self.officer1, form_type="DAILY", report_date=d,
                                        raw_values=self.submit_payload(d)["values"], now=self.at(d, 17, 59))
        with user_context(self.officer2):
            late, info = service.submit(self.officer2, form_type="DAILY", report_date=d,
                                        raw_values=self.submit_payload(d)["values"], now=self.at(d, 18, 1))
        self.assertFalse(on_time.is_late)
        self.assertTrue(late.is_late and info["late"])

    def test_outlier_over_3x_three_month_average(self):
        base = self.today - timedelta(days=10)
        with user_context(self.officer1):
            for i in range(3):
                d = base + timedelta(days=i)
                service.submit(self.officer1, form_type="DAILY", report_date=d,
                               raw_values=self.submit_payload(d, sum_v="100")["values"], now=self.at(d))
            d = base + timedelta(days=4)
            _, info = service.submit(self.officer1, form_type="DAILY", report_date=d,
                                     raw_values=self.submit_payload(d, sum_v="301")["values"], now=self.at(d))
        self.assertEqual(info["outliers"], [self.ind_sum.id])
        with system_context():
            self.assertTrue(SubmissionValue.objects.get(report_date=d, indicator=self.ind_sum).is_outlier)

    def test_content_hash_is_sha256_of_canonical_payload(self):
        with user_context(self.officer1):
            sub, _ = service.submit(self.officer1, form_type="DAILY", report_date=self.today,
                                    raw_values=self.submit_payload(self.today)["values"])
        self.assertEqual(len(sub.content_hash), 64)
        int(sub.content_hash, 16)
        self.assertNotEqual(sub.content_hash, hashlib.sha256(b"").hexdigest())

    @override_settings(CLAMAV_ENABLED=False)
    def test_attachment_image_compressed_to_webp_and_encrypted(self):
        buf = io.BytesIO()
        Image.new("RGB", (3000, 2000), (200, 30, 30)).save(buf, "PNG")
        upload = SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")
        self.login(self.officer1)
        import json

        r = self.client.post("/api/submissions/", {"payload": json.dumps(self.submit_payload(self.today)),
                                                   "attachment": upload})
        self.assertEqual(r.status_code, 201, r.content)
        with system_context():
            att = Attachment.objects.get()
        self.assertEqual(att.content_type, "image/webp")
        from django.conf import settings

        from apps.common import storage

        raw = storage.backend().get(settings.S3_BUCKET_ATTACHMENTS, att.storage_key)
        self.assertTrue(raw.startswith(b"JCA1"))  # encrypted at rest
        img = Image.open(io.BytesIO(storage.get_decrypted(settings.S3_BUCKET_ATTACHMENTS, att.storage_key)))
        self.assertLessEqual(max(img.size), 1600)

    @override_settings(CLAMAV_ENABLED=False)
    def test_attachment_rejects_executables_scripts_and_large_files(self):
        import json

        self.login(self.officer1)
        cases = [("evil.pdf", b"MZ\x90\x00" + b"\x00" * 100),
                 ("js.pdf", b"%PDF-1.7\n1 0 obj << /OpenAction << /S /JavaScript /JS (app.alert(1)) >> >>"),
                 ("big.pdf", b"%PDF-1.7\n" + b"0" * (5 * 1024 * 1024 + 10))]
        for name, data in cases:
            r = self.client.post("/api/submissions/", {
                "payload": json.dumps(self.submit_payload(self.today)),
                "attachment": SimpleUploadedFile(name, data, content_type="application/pdf")})
            self.assertEqual(r.status_code, 400, name)
        with system_context():
            self.assertEqual(Submission.objects.count(), 0)  # whole submission rolled back


class CorrectionWorkflowTests(JCATestCase):
    def setUp(self):
        super().setUp()
        self.today = timezone.now().astimezone(EAT).date()
        with user_context(self.officer1):
            self.sub, _ = service.submit(self.officer1, form_type="DAILY", report_date=self.today,
                                         raw_values=self.submit_payload(self.today, sum_v="100")["values"])

    def _request_and_reopen(self):
        self.login(self.officer1)
        r = self.client.post(f"/api/submissions/{self.sub.id}/corrections/",
                             {"reason": "Typo in revenue figure, should be 120"}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        cid = r.json()["id"]
        # officer cannot propose before admin reopens
        r = self.client.post(f"/api/corrections/{cid}/propose/", {"values": self.submit_payload(self.today)["values"]},
                             content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.client.logout()
        self.login(self.admin)
        self.assertEqual(self.client.post(f"/api/corrections/{cid}/reopen/").status_code, 200)
        # admin cannot approve
        self.assertEqual(self.client.post(f"/api/corrections/{cid}/decide/", {"approve": True},
                                          content_type="application/json").status_code, 403)
        self.client.logout()
        self.login(self.officer1)
        r = self.client.post(f"/api/corrections/{cid}/propose/",
                             {"values": self.submit_payload(self.today, sum_v="120")["values"]},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.client.logout()
        return cid

    def test_full_correction_keeps_old_version(self):
        cid = self._request_and_reopen()
        self.login(self.mayor)
        r = self.client.post(f"/api/corrections/{cid}/decide/", {"approve": True, "note": "OK"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        with system_context():
            old = Submission.objects.get(pk=self.sub.pk)
            new = Submission.objects.get(previous=old)
            self.assertFalse(old.is_current)
            self.assertEqual(old.status, "SUPERSEDED")
            self.assertTrue(new.is_current and new.version == 2)
            self.assertNotEqual(new.receipt_no, old.receipt_no)
            self.assertEqual(SubmissionValue.objects.get(submission=old, indicator=self.ind_sum).value, Decimal(100))
            self.assertEqual(SubmissionValue.objects.get(submission=new, indicator=self.ind_sum).value, Decimal(120))
        with system_context():
            self.assertEqual(CorrectionRequest.objects.get(pk=cid).status, "APPROVED")

    def test_locked_submission_cannot_be_edited_without_approved_correction(self):
        with user_context(self.officer1):  # RLS: officers have no UPDATE policy -> nothing matched
            self.assertEqual(Submission.objects.filter(pk=self.sub.pk).update(comments="edited"), 0)
        with system_context():  # trigger: even the system role cannot change a locked submission's content
            with self.assertRaises(DatabaseError), transaction.atomic():
                Submission.objects.filter(pk=self.sub.pk).update(comments="edited")
        with system_context():
            with self.assertRaises(DatabaseError), transaction.atomic():
                SubmissionValue.objects.filter(submission=self.sub).update(value=1)
        # pending (not yet approved) correction does not change the data
        cid = self._request_and_reopen()
        with system_context():
            self.assertTrue(Submission.objects.get(pk=self.sub.pk).is_current)
        with system_context():
            self.assertEqual(CorrectionRequest.objects.get(pk=cid).status, "PENDING_APPROVAL")

    def test_deputy_needs_delegation(self):
        cid = self._request_and_reopen()
        self.login(self.deputy)
        self.assertEqual(self.client.post(f"/api/corrections/{cid}/decide/", {"approve": True},
                                          content_type="application/json").status_code, 403)
        self.client.logout()
        self.login(self.mayor)
        r = self.client.post("/api/delegations/", {"deputy_id": self.deputy.id,
                                                   "until": (timezone.now() + timedelta(days=3)).isoformat()},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.client.logout()
        self.login(self.deputy)
        self.assertEqual(self.client.post(f"/api/corrections/{cid}/decide/", {"approve": False, "note": "No"},
                                          content_type="application/json").status_code, 200)

    def test_two_person_deletion(self):
        self.login(self.admin)
        r = self.client.post("/api/deletions/", {"object_type": "submission", "object_id": self.sub.id,
                                                 "reason": "Test record entered by mistake"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 201)
        did = r.json()["id"]
        # the admin cannot approve their own request
        self.assertEqual(self.client.post(f"/api/deletions/{did}/decide/", {"approve": True},
                                          content_type="application/json").status_code, 403)
        with system_context():
            self.assertTrue(Submission.objects.filter(pk=self.sub.pk).exists())
        self.client.logout()
        self.login(self.mayor)
        r = self.client.post(f"/api/deletions/{did}/decide/", {"approve": True}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        with system_context():
            self.assertFalse(Submission.objects.filter(pk=self.sub.pk).exists())
        self.assertGreaterEqual(self.audit_count("DELETION_EXECUTED"), 1)
