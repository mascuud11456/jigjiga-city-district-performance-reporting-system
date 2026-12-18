"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

export type Lang = "so" | "am" | "en";
export const LANGS: { code: Lang; label: string }[] = [
  { code: "so", label: "Soomaali" },
  { code: "am", label: "አማርኛ" },
  { code: "en", label: "English" },
];

// Somali is the default. Native speakers in the City Administration should review these strings.
const D = {
  app_name: { so: "Nidaamka Warbixinta Waxqabadka Degmooyinka", am: "የወረዳዎች አፈጻጸም ሪፖርት ሥርዓት", en: "District Performance Reporting System" },
  office: { so: "Maamulka Magaalada Jigjiga", am: "የጅግጅጋ ከተማ አስተዳደር", en: "Jigjiga City Administration" },
  login: { so: "Gal", am: "ግባ", en: "Sign in" },
  logout: { so: "Ka bax", am: "ውጣ", en: "Sign out" },
  username: { so: "Magaca isticmaalaha", am: "የተጠቃሚ ስም", en: "Username" },
  password: { so: "Erayga sirta", am: "የይለፍ ቃል", en: "Password" },
  mfa_title: { so: "Xaqiijinta labaad", am: "ሁለተኛ ደረጃ ማረጋገጫ", en: "Second-factor verification" },
  mfa_code: { so: "Koodhka 6-da god", am: "ባለ 6 አሃዝ ኮድ", en: "6-digit code" },
  mfa_enrol: { so: "Ku iskaan garee koodhka QR app-ka xaqiijinta (Google/Microsoft Authenticator), kadibna geli koodhka.", am: "የQR ኮዱን በማረጋገጫ መተግበሪያ ይቃኙ፣ ከዚያ ኮዱን ያስገቡ።", en: "Scan the QR code with an authenticator app, then enter the code." },
  mfa_email: { so: "Koodh iigu dir iimaylka", am: "ኮድ በኢሜይል ላክልኝ", en: "Send me a code by e-mail" },
  verify: { so: "Xaqiiji", am: "አረጋግጥ", en: "Verify" },
  session_expired: { so: "Fadhigu wuu dhacay (15 daqiiqo firaaqo). Fadlan mar kale gal.", am: "ክፍለ ጊዜው አብቅቷል (15 ደቂቃ)። እባክዎ እንደገና ይግቡ።", en: "Session expired after 15 minutes of inactivity. Please sign in again." },
  idle_warning: { so: "Fadhigaagu wuxuu dhacayaa 1 daqiiqo gudaheed.", am: "ክፍለ ጊዜዎ በ1 ደቂቃ ውስጥ ያበቃል።", en: "Your session will expire in 1 minute." },
  stay: { so: "Sii joog", am: "ቀጥል", en: "Stay signed in" },
  // navigation
  nav_submit: { so: "Gudbi Xogta", am: "መረጃ አስገባ", en: "Submit data" },
  nav_receipts: { so: "Rasiidyadayda", am: "ደረሰኞቼ", en: "My receipts" },
  nav_dashboard: { so: "Dashboard", am: "ዳሽቦርድ", en: "Dashboard" },
  nav_reports: { so: "Warbixinno", am: "ሪፖርቶች", en: "Reports" },
  nav_corrections: { so: "Codsiyada Saxitaanka", am: "የእርማት ጥያቄዎች", en: "Corrections" },
  nav_admin: { so: "Maamulka", am: "አስተዳደር", en: "Administration" },
  // submission
  form_daily: { so: "Maalinle", am: "ዕለታዊ", en: "Daily" },
  form_weekly: { so: "Toddobaadle", am: "ሳምንታዊ", en: "Weekly" },
  form_monthly: { so: "Bille", am: "ወርሃዊ", en: "Monthly" },
  district: { so: "Degmada", am: "ወረዳ", en: "District" },
  report_date: { so: "Taariikhda warbixinta", am: "የሪፖርት ቀን", en: "Report date" },
  deadline: { so: "Waqtiga kama dambaysta", am: "የመጨረሻ ጊዜ", en: "Deadline" },
  comments: { so: "Faallooyin", am: "አስተያየቶች", en: "Comments" },
  challenges: { so: "Caqabadaha", am: "ተግዳሮቶች", en: "Challenges" },
  attachment: { so: "Lifaaq (PDF/JPG/PNG, ugu badnaan 5 MB)", am: "አባሪ (PDF/JPG/PNG፣ እስከ 5 MB)", en: "Attachment (PDF/JPG/PNG, max 5 MB)" },
  required: { so: "qasab", am: "ግዴታ", en: "required" },
  save_draft: { so: "Kaydi qabyo ahaan", am: "ረቂቅ አስቀምጥ", en: "Save draft" },
  submit: { so: "Gudbi oo xir", am: "አስገባና ቆልፍ", en: "Submit and lock" },
  confirm_submit: { so: "Kadib gudbinta wax laguma beddeli karo codsi saxitaan la'aan. Ma hubtaa?", am: "ከገባ በኋላ ያለ እርማት ጥያቄ ሊቀየር አይችልም። እርግጠኛ ነዎት?", en: "After submission the data is locked and can only change through a correction request. Continue?" },
  already_submitted: { so: "Muddadan horay ayaa loo gudbiyay", am: "ለዚህ ጊዜ አስቀድሞ ገብቷል", en: "Already submitted for this period" },
  receipt: { so: "Rasiid", am: "ደረሰኝ", en: "Receipt" },
  receipt_ok: { so: "Si guul leh ayaa loo gudbiyay oo waa la xiray.", am: "በተሳካ ሁኔታ ገብቶ ተቆልፏል።", en: "Submitted successfully and locked." },
  offline: { so: "Internet ma jiro – qabyada waxaa lagu kaydiyay qalabkan (sir ahaan) waxaana la diri doonaa marka internetku soo laabto.", am: "ኢንተርኔት የለም – ረቂቁ በዚህ መሣሪያ ላይ በምሥጢር ተቀምጧል፣ ሲገናኝ ይላካል።", en: "Offline – the draft is stored encrypted on this device and will be sent when you are back online." },
  pending_sync: { so: "Qabyo sugaya dirid", am: "ለመላክ የሚጠብቁ ረቂቆች", en: "Drafts waiting to sync" },
  sync_now: { so: "Hadda dir", am: "አሁን ላክ", en: "Sync now" },
  late: { so: "Daahay", am: "ዘግይቷል", en: "Late" },
  on_time: { so: "Waqtigiisa", am: "በሰዓቱ", en: "On time" },
  version: { so: "Nooca", am: "ስሪት", en: "Version" },
  request_correction: { so: "Codso saxitaan", am: "እርማት ጠይቅ", en: "Request correction" },
  reason: { so: "Sababta", am: "ምክንያት", en: "Reason" },
  status: { so: "Xaaladda", am: "ሁኔታ", en: "Status" },
  enter_corrected: { so: "Geli qiimayaasha la saxay", am: "የታረሙ እሴቶችን ያስገቡ", en: "Enter corrected values" },
  send: { so: "Dir", am: "ላክ", en: "Send" },
  cancel: { so: "Jooji", am: "ሰርዝ", en: "Cancel" },
  // dashboard
  period: { so: "Muddada", am: "ወቅት", en: "Period" },
  calendar: { so: "Kalandarka", am: "የቀን መቁጠሪያ", en: "Calendar" },
  cal_ec: { so: "Itoobiya (E.C.)", am: "ኢትዮጵያ (ዓ.ም.)", en: "Ethiopian (E.C.)" },
  cal_gc: { so: "Gregorian (G.C.)", am: "ግሪጎሪያን (እ.ኤ.አ.)", en: "Gregorian (G.C.)" },
  day: { so: "Maalin", am: "ቀን", en: "Day" },
  week: { so: "Toddobaad", am: "ሳምንት", en: "Week" },
  month: { so: "Bil", am: "ወር", en: "Month" },
  quarter: { so: "Rubuc", am: "ሩብ ዓመት", en: "Quarter" },
  year: { so: "Sannad", am: "ዓመት", en: "Year" },
  sector: { so: "Waaxda", am: "ዘርፍ", en: "Sector" },
  all: { so: "Dhammaan", am: "ሁሉም", en: "All" },
  avg_composite: { so: "Celceliska dhibcaha guud", am: "አማካይ ጥምር ውጤት", en: "Average composite" },
  timeliness: { so: "Waqtiga", am: "ወቅታዊነት", en: "Timeliness" },
  completeness: { so: "Dhammaystirnaanta", am: "ሙሉነት", en: "Completeness" },
  performance: { so: "Waxqabad", am: "አፈጻጸም", en: "Performance" },
  composite: { so: "Dhibcaha guud", am: "ጥምር ውጤት", en: "Composite" },
  submitted_today: { so: "La gudbiyay maanta", am: "ዛሬ የገቡ", en: "Submitted today" },
  below_60: { so: "Ka hooseeya 60%", am: "ከ60% በታች", en: "Below 60%" },
  today_status: { so: "Xaaladda gudbinta maanta", am: "የዛሬ ሪፖርት ሁኔታ", en: "Today's submission status" },
  st_submitted: { so: "La gudbiyay", am: "ገብቷል", en: "Submitted" },
  st_late: { so: "Daahay", am: "ዘግይቷል", en: "Late" },
  st_missing: { so: "Maqan", am: "አልገባም", en: "Missing" },
  st_pending: { so: "Sugaya", am: "በመጠባበቅ ላይ", en: "Pending" },
  st_not_expected: { so: "Fasax", am: "የእረፍት ቀን", en: "Not a working day" },
  ranking: { so: "Kala horreynta", am: "ደረጃ", en: "Ranking" },
  rank: { so: "Kaalin", am: "ደረጃ", en: "Rank" },
  band: { so: "Heerka", am: "ምድብ", en: "Band" },
  change: { so: "Isbeddel", am: "ለውጥ", en: "Change" },
  trend: { so: "Isbeddelka dhibcaha guud", am: "የጥምር ውጤት አዝማሚያ", en: "Composite trend" },
  sector_cmp: { so: "Isbarbardhigga waaxyaha (gaaritaan %)", am: "የዘርፎች ንጽጽር (ክንውን %)", en: "Sector comparison (achievement %)" },
  alerts: { so: "Digniinno", am: "ማንቂያዎች", en: "Alerts" },
  drilldown: { so: "Faahfaahin", am: "ዝርዝር", en: "Drill-down" },
  indicator: { so: "Tilmaame", am: "አመልካች", en: "Indicator" },
  target: { so: "Hadaf", am: "ዕቅድ", en: "Target" },
  actual: { so: "Dhab ahaan", am: "ክንውን", en: "Actual" },
  achievement: { so: "Gaaritaan %", am: "ክንውን %", en: "Achievement %" },
  entries: { so: "Gelinnada maalinlaha", am: "ዕለታዊ መረጃዎች", en: "Daily entries" },
  export: { so: "Soo saar", am: "ላክ", en: "Export" },
  delegation: { so: "Wakiilasho oggolaansho (Ku-xigeen)", am: "የማጽደቅ ውክልና (ምክትል)", en: "Approval delegation (Deputy)" },
  delegate: { so: "Wakiil ka dhig", am: "ውክልና ስጥ", en: "Delegate" },
  revoke: { so: "Ka noqo", am: "ሰርዝ", en: "Revoke" },
  refresh: { so: "Cusboonaysii", am: "አድስ", en: "Refresh" },
  table_view: { so: "Muuji shax ahaan", am: "እንደ ሠንጠረዥ አሳይ", en: "Show as table" },
  back: { so: "Dib u noqo", am: "ተመለስ", en: "Back" },
  // reports
  new_report: { so: "Warbixin cusub", am: "አዲስ ሪፖርት", en: "New report" },
  kind: { so: "Nooca", am: "ዓይነት", en: "Type" },
  language: { so: "Luqadda", am: "ቋንቋ", en: "Language" },
  create: { so: "Samee", am: "ፍጠር", en: "Create" },
  approve: { so: "Ansixi", am: "አጽድቅ", en: "Approve" },
  reject: { so: "Diid", am: "ውድቅ አድርግ", en: "Reject" },
  reopen: { so: "Dib u fur", am: "እንደገና ክፈት", en: "Reopen" },
  approved: { so: "La ansixiyay", am: "ጸድቋል", en: "Approved" },
  draft: { so: "Qabyo", am: "ረቂቅ", en: "Draft" },
  link_expires: { so: "Xiriirku wuxuu dhacayaa 10 daqiiqo kadib.", am: "ሊንኩ በ10 ደቂቃ ውስጥ ያበቃል።", en: "The download link expires in 10 minutes." },
  audit_log: { so: "Diiwaanka hubinta", am: "የኦዲት መዝገብ", en: "Audit log" },
  storage: { so: "Kaydka", am: "ማከማቻ", en: "Storage" },
  config: { so: "Habaynta (isticmaalayaal, tilmaamayaal, hadafyo)", am: "ውቅር (ተጠቃሚዎች፣ አመልካቾች፣ ዕቅዶች)", en: "Configuration (users, indicators, targets)" },
  deletions: { so: "Codsiyada tirtirka (2 qof)", am: "የመሰረዝ ጥያቄዎች (2 ሰው)", en: "Deletion requests (two-person rule)" },
  error: { so: "Khalad ayaa dhacay", am: "ስህተት ተፈጥሯል", en: "Something went wrong" },
  server_unreachable: { so: "Server-ka nidaamka lama heli karo hadda. Fadlan isku day mar kale goor dambe ama la xiriir Maamulaha Nidaamka.", am: "የስርዓቱ ሰርቨር አሁን አይገኝም። እባክዎ ቆይተው እንደገና ይሞክሩ ወይም የስርዓት አስተዳዳሪውን ያነጋግሩ።", en: "The system server cannot be reached right now. Please try again later or contact the System Administrator." },
  loading: { so: "Waa la soo rarayaa…", am: "በመጫን ላይ…", en: "Loading…" },
  none: { so: "Ma jiro", am: "የለም", en: "None" },
  forbidden: { so: "Oggolaansho uma lihid bogan.", am: "ይህን ገጽ ለማየት ፈቃድ የለዎትም።", en: "You do not have access to this page." },
  // account management (admin, mayor, deputy mayor)
  nav_accounts: { so: "Akoonnada", am: "መለያዎች", en: "Accounts" },
  acc_intro: { so: "Halkan ka maamul akoonnada: password cusub, QR cusub, xir ama fur akoonka, beddel magaca ama degmada.", am: "መለያዎችን እዚህ ያስተዳድሩ፡ አዲስ የይለፍ ቃል፣ አዲስ QR፣ መዝጋት ወይም መክፈት፣ ስም ወይም ወረዳ መቀየር።", en: "Manage accounts here: new password, new QR, close or open an account, change the name or district." },
  acc_new: { so: "Akoon cusub", am: "አዲስ መለያ", en: "New account" },
  acc_create: { so: "Samee akoonka", am: "መለያ ፍጠር", en: "Create account" },
  acc_role: { so: "Doorka", am: "ሚና", en: "Role" },
  role_officer: { so: "Sarkaalka degmada", am: "የወረዳ መረጃ ኦፊሰር", en: "District officer" },
  role_mayor: { so: "Maayarka", am: "ከንቲባ", en: "Mayor" },
  role_deputy_mayor: { so: "Ku-xigeenka Maayarka", am: "ምክትል ከንቲባ", en: "Deputy Mayor" },
  role_admin: { so: "Maamulaha nidaamka", am: "የሥርዓት አስተዳዳሪ", en: "System administrator" },
  acc_first_name: { so: "Magaca hore", am: "ስም", en: "First name" },
  acc_last_name: { so: "Magaca aabbe", am: "የአባት ስም", en: "Last name" },
  acc_state: { so: "Xaaladda", am: "ሁኔታ", en: "Status" },
  acc_active: { so: "Furan", am: "ንቁ", en: "Active" },
  acc_inactive: { so: "Xiran (ma geli karo)", am: "ተዘግቷል", en: "Closed (cannot sign in)" },
  acc_locked: { so: "Qufulan (isku day badan)", am: "ተቆልፏል", en: "Locked (too many attempts)" },
  acc_qr: { so: "Authenticator", am: "አረጋጋጭ", en: "Authenticator" },
  acc_qr_yes: { so: "Waa la sawiray", am: "ተመዝግቧል", en: "Set up" },
  acc_qr_no: { so: "Sugaya QR (login-ka xiga)", am: "በሚቀጥለው መግቢያ", en: "Waiting (next sign-in)" },
  acc_last_login: { so: "Gelitaankii u dambeeyay", am: "የመጨረሻ መግቢያ", en: "Last sign-in" },
  acc_actions: { so: "Tallaabooyin", am: "እርምጃዎች", en: "Actions" },
  acc_reset_qr: { so: "QR cusub", am: "አዲስ QR", en: "New QR" },
  acc_new_password: { so: "Password cusub", am: "አዲስ የይለፍ ቃል", en: "New password" },
  acc_edit: { so: "Wax ka beddel", am: "አርትዕ", en: "Edit" },
  acc_close: { so: "Xir akoonka", am: "መለያ ዝጋ", en: "Close account" },
  acc_open: { so: "Fur akoonka", am: "መለያ ክፈት", en: "Open account" },
  acc_unlock: { so: "Fur qufulka", am: "ቁልፍ ፍታ", en: "Unlock" },
  acc_save: { so: "Kaydi", am: "አስቀምጥ", en: "Save" },
  acc_confirm_qr: { so: "QR-kii hore waa la tirtirayaa. Qofku marka uu galo wuxuu sawirayaa QR cusub. Ma hubtaa?", am: "የቀድሞው QR ይሰረዛል። ተጠቃሚው በሚቀጥለው መግቢያ አዲስ QR ይቃኛል። እርግጠኛ ነዎት?", en: "The old QR is removed. The person scans a new QR at the next sign-in. Continue?" },
  acc_confirm_close: { so: "Akoonkan waa la xirayaa: qofku ma geli karo. Xogtiisii hore way badbaadaysaa. Ma hubtaa?", am: "መለያው ይዘጋል፤ ተጠቃሚው መግባት አይችልም። የቀድሞ መረጃ ይቀመጣል። እርግጠኛ ነዎት?", en: "This account will be closed: the person cannot sign in. Their past data is kept. Continue?" },
  acc_pw_help: { so: "Ugu yaraan 12 xaraf: xarfo + nambaro + calaamad. Ha u ekaan magaca isticmaalaha. Qofka gacanta ugu dhiib.", am: "ቢያንስ 12 ቁምፊዎች፤ ፊደላት፣ ቁጥሮች እና ምልክት። ከተጠቃሚ ስሙ ጋር አይመሳሰል።", en: "At least 12 characters: letters, digits and a symbol. Not similar to the username. Hand it over in person." },
  acc_done_qr: { so: "QR-kii hore waa la tirtiray. Qofku ha galo oo ha sawiro QR-ka cusub.", am: "የቀድሞው QR ተሰርዟል። ተጠቃሚው ገብቶ አዲሱን QR ይቃኝ።", en: "Old QR removed. The person signs in and scans the new QR." },
  acc_done: { so: "Waa la kaydiyay.", am: "ተቀምጧል።", en: "Saved." },
  acc_never: { so: "Weli ma galin", am: "ገና አልገባም", en: "Never" },
  acc_mismatch: { so: "Labada password isku mid ma aha.", am: "ሁለቱ የይለፍ ቃላት አይመሳሰሉም።", en: "The two passwords do not match." },
  acc_show_closed: { so: "Tus akoonnada xiran", am: "የተዘጉትን አሳይ", en: "Show closed accounts" },
  // dashboard
  dash_reported: { so: "Xogta la soo gudbiyay", am: "የቀረበ መረጃ", en: "Reported figures" },
  dash_reported_sub: { so: "Wadarta magaalada iyo qaybta degmo kasta, muddada la doortay", am: "የከተማው ድምርና የእያንዳንዱ ወረዳ ድርሻ በተመረጠው ወቅት", en: "City total and each district's share for the selected period" },
  dash_reports: { so: "Warbixinnada muddadan", am: "በዚህ ወቅት የቀረቡ ሪፖርቶች", en: "Reports this period" },
  dash_updated: { so: "La cusboonaysiiyay", am: "የታደሰው", en: "Updated" },
  dash_best: { so: "Degmada ugu sarreysa", am: "ቀዳሚ ወረዳ", en: "Top district" },
  dash_districts: { so: "Degmooyinka", am: "ወረዳዎች", en: "Districts" },
  dash_no_data: { so: "Weli xog lama soo gudbin muddadan.", am: "በዚህ ወቅት እስካሁን መረጃ አልቀረበም።", en: "No data reported for this period yet." },
  dash_click: { so: "Riix degmo si aad u aragto faahfaahinteeda", am: "ዝርዝሩን ለማየት ወረዳ ይጫኑ", en: "Click a district for details" },
  dash_avg: { so: "celcelis", am: "አማካይ", en: "average" },
} as const;

