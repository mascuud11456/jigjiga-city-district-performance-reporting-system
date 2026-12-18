"""The dashboard must show a submission right away, even if scores were computed before it arrived."""
from django.utils import timezone

from apps.common import periods as P
from apps.submissions.schedule import EAT

from .base import JCATestCase


class DashboardFreshnessTests(JCATestCase):
    def test_new_submission_shows_without_refresh(self):
        today = timezone.now().astimezone(EAT).date()
        day = self.last_weekday(today)
        key = P.period_for(day, P.MONTH, P.EC).key
        self.set_target(self.ind_sum, self.d1, P.period_for(day, P.YEAR, P.EC).key, "100000")

        self.login(self.mayor)
        before = self.client.get(f"/api/dashboard/?period={key}").json()  # scores saved with no data
        row = next(r for r in before["ranking"] if r["district"]["id"] == self.d1.id)
        self.assertEqual(float(row["timeliness"]), 0)

        self.login(self.officer1)
        r = self.client.post("/api/submissions/", self.submit_payload(day, sum_v="5000"),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)

        self.login(self.mayor)
        after = self.client.get(f"/api/dashboard/?period={key}").json()
        row = next(r for r in after["ranking"] if r["district"]["id"] == self.d1.id)
        self.assertGreater(float(row["timeliness"]), 0)
        self.assertGreater(float(row["composite"]), 0)
        total = next(t for t in after["totals"] if t["code"] == "SUM1")
        self.assertEqual(float(total["total"]), 5000)
        self.assertEqual(float(total["districts"][str(self.d1.id)]), 5000)
        self.assertEqual(after["reports_in_period"], 1)
