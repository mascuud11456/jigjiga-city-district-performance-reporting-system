"""The official daily report: catalogue, daily targets, remarks, incident register, prepared by."""
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.analytics.evaluation import _load_targets, resolve_target
from apps.catalog.models import Indicator, Sector, SystemSettings
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.models import Submission
from apps.submissions.schedule import EAT, is_working_day

from .base import JCATestCase


class OfficialReportTests(JCATestCase):
    def setUp(self):
        super().setUp()
        call_command("load_catalog", stdout=open("/dev/null", "w"))
        with system_context():
            self.ind = {i.code: i for i in Indicator.objects.filter(is_active=True)}
        self.today = timezone.now().astimezone(EAT).date()
        self.day = self.last_weekday(self.today)

    def values(self, **over):
        v = {str(i.id): "0" for code, i in self.ind.items() if not code.startswith("EMG")}
        v[str(self.ind["REV-BUS"].id)] = "5000"
        v[str(self.ind["EMG-FIRE-REP"].id)] = "2"
        v[str(self.ind["EMG-FIRE-RES"].id)] = "1"
        v.update(over)
        return v

    def submit(self, details, **over):
        self.login(self.officer1)
        return self.client.post("/api/submissions/", {
            "form_type": "DAILY", "report_date": self.day.isoformat(), "values": self.values(**over),
            "challenges": "Biyo la'aan", "details": details}, content_type="application/json")

    def test_catalogue_matches_paper_form(self):
        with system_context():
            active = {s.code: s.layout for s in Sector.objects.filter(is_active=True)}
            self.assertEqual(active, {"REV": "TARGET_TOTAL", "SEC": "TARGET_REMARKS", "EMG": "MATRIX"})
            self.assertEqual(Indicator.objects.filter(is_active=True, sector__code="REV").count(), 7)
            self.assertEqual(Indicator.objects.filter(is_active=True, sector__code="SEC").count(), 10)
            self.assertEqual(Indicator.objects.filter(is_active=True, sector__code="EMG").count(), 24)
            self.assertFalse(Indicator.objects.get(code="SUM1").is_active)  # old placeholder kept, inactive
        call_command("load_catalog", stdout=open("/dev/null", "w"))  # idempotent
        with system_context():
            self.assertEqual(Indicator.objects.filter(is_active=True).count(), 41)

    def test_leadership_sets_daily_targets_officer_cannot(self):
        body = {"values": [{"district": self.d1.id, "indicator": self.ind["REV-BUS"].id, "value": "4000"}]}
        self.login(self.officer1)
        self.assertEqual(self.client.post("/api/targets/", body, content_type="application/json").status_code, 403)
        self.login(self.mayor)
        r = self.client.post("/api/targets/", body, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        g = self.client.get("/api/targets/").json()
        self.assertEqual(g["values"][str(self.d1.id)][str(self.ind["REV-BUS"].id)], "4000")
        self.assertEqual([s["code"] for s in g["sectors"]], ["REV", "SEC"])  # emergencies have no targets
        self.assertEqual(self.audit_count("TARGETS_UPDATED"), 1)
        bad = {"values": [{"district": self.d1.id, "indicator": self.ind["REV-BUS"].id, "value": "-5"}]}
        self.assertEqual(self.client.post("/api/targets/", bad, content_type="application/json").status_code, 400)

        # The officer sees the daily target on the form; a week's target is value x working days.
        self.login(self.officer1)
        form = self.client.get(f"/api/forms/?form_type=DAILY&date={self.day.isoformat()}").json()
        rev = next(s for s in form["sectors"] if s["code"] == "REV")
        self.assertEqual(Decimal(next(i for i in rev["indicators"] if i["code"] == "REV-BUS")["target"]), 4000)
        self.assertEqual(form["available_forms"], ["DAILY"])
        with system_context():
            targets = _load_targets([self.d1.id])
            cfg = SystemSettings.load()
            week = P.period_for(self.day - timedelta(days=14), P.WEEK)
            days = sum(1 for d in P.iter_days(week.start, week.end) if is_working_day(d, cfg))
            self.assertEqual(resolve_target(week, self.ind["REV-BUS"], self.d1.id, targets, cfg, self.today),
                             Decimal(4000 * days))
            # The next fiscal year inherits the figure until it is changed.
            later = P.period_for(week.start + timedelta(days=400), P.WEEK)
            self.assertIsNotNone(resolve_target(later, self.ind["REV-BUS"], self.d1.id, targets, cfg,
                                                later.end))

    def test_submit_with_remarks_incidents_and_prepared_by(self):
        details = {
            "remarks": {"SEC-PATROL": "Laba roond habeenkii", "EMG:FIRE": "Suuqa weyn", "HACK": "x"},
            "incidents": [{"when": "2026-12-18 09:30", "type": "Dab", "location": "Suuqa", "description": "Dukaan",
                           "action": "Dab-demis", "institution": "Dab-damiska", "status": "RESOLVED"},
                          {"type": "", "location": ""}],
            "prepared_by": "Cali Axmed",
        }
        r = self.submit(details)
        self.assertEqual(r.status_code, 201, r.content)
        with system_context():
            sub = Submission.objects.get(receipt_no=r.json()["receipt"]["receipt_no"])
        self.assertEqual(sub.details["remarks"], {"EMG:FIRE": "Suuqa weyn", "SEC-PATROL": "Laba roond habeenkii"})
        self.assertEqual(len(sub.details["incidents"]), 1)  # blank row dropped
        self.assertEqual(sub.details["prepared_by"], "Cali Axmed")

        # Locked like the rest of the submission.
        with self.assertRaises(DatabaseError), transaction.atomic(), system_context():
            Submission.objects.filter(pk=sub.pk).update(details={"prepared_by": "someone else"})

        # Leadership sees the report in the official layout.
        self.login(self.mayor)
        d = self.client.get(f"/api/data/submissions/{sub.id}/").json()
        self.assertEqual(d["details"]["prepared_by"], "Cali Axmed")
        self.assertEqual([s["code"] for s in d["sectors"]], ["REV", "SEC", "EMG"])
        self.assertEqual(d["sectors"][2]["layout_meta"]["columns"][0]["code"], "REP")

    def test_incident_without_type_is_rejected(self):
        r = self.submit({"incidents": [{"location": "Suuqa", "description": "x"}]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("incidents.0.type", r.json()["errors"])

    def test_correction_keeps_details_unless_replaced(self):
        r = self.submit({"prepared_by": "Cali Axmed"})
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.json()["receipt"]["id"]
        cid = self.client.post(f"/api/submissions/{sid}/corrections/", {"reason": "Tirada dakhliga waa khalad"},
                               content_type="application/json").json()["id"]
        self.login(self.admin)
        self.client.post(f"/api/corrections/{cid}/reopen/")
        self.login(self.officer1)
        self.client.post(f"/api/corrections/{cid}/propose/", {"values": self.values(**{
            str(self.ind["REV-BUS"].id): "6000"})}, content_type="application/json")
        self.login(self.mayor)
        r = self.client.post(f"/api/corrections/{cid}/decide/", {"approve": True}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        with system_context():
            new = Submission.objects.get(is_current=True, district=self.d1)
        self.assertEqual(new.version, 2)
        self.assertEqual(new.details["prepared_by"], "Cali Axmed")
