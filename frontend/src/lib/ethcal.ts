/** Ethiopian calendar conversion (JDN method) – mirrors backend apps/common/ethcal.py. */
const JD_EPOCH = 1723856;
const MONTHS: Record<string, string[]> = {
  en: ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit", "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"],
  so: ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit", "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"],
  am: ["መስከረም", "ጥቅምት", "ኅዳር", "ታኅሣሥ", "ጥር", "የካቲት", "መጋቢት", "ሚያዝያ", "ግንቦት", "ሰኔ", "ሐምሌ", "ነሐሴ", "ጳጉሜን"],
};

function gregToJdn(y: number, m: number, d: number) {
  const a = Math.floor((14 - m) / 12);
  const yy = y + 4800 - a;
  const mm = m + 12 * a - 3;
  return d + Math.floor((153 * mm + 2) / 5) + 365 * yy + Math.floor(yy / 4) - Math.floor(yy / 100) + Math.floor(yy / 400) - 32045;
}

export function toEthiopian(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  const jdn = gregToJdn(y, m, d);
  const r = (((jdn - JD_EPOCH) % 1461) + 1461) % 1461;
  const n = (r % 365) + 365 * Math.floor(r / 1460);
  const year = 4 * Math.floor((jdn - JD_EPOCH) / 1461) + Math.floor(r / 365) - Math.floor(r / 1460);
  return { year, month: Math.floor(n / 30) + 1, day: (n % 30) + 1 };
}

export function formatEthiopian(iso: string, lang = "so") {
  const e = toEthiopian(iso);
  return `${(MONTHS[lang] || MONTHS.en)[e.month - 1]} ${e.day}, ${e.year} E.C.`;
}

/** Today's date in East Africa Time (UTC+3) as YYYY-MM-DD. */
export function todayEAT() {
  return new Date(Date.now() + 3 * 3600_000).toISOString().slice(0, 10);
}