export const BANDS: Record<string, Record<Lang, string>> = {
  EXCELLENT: { so: "Aad u wanaagsan", am: "እጅግ በጣም ጥሩ", en: "Excellent" },
  GOOD: { so: "Wanaagsan", am: "ጥሩ", en: "Good" },
  SATISFACTORY: { so: "Dhexdhexaad", am: "አጥጋቢ", en: "Satisfactory" },
  LOW: { so: "Hooseeya", am: "ዝቅተኛ", en: "Low" },
  VERY_LOW: { so: "Aad u hooseeya", am: "በጣም ዝቅተኛ", en: "Very low" },
};

export type Key = keyof typeof D;

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: (k: Key) => string }>({
  lang: "so", setLang: () => {}, t: (k) => D[k].so,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("so");
  useEffect(() => {
    const saved = localStorage.getItem("jca.lang") as Lang | null;
    if (saved && ["so", "am", "en"].includes(saved)) setLangState(saved);
  }, []);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const setLang = useCallback((l: Lang) => { localStorage.setItem("jca.lang", l); setLangState(l); }, []);
  const t = useCallback((k: Key) => D[k][lang] ?? D[k].so, [lang]);
  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>;
}

export const useI18n = () => useContext(Ctx);

/** Pick the right language from a {so, am, en} object returned by the API. */
export function pick(names: Partial<Record<Lang, string>> | undefined, lang: Lang, fallback = ""): string {
  if (!names) return fallback;
  return names[lang] || names.so || names.en || fallback;
}
