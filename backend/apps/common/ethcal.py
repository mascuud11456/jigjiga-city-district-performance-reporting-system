"""
Ethiopian (Ge'ez) calendar <-> Gregorian conversion via Julian Day Numbers.

Ethiopian year: 12 months of 30 days + Pagume (5 days, 6 in a leap year,
i.e. when (year + 1) % 4 == 0). Epoch: Amete Mihret, JDN 1723856.
"""
from dataclasses import dataclass
from datetime import date

JD_EPOCH = 1723856
_GREG_ORDINAL_TO_JDN = 1721425

MONTHS = {
    "en": ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit",
           "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"],
    "am": ["መስከረም", "ጥቅምት", "ኅዳር", "ታኅሣሥ", "ጥር", "የካቲት", "መጋቢት",
           "ሚያዝያ", "ግንቦት", "ሰኔ", "ሐምሌ", "ነሐሴ", "ጳጉሜን"],
    # Somali usage in the region follows the Ethiopian month names.
    "so": ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit",
           "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"],
}


@dataclass(frozen=True, order=True)
class EthDate:
    year: int
    month: int
    day: int

    def __post_init__(self):
        if not 1 <= self.month <= 13:
            raise ValueError("Ethiopian month must be 1..13")
        max_day = 30 if self.month <= 12 else (6 if is_leap(self.year) else 5)
        if not 1 <= self.day <= max_day:
            raise ValueError(f"Invalid day {self.day} for Ethiopian month {self.month}")

    def to_gregorian(self) -> date:
        return to_gregorian(self.year, self.month, self.day)

    def format(self, lang: str = "en") -> str:
        names = MONTHS.get(lang, MONTHS["en"])
        return f"{names[self.month - 1]} {self.day}, {self.year}"

    def iso(self) -> str:
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


def is_leap(eth_year: int) -> bool:
    return (eth_year + 1) % 4 == 0


def _eth_to_jdn(year: int, month: int, day: int) -> int:
    return (JD_EPOCH + 365) + 365 * (year - 1) + year // 4 + 30 * month + day - 31


def _jdn_to_eth(jdn: int) -> EthDate:
    r = (jdn - JD_EPOCH) % 1461
    n = (r % 365) + 365 * (r // 1460)
    year = 4 * ((jdn - JD_EPOCH) // 1461) + r // 365 - r // 1460
    return EthDate(year, n // 30 + 1, n % 30 + 1)


def to_gregorian(year: int, month: int, day: int) -> date:
    EthDate(year, month, day)  # validate
    return date.fromordinal(_eth_to_jdn(year, month, day) - _GREG_ORDINAL_TO_JDN)


def to_ethiopian(d: date) -> EthDate:
    return _jdn_to_eth(d.toordinal() + _GREG_ORDINAL_TO_JDN)


def month_length(year: int, month: int) -> int:
    return 30 if month <= 12 else (6 if is_leap(year) else 5)
