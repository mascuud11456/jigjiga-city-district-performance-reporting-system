"""Aggregation roll-ups (SUM/AVG/LAST/MAX, both calendars) and period evaluation."""
from datetime import date, timedelta
from decimal import Decimal

from apps.analytics.aggregation import run_aggregation
from apps.analytics.evaluation import evaluate_period
from apps.analytics.models import Aggregate, Evaluation
from apps.catalog.models import Indicator
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.models import Submission, SubmissionValue

from .base import JCATestCase


def put_values(district, officer, day, values, form="DAILY", late=False):
    """Insert a locked submission directly (bypasses date windows) for aggregation tests."""
    from apps.submissions.schedule import slot_for
    from apps.catalog.models import SystemSettings

    slot = slot_for(form, day, SystemSettings.load())
    n = Submission.objects.filter(receipt_no__startswith=f"JJG-D{district.number}-{day:%Y%m%d}").count() + 1
    sub = Submission.objects.create(district=district, form_type=form, report_date=day, slot_key=slot.key,
                                    submitted_by=officer, submitted_at=slot.deadline, deadline_at=slot.deadline,
                                    is_late=late, receipt_no=f"JJG-D{district.number}-{day:%Y%m%d}-{n:03d}",
                                    content_hash="x" * 64, required_expected=2,
                                    required_filled=sum(1 for k, v in values.items() if v is not None and
                                                        Indicator.objects.get(pk=k).required))
    SubmissionValue.objects.bulk_create([SubmissionValue(submission=sub, indicator_id=k, district=district,
                                                         report_date=day, value=v) for k, v in values.items()])
    return sub


class AggregationTests(JCATestCase):
    def setUp(self):
        super().setUp()
        with system_context():
            self.ind_last = Indicator.objects.create(sector=self.sector, code="LAST1", name_so="Last", unit="x",
                                                     aggregation="LAST", required=False)
            # Hidar 2019 E.C. = 2026-11-10 .. 2026-12-09 ; spans Gregorian Nov and Dec
            self.days = [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2)]
            for i, d in enumerate(self.days):
                put_values(self.d1, self.officer1, d, {self.ind_sum.id: Decimal(10 * (i + 1)),
                                                       self.ind_avg.id: Decimal(60 + 10 * i),
                                                       self.ind_opt.id: Decimal([5, 9, 7][i]),
                                                       self.ind_last.id: Decimal(100 + i)})
            run_aggregation(self.days[0], self.days[-1])

    def agg(self, key, ind):
        with system_context():
            return Aggregate.objects.get(district=self.d1, indicator=ind, period_key=key)

    def test_daily(self):
        self.assertEqual(self.agg("D2026-12-01", self.ind_sum).value, Decimal(20))

    def test_weekly_all_types(self):
        wk = P.period_for(self.days[0], P.WEEK).key  # Mon 30 Nov .. Sun 6 Dec 2026
        self.assertEqual(self.agg(wk, self.ind_sum).value, Decimal(60))
        self.assertEqual(self.agg(wk, self.ind_avg).value, Decimal(70))
        self.assertEqual(self.agg(wk, self.ind_opt).value, Decimal(9))
        self.assertEqual(self.agg(wk, self.ind_last).value, Decimal(102))

    def test_gregorian_month_split_and_ethiopian_month(self):
        self.assertEqual(self.agg("GM2026-11", self.ind_sum).value, Decimal(10))
        self.assertEqual(self.agg("GM2026-12", self.ind_sum).value, Decimal(50))
        self.assertEqual(self.agg("EM2019-03", self.ind_sum).value, Decimal(60))  # Hidar 2019
        self.assertEqual(self.agg("EM2019-03", self.ind_avg).value, Decimal(70))

    def test_rollup_quarter_and_year_exact(self):
        self.assertEqual(self.agg("EQ2019-2", self.ind_sum).value, Decimal(60))
        self.assertEqual(self.agg("EFY2019", self.ind_sum).value, Decimal(60))
        self.assertEqual(self.agg("EFY2019", self.ind_avg).value, Decimal(70))  # avg of raw, not avg of avgs
        self.assertEqual(self.agg("EFY2019", self.ind_last).value, Decimal(102))
        self.assertEqual(self.agg("GQ2026-4", self.ind_sum).value, Decimal(60))
        self.assertEqual(self.agg("GY2026", self.ind_opt).value, Decimal(9))

    def test_superseded_values_excluded(self):
        with system_context():
            sub = Submission.objects.get(district=self.d1, report_date=self.days[1])
            Submission.objects.filter(pk=sub.pk).update(is_current=False, status="SUPERSEDED")
            run_aggregation(self.days[1], self.days[1])
        self.assertEqual(self.agg("EM2019-03", self.ind_sum).value, Decimal(40))


