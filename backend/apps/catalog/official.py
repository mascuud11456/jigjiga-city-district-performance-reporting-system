"""
Official daily report of Jigjiga City Administration ("Daily Municipal Performance Report").

  1. Warbixinta Dakhliga        revenue per source: daily target, actual, variance, achievement %
  2. Warbixinta Nabadgelyada    security indicators: daily target, actual, remarks
  3. Xaaladaha Degdegga ah      emergency case types x reported / responded / resolved (pending = reported - resolved)
  4. Diiwaanka dhacdooyinka     incident register rows        -> Submission.details["incidents"]
  5. Warbixinta guud            computed from 1-3 + critical issues (Submission.challenges)
  6. Ansixinta                  prepared by                   -> Submission.details["prepared_by"]

Load with `python manage.py load_catalog`. Codes are stable: renaming text here and
re-loading keeps all submitted history.
"""

SECTORS = [
    # code, order, layout, so, am, en
    ("REV", 1, "TARGET_TOTAL", "Warbixinta Dakhliga", "የገቢ ሪፖርት", "Revenue Collection"),
    ("SEC", 2, "TARGET_REMARKS", "Warbixinta Nabadgelyada", "የሰላምና ፀጥታ ሪፖርት", "Security Report"),
    ("EMG", 3, "MATRIX", "Xaaladaha Degdegga ah", "የድንገተኛ ሁኔታዎች ሪፖርት", "Emergency Cases"),
]

# code, so, am, en, direction
REVENUE = [
    ("REV-BUS", "Canshuurta ganacsiga", "የንግድ ግብር", "Business Tax", "HIGHER"),
    ("REV-PROP", "Canshuurta guryaha / hantida", "የቤትና ንብረት ግብር", "Property / House Tax", "HIGHER"),
    ("REV-MKT", "Dakhliga suuqa", "የገበያ ገቢ", "Market Revenue", "HIGHER"),
    ("REV-LAND", "Khidmadda dhulka iyo dhismaha", "የመሬትና ግንባታ ክፍያዎች", "Land & Construction Fees", "HIGHER"),
    ("REV-SVC", "Khidmadda adeegyada", "የአገልግሎት ክፍያዎች", "Service Charges", "HIGHER"),
    ("REV-ADV", "Khidmadda xayeysiinta", "የማስታወቂያ ክፍያዎች", "Advertisement Fees", "HIGHER"),
    ("REV-OTH", "Dakhli kale", "ሌሎች ገቢዎች", "Other Revenue", "HIGHER"),
]

SECURITY = [
    ("SEC-PATROL", "Roondooyinka amniga ee la sameeyay", "የተካሄዱ የፀጥታ ቅኝቶች", "Security patrols conducted",
     "HIGHER"),
    ("SEC-INC-REP", "Dhacdooyinka amniga ee la soo sheegay", "ሪፖርት የተደረጉ የፀጥታ ችግሮች",
     "Security incidents reported", "LOWER"),
    ("SEC-INC-RES", "Dhacdooyinka amniga ee la xalliyay", "የተፈቱ የፀጥታ ችግሮች", "Security incidents resolved",
     "HIGHER"),
    ("SEC-CRIME", "Falalka dambiyeed ee la ogaaday", "የተለዩ የወንጀል ድርጊቶች", "Criminal activities identified",
     "HIGHER"),
    ("SEC-INSPECT", "Kormeerada badbaadada dadweynaha", "የሕዝብ ደህንነት ፍተሻዎች", "Public safety inspections",
     "HIGHER"),
    ("SEC-MEET", "Kulamada amniga bulshada", "የማኅበረሰብ የፀጥታ ስብሰባዎች", "Community security meetings", "HIGHER"),
    ("SEC-PREVENT", "Falalka sharci-darrada ah ee laga hortagay", "የተከላከሉ ሕገ-ወጥ ድርጊቶች",
     "Illegal activities prevented", "HIGHER"),
    ("SEC-COORD", "Hawlaha isku-duwidda amniga", "የፀጥታ ቅንጅት ሥራዎች", "Security coordination activities",
     "HIGHER"),
    ("SEC-CMP-REC", "Cabashooyinka dadweynaha ee la helay", "የተቀበሉ የሕዝብ ቅሬታዎች", "Public complaints received",
     "LOWER"),
    ("SEC-CMP-RES", "Cabashooyinka dadweynaha ee la xalliyay", "የተፈቱ የሕዝብ ቅሬታዎች", "Public complaints resolved",
     "HIGHER"),
]

