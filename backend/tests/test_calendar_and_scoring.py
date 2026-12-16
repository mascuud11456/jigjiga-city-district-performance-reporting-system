"""Pure unit tests: Ethiopian calendar, periods, scoring formulas (no DB)."""
from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from apps.analytics import scoring
from apps.common import ethcal
from apps.common import periods as P


class EthiopianCalendarTests(SimpleTestCase):
    def test_known_dates(self):
        self.assertEqual(ethcal.to_gregorian(2017, 1, 1), date(2024, 9, 11))   # Enkutatash 2017
        self.assertEqual(ethcal.to_gregorian(2016, 1, 1), date(2023, 9, 12))   # after leap Pagume 6
        self.assertEqual(ethcal.to_gregorian(2016, 11, 1), date(2024, 7, 8))   # Hamle 1 -> EFY 2017 starts
        self.assertEqual(ethcal.to_ethiopian(date(2026, 12, 16)), ethcal.EthDate(2019, 4, 7))

    def test_round_trip_ten_years(self):
        d = date(2020, 1, 1)
        while d < date(2030, 1, 1):
            e = ethcal.to_ethiopian(d)
            self.assertEqual(e.to_gregorian(), d)
            d = d.fromordinal(d.toordinal() + 1)

    def test_pagume_validation(self):
        self.assertTrue(ethcal.is_leap(2015))
        ethcal.EthDate(2015, 13, 6)
        with self.assertRaises(ValueError):
            ethcal.EthDate(2016, 13, 6)


class PeriodTests(SimpleTestCase):
    def test_efy_quarters(self):
        q1 = P.parse_key("EQ2019-1")
        self.assertEqual(q1.start, ethcal.to_gregorian(2018, 11, 1))  # Hamle 1
        self.assertEqual(q1.end, ethcal.to_gregorian(2019, 1, 30))    # Meskerem 30 (includes Pagume)
        q2 = P.parse_key("EQ2019-2")
        self.assertEqual((q2.start, q2.end), (ethcal.to_gregorian(2019, 2, 1), ethcal.to_gregorian(2019, 4, 30)))
        q3 = P.parse_key("EQ2019-3")
        self.assertEqual((q3.start, q3.end), (ethcal.to_gregorian(2019, 5, 1), ethcal.to_gregorian(2019, 7, 30)))
        q4 = P.parse_key("EQ2019-4")
        self.assertEqual((q4.start, q4.end), (ethcal.to_gregorian(2019, 8, 1), ethcal.to_gregorian(2019, 10, 30)))
        efy = P.parse_key("EFY2019")
        self.assertEqual((efy.start, efy.end), (q1.start, q4.end))

    def test_quarters_tile_the_year(self):
        for cal, ykey in ((P.EC, "EFY2019"), (P.GC, "GY2026")):
            year = P.parse_key(ykey)
            qs = P.children(year, P.QUARTER)
            self.assertEqual(len(qs), 4)
            self.assertEqual(sum(q.days for q in qs), year.days)
            months = P.children(year, P.MONTH)
            self.assertEqual(len(months), 13 if cal == P.EC else 12)

    def test_keys_round_trip_and_previous(self):
        for t in P.PERIOD_TYPES:
            for c in P.CALENDARS:
                p = P.period_for(date(2026, 7, 10), t, c)
                self.assertEqual(P.parse_key(p.key), p)
                self.assertEqual(P.previous(p).end.toordinal() + 1, p.start.toordinal())

    def test_invalid_keys(self):
        for bad in ("", "X2020", "EQ2019-5", "GM2026-13", "D2026-02-30", "EFYabc"):
            with self.assertRaises(ValueError):
                P.parse_key(bad)


class ScoringTests(SimpleTestCase):
    def test_acceptance_composite_82_95_100(self):
        c = scoring.composite(Decimal(82), Decimal(95), Decimal(100))
        self.assertEqual(scoring.q2(c), Decimal("86.65"))
        self.assertEqual(scoring.band(c), "GOOD")

    def test_achievement_higher_and_cap(self):
        self.assertEqual(scoring.achievement(80, 100), Decimal(80))
        self.assertEqual(scoring.achievement(200, 100), Decimal(120))
        self.assertIsNone(scoring.achievement(None, 100))
        self.assertIsNone(scoring.achievement(10, None))
        self.assertIsNone(scoring.achievement(10, 0))

    def test_achievement_lower_is_better(self):
        self.assertEqual(scoring.achievement(50, 40, "LOWER"), Decimal(80))
        self.assertEqual(scoring.achievement(0, 40, "LOWER"), Decimal(120))
        self.assertEqual(scoring.achievement(10, 40, "LOWER"), Decimal(120))  # capped

    def test_performance_weighted(self):
        p = scoring.performance([(Decimal(3), Decimal(100)), (Decimal(1), Decimal(60)), (Decimal(5), None)])
        self.assertEqual(p, Decimal(90))

    def test_bands_boundaries(self):
        cases = {"90": "EXCELLENT", "89.99": "GOOD", "75": "GOOD", "74.99": "SATISFACTORY", "60": "SATISFACTORY",
                 "59.99": "LOW", "50": "LOW", "49.99": "VERY_LOW", "0": "VERY_LOW"}
        for score, band in cases.items():
            self.assertEqual(scoring.band(Decimal(score)), band, score)

    def test_ranking_tie_breaks(self):
        rows = [scoring.Scored("A", Decimal(80), Decimal(90), Decimal(90)),
                scoring.Scored("B", Decimal(80), Decimal(95), Decimal(80)),   # wins on timeliness
                scoring.Scored("C", Decimal(80), Decimal(90), Decimal(95)),   # beats A on completeness
                scoring.Scored("D", Decimal(85), Decimal(10), Decimal(10)),
                scoring.Scored("E", Decimal(80), Decimal(90), Decimal(90))]   # full tie with A
        ordered = scoring.rank(rows)
        self.assertEqual([r.key for r in ordered[:3]], ["D", "B", "C"])
        self.assertEqual({r.key: r.rank for r in ordered}, {"D": 1, "B": 2, "C": 3, "A": 4, "E": 4})