class EvaluationTests(JCATestCase):
    def test_monthly_evaluation_and_ranking(self):
        period = P.parse_key("GM2026-11")
        with system_context():
            for d in P.iter_days(period.start, period.end):
                if d.weekday() < 5:
                    put_values(self.d1, self.officer1, d, {self.ind_sum.id: Decimal(100), self.ind_avg.id: Decimal(90)})
                    put_values(self.d2, self.officer2, d, {self.ind_sum.id: Decimal(50), self.ind_avg.id: Decimal(90)},
                               late=d.day % 2 == 0)
            run_aggregation(period.start, period.end)
        working = sum(1 for d in P.iter_days(period.start, period.end) if d.weekday() < 5)
        for district in (self.d1, self.d2):
            self.set_target(self.ind_sum, district, "GM2026-11", 100 * working)
            self.set_target(self.ind_avg, district, "GM2026-11", 90)
        evals = evaluate_period(period, now=self.at(date(2026, 12, 15)))
        e1, e2 = evals
        self.assertEqual((e1.district, e1.rank), (self.d1, 1))
        self.assertEqual(e1.performance, Decimal("100.00"))
        self.assertEqual(e1.timeliness, Decimal("100.00"))
        self.assertEqual(e1.completeness, Decimal("100.00"))
        self.assertEqual(e1.composite, Decimal("100.00"))
        self.assertEqual(e1.band, "EXCELLENT")
        # D2: sum achievement 50% (w2), avg 100% (w1) -> P = 66.67
        self.assertEqual(e2.performance, Decimal("66.67"))
        late_days = sum(1 for d in P.iter_days(period.start, period.end) if d.weekday() < 5 and d.day % 2 == 0)
        self.assertEqual(e2.timeliness, (Decimal(working - late_days) / working * 100).quantize(Decimal("0.01")))
        self.assertEqual(e2.rank, 2)

    def test_yearly_target_prorated_and_missing_submissions_lower_scores(self):
        period = P.parse_key("GM2026-11")
        self.set_target(self.ind_sum, self.d1, "GY2026", 1000)
        with system_context():
            put_values(self.d1, self.officer1, date(2026, 11, 2), {self.ind_sum.id: Decimal(10),
                                                                   self.ind_avg.id: Decimal(90)})
            run_aggregation(period.start, period.end)
        ev = {e.district_id: e for e in evaluate_period(period, now=self.at(date(2026, 12, 15)))}
        working = sum(1 for d in P.iter_days(period.start, period.end) if d.weekday() < 5)
        self.assertEqual(ev[self.d1.id].expected_submissions, working)
        self.assertEqual(ev[self.d1.id].on_time_submissions, 1)
        detail = next(r for r in ev[self.d1.id].details["indicators"] if r["code"] == "SUM1")
        year_working = sum(1 for d in P.iter_days(date(2026, 1, 1), date(2026, 12, 31)) if d.weekday() < 5)
        self.assertEqual(Decimal(detail["target"]), (Decimal(1000) * working / year_working).quantize(Decimal("0.0001")))
        self.assertEqual(ev[self.d2.id].timeliness, Decimal("0.00"))
        self.assertEqual(ev[self.d2.id].rank, 2)

    def test_rank_change_vs_previous_period(self):
        for key in ("GM2026-10", "GM2026-11"):
            evaluate_period(P.parse_key(key), now=self.at(date(2026, 12, 15)))
        with system_context():
            e = Evaluation.objects.filter(period_key="GM2026-11").first()
        self.assertIsNotNone(e.previous_rank)
        self.assertIsNotNone(e.previous_composite)
