"""
Reporting periods in both calendars.

Period keys (stable, sortable within a type):
  DAY      D2026-12-16                    (both calendars)
  WEEK     W2026-51   ISO week Mon-Sun    (both calendars)
  MONTH    GM2026-12  | EM2019-04         (Gregorian | Ethiopian month)
  QUARTER  GQ2026-4   | EQ2019-2          (calendar quarter | EFY quarter)
  YEAR     GY2026     | EFY2019           (calendar year | Ethiopian fiscal year)

Ethiopian fiscal year (EFY) N runs Hamle 1, N-1 E.C. to Sene 30, N E.C.
  Q1 Hamle, Nehase, (Pagume), Meskerem
  Q2 Tikimt, Hidar, Tahsas
  Q3 Tir, Yekatit, Megabit
  Q4 Miyazya, Ginbot, Sene
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from . import ethcal

DAY, WEEK, MONTH, QUARTER, YEAR = "DAY", "WEEK", "MONTH", "QUARTER", "YEAR"
PERIOD_TYPES = [DAY, WEEK, MONTH, QUARTER, YEAR]
GC, EC = "GC", "EC"
CALENDARS = [GC, EC]

_EFY_QUARTER_START_MONTH = {1: (11, -1), 2: (2, 0), 3: (5, 0), 4: (8, 0)}  # (month, year offset)
_EFY_QUARTER_END = {1: (1, 0), 2: (4, 0), 3: (7, 0), 4: (10, 0)}


@dataclass(frozen=True)
class Period:
    type: str
    calendar: str
    key: str
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    def label(self, lang: str = "en") -> str:
        if self.type == DAY:
            e = ethcal.to_ethiopian(self.start)
            return f"{self.start.isoformat()} ({e.format(lang)})"
        if self.type == WEEK:
            return f"{self.key} ({self.start.isoformat()} – {self.end.isoformat()})"
        if self.calendar == EC:
            if self.type == MONTH:
                y, m = map(int, self.key[2:].split("-"))
                return f"{ethcal.MONTHS.get(lang, ethcal.MONTHS['en'])[m - 1]} {y} E.C."
            if self.type == QUARTER:
                y, q = self.key[2:].split("-")
                return f"Q{q} EFY {y}"
            return f"EFY {self.key[3:]}"
        if self.type == MONTH:
            return self.start.strftime("%B %Y")
        if self.type == QUARTER:
            return f"Q{self.key.split('-')[1]} {self.start.year}"
        return str(self.start.year)


def efy_of(d: date) -> int:
    e = ethcal.to_ethiopian(d)
    return e.year + 1 if e.month >= 11 else e.year


def efy_quarter_of_month(month: int) -> int:
    if month in (11, 12, 13, 1):
        return 1
    if month in (2, 3, 4):
        return 2
    if month in (5, 6, 7):
        return 3
    return 4


def _efy_quarter_bounds(efy: int, q: int):
    sm, sy = _EFY_QUARTER_START_MONTH[q]
    em, ey = _EFY_QUARTER_END[q]
    start = ethcal.to_gregorian(efy + sy, sm, 1)
    end = ethcal.to_gregorian(efy + ey, em, 30)
    return start, end


def period_for(d: date, ptype: str, calendar: str = GC) -> Period:
    if ptype == DAY:
        return Period(DAY, GC, f"D{d.isoformat()}", d, d)
    if ptype == WEEK:
        iso_year, iso_week, _ = d.isocalendar()
        start = d - timedelta(days=d.weekday())
        return Period(WEEK, GC, f"W{iso_year}-{iso_week:02d}", start, start + timedelta(days=6))
    if calendar == GC:
        if ptype == MONTH:
            start = d.replace(day=1)
            nxt = (start + timedelta(days=32)).replace(day=1)
            return Period(MONTH, GC, f"GM{d.year}-{d.month:02d}", start, nxt - timedelta(days=1))
        if ptype == QUARTER:
            q = (d.month - 1) // 3 + 1
            start = date(d.year, 3 * (q - 1) + 1, 1)
            end_month_start = date(d.year, 3 * q, 1)
            end = (end_month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            return Period(QUARTER, GC, f"GQ{d.year}-{q}", start, end)
        if ptype == YEAR:
            return Period(YEAR, GC, f"GY{d.year}", date(d.year, 1, 1), date(d.year, 12, 31))
    else:
        e = ethcal.to_ethiopian(d)
        if ptype == MONTH:
            start = ethcal.to_gregorian(e.year, e.month, 1)
            end = ethcal.to_gregorian(e.year, e.month, ethcal.month_length(e.year, e.month))
            return Period(MONTH, EC, f"EM{e.year}-{e.month:02d}", start, end)
        efy = efy_of(d)
        if ptype == QUARTER:
            q = efy_quarter_of_month(e.month)
            start, end = _efy_quarter_bounds(efy, q)
            return Period(QUARTER, EC, f"EQ{efy}-{q}", start, end)
        if ptype == YEAR:
            return Period(YEAR, EC, f"EFY{efy}", ethcal.to_gregorian(efy - 1, 11, 1), ethcal.to_gregorian(efy, 10, 30))
    raise ValueError(f"Unsupported period {ptype}/{calendar}")


_KEY_RE = re.compile(r"^(D|W|GM|GQ|GY|EM|EQ|EFY)(.+)$")


def parse_key(key: str) -> Period:
    m = _KEY_RE.match(key or "")
    if not m:
        raise ValueError("Invalid period key")
    prefix, rest = m.groups()
    try:
        if prefix == "D":
            return period_for(date.fromisoformat(rest), DAY)
        if prefix == "W":
            y, w = map(int, rest.split("-"))
            return period_for(date.fromisocalendar(y, w, 1), WEEK)
        if prefix == "GM":
            y, mo = map(int, rest.split("-"))
            return period_for(date(y, mo, 1), MONTH, GC)
        if prefix == "GQ":
            y, q = map(int, rest.split("-"))
            return period_for(date(y, 3 * (q - 1) + 1, 1), QUARTER, GC)
        if prefix == "GY":
            return period_for(date(int(rest), 1, 1), YEAR, GC)
        if prefix == "EM":
            y, mo = map(int, rest.split("-"))
            return period_for(ethcal.to_gregorian(y, mo, 1), MONTH, EC)
        if prefix == "EQ":
            y, q = map(int, rest.split("-"))
            if q not in (1, 2, 3, 4):
                raise ValueError
            return period_for(_efy_quarter_bounds(y, q)[0], QUARTER, EC)
        if prefix == "EFY":
            return period_for(ethcal.to_gregorian(int(rest), 1, 1), YEAR, EC)
    except (ValueError, KeyError) as exc:
        raise ValueError("Invalid period key") from exc
    raise ValueError("Invalid period key")


def previous(p: Period) -> Period:
    return period_for(p.start - timedelta(days=1), p.type, p.calendar)


def iter_days(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def children(p: Period, child_type: str):
    """Distinct child periods (of child_type, same calendar) fully inside p."""
    seen, out = set(), []
    for d in iter_days(p.start, p.end):
        c = period_for(d, child_type, p.calendar)
        if c.key not in seen and p.contains(c.start) and p.contains(c.end):
            seen.add(c.key)
            out.append(c)
    return out
