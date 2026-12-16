"""
Evaluation formulas (spec §4). Pure functions on Decimals – no database access.

  Achievement %  higher-better: actual / target x 100
                 lower-better:  target / actual x 100   (actual = 0 -> cap)
                 capped at `cap` (default 120), floored at 0
  Performance    sum(weight x achievement) / sum(weight)
  Timeliness     on-time / expected x 100
  Completeness   required filled / required expected x 100
  Composite      0.70 P + 0.15 T + 0.15 C   (weights editable)
  Bands          >=90 Excellent, >=75 Good, >=60 Satisfactory, >=50 Low, else Very low
  Ranking        composite desc, then timeliness desc, then completeness desc
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

D0, D100, D120 = Decimal("0"), Decimal("100"), Decimal("120")
TWO = Decimal("0.01")


def q2(x: Decimal) -> Decimal:
    return Decimal(x).quantize(TWO, rounding=ROUND_HALF_UP)


def achievement(actual, target, direction="HIGHER", cap=D120):
    """Return achievement % or None when it cannot be computed (no target / no actual)."""
    if actual is None or target is None:
        return None
    actual, target, cap = Decimal(actual), Decimal(target), Decimal(cap)
    if direction == "LOWER":
        if actual == 0:
            return cap
        if target <= 0:
            return D0  # target of zero incidents but some occurred
        value = target / actual * D100
    else:
        if target <= 0:
            return None
        value = actual / target * D100
    return max(D0, min(cap, value))


def performance(items):
    """items: iterable of (weight, achievement). Items with achievement None are excluded."""
    num = den = D0
    for weight, ach in items:
        if ach is None:
            continue
        num += Decimal(weight) * Decimal(ach)
        den += Decimal(weight)
    return num / den if den else D0


def ratio_pct(part, whole):
    return Decimal(part) / Decimal(whole) * D100 if whole else D0


def composite(perf, timeliness, completeness, w_perf=Decimal("0.70"), w_time=Decimal("0.15"),
              w_comp=Decimal("0.15")):
    return Decimal(w_perf) * Decimal(perf) + Decimal(w_time) * Decimal(timeliness) + \
        Decimal(w_comp) * Decimal(completeness)


DEFAULT_BANDS = [(90, "EXCELLENT"), (75, "GOOD"), (60, "SATISFACTORY"), (50, "LOW"), (0, "VERY_LOW")]


def band(score, bands=None):
    """bands: list of dicts {"min", "code"} or tuples (min, code); evaluated on the 2-dp score."""
    pairs = [(Decimal(str(b["min"])), b["code"]) if isinstance(b, dict) else (Decimal(str(b[0])), b[1])
             for b in (bands or DEFAULT_BANDS)]
    s = q2(score)
    for minimum, code in sorted(pairs, key=lambda p: p[0], reverse=True):
        if s >= minimum:
            return code
    return pairs[-1][1]


@dataclass
class Scored:
    key: object
    composite: Decimal
    timeliness: Decimal
    completeness: Decimal
    rank: int = field(default=0)


def rank(rows):
    """
    Assign ranks 1..n. Ties on composite are broken by timeliness, then
    completeness (all compared at 2 decimals). Rows equal on all three share
    a rank (competition ranking: 1, 2, 2, 4).
    """
    def sort_key(r):
        return (q2(r.composite), q2(r.timeliness), q2(r.completeness))

    ordered = sorted(rows, key=sort_key, reverse=True)
    prev_key, prev_rank = None, 0
    for i, r in enumerate(ordered, start=1):
        k = sort_key(r)
        r.rank = prev_rank if k == prev_key else i
        prev_key, prev_rank = k, r.rank
    return ordered