EMERGENCY_ROWS = [
    ("FIRE", "Dab qabad", "የእሳት አደጋዎች", "Fire Incidents"),
    ("TRAFFIC", "Shilalka gaadiidka", "የትራፊክ አደጋዎች", "Traffic Accidents"),
    ("BUILDING", "Burburka dhismayaasha", "የሕንፃ መደርመስ", "Building Collapse"),
    ("FLOOD", "Daad / roob culus", "ጎርፍ / ከባድ ዝናብ", "Flooding / Heavy Rain"),
    ("MEDICAL", "Xaaladaha caafimaad ee degdegga ah", "የሕክምና ድንገተኛ ሁኔታዎች", "Medical Emergencies"),
    ("SECURITY", "Xaaladaha amni ee degdegga ah", "የፀጥታ ድንገተኛ ሁኔታዎች", "Security Emergencies"),
    ("INFRA", "Xaaladaha kaabayaasha", "የመሠረተ ልማት ድንገተኛ ሁኔታዎች", "Infrastructure Emergencies"),
    ("OTHER", "Xaalado kale oo degdeg ah", "ሌሎች ድንገተኛ ሁኔታዎች", "Other Emergency Cases"),
]

EMERGENCY_COLUMNS = [
    ("REP", "Kiisaska la soo sheegay", "ሪፖርት የተደረጉ", "Cases Reported"),
    ("RSP", "Kiisaska wax laga qabtay", "ምላሽ የተሰጣቸው", "Cases Responded"),
    ("RES", "Kiisaska la xalliyay", "የተፈቱ", "Cases Resolved"),
]


def indicator_rows():
    """Every indicator as a dict of model fields (code is the key)."""
    rows = []
    for n, (code, so, am, en, direction) in enumerate(REVENUE):
        rows.append({"code": code, "sector": "REV", "order": n, "name_so": so, "name_am": am, "name_en": en,
                     "unit": "ETB", "direction": direction, "required": True, "max_value": 10_000_000_000,
                     "layout_row": "", "layout_col": ""})
    for n, (code, so, am, en, direction) in enumerate(SECURITY):
        rows.append({"code": code, "sector": "SEC", "order": n, "name_so": so, "name_am": am, "name_en": en,
                     "unit": "count", "direction": direction, "required": True, "max_value": 100_000,
                     "layout_row": "", "layout_col": ""})
    n = 0
    for row, rso, ram, ren in EMERGENCY_ROWS:
        for col, cso, cam, cen in EMERGENCY_COLUMNS:
            rows.append({"code": f"EMG-{row}-{col}", "sector": "EMG", "order": n, "name_so": f"{rso} – {cso}",
                         "name_am": f"{ram} – {cam}", "name_en": f"{ren} – {cen}", "unit": "count",
                         "direction": "LOWER" if col == "REP" else "HIGHER", "required": False,
                         "max_value": 100_000, "layout_row": row, "layout_col": col})
            n += 1
    return rows


def matrix_meta():
    return {"rows": [{"code": c, "so": so, "am": am, "en": en} for c, so, am, en in EMERGENCY_ROWS],
            "columns": [{"code": c, "so": so, "am": am, "en": en} for c, so, am, en in EMERGENCY_COLUMNS]}
