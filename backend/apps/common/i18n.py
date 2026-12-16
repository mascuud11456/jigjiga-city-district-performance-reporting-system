"""
Label catalogue for API messages and generated reports: Somali (default),
Amharic, English. Translations should be reviewed by native speakers in the
City Administration before go-live; edit here (or override per language in
the admin's Report Template) without touching any other code.
"""

DEFAULT_LANG = "so"
LANGS = ("so", "am", "en")

LABELS = {
    # Performance bands
    "band.EXCELLENT": {"so": "Aad u wanaagsan", "am": "እጅግ በጣም ጥሩ", "en": "Excellent"},
    "band.GOOD": {"so": "Wanaagsan", "am": "ጥሩ", "en": "Good"},
    "band.SATISFACTORY": {"so": "Dhexdhexaad", "am": "አጥጋቢ", "en": "Satisfactory"},
    "band.LOW": {"so": "Hooseeya", "am": "ዝቅተኛ", "en": "Low"},
    "band.VERY_LOW": {"so": "Aad u hooseeya", "am": "በጣም ዝቅተኛ", "en": "Very low"},
    # Submission status
    "status.submitted": {"so": "La gudbiyay", "am": "ገብቷል", "en": "Submitted"},
    "status.late": {"so": "Daahay", "am": "ዘግይቷል", "en": "Late"},
    "status.missing": {"so": "Maqan", "am": "አልገባም", "en": "Missing"},
    # Report kinds
    "kind.DAILY": {"so": "Warbixinta Maalinlaha", "am": "የዕለት ሪፖርት", "en": "Daily Report"},
    "kind.WEEKLY": {"so": "Warbixinta Toddobaadlaha", "am": "ሳምንታዊ ሪፖርት", "en": "Weekly Report"},
    "kind.MONTHLY": {"so": "Warbixinta Bishii", "am": "ወርሃዊ ሪፖርት", "en": "Monthly Report"},
    "kind.QUARTERLY": {"so": "Warbixinta Rubuc-sanadeedka", "am": "የሩብ ዓመት ሪፖርት", "en": "Quarterly Report"},
    "kind.YEARLY": {"so": "Warbixinta Sanadlaha", "am": "ዓመታዊ ሪፖርት", "en": "Annual Report"},
    "kind.DISTRICT": {"so": "Warbixinta Degmada", "am": "የወረዳ ሪፖርት", "en": "District Report"},
    "kind.COMPARISON": {"so": "Isbarbardhigga Degmooyinka", "am": "የወረዳዎች ንጽጽር", "en": "District Comparison"},
    "report.title_suffix": {"so": "Waxqabadka Degmooyinka", "am": "የወረዳዎች አፈጻጸም", "en": "District Performance"},
    # Report sections
    "sec.toc": {"so": "Tusmada", "am": "ማውጫ", "en": "Table of Contents"},
    "sec.summary": {"so": "Soo koobid Fulineed", "am": "የሥራ አስፈጻሚ ማጠቃለያ", "en": "Executive Summary"},
    "sec.ranking": {"so": "Kala horreynta Degmooyinka", "am": "የወረዳዎች ደረጃ", "en": "District Ranking"},
    "sec.districts": {"so": "Faahfaahinta Degmooyinka", "am": "የወረዳዎች ዝርዝር", "en": "District Details"},
    "sec.charts": {"so": "Jaantusyada", "am": "ሠንጠረዦች", "en": "Charts"},
    "sec.challenges": {"so": "Caqabadaha Degmooyinka", "am": "የወረዳዎች ተግዳሮቶች", "en": "District Challenges"},
    "sec.recommendations": {"so": "Talooyin", "am": "የውሳኔ ሃሳቦች", "en": "Recommendations"},
    "sec.signatures": {"so": "Saxiixyada", "am": "ፊርማዎች", "en": "Signatures"},
    "sec.kpis": {"so": "Tilmaamayaasha Muhiimka ah", "am": "ቁልፍ አመልካቾች", "en": "Key Indicators"},
    "sec.trends": {"so": "Isbeddelka Waqtiga", "am": "አዝማሚያ", "en": "Trends"},
    # Columns / fields
    "col.rank": {"so": "Kaalinta", "am": "ደረጃ", "en": "Rank"},
    "col.district": {"so": "Degmada", "am": "ወረዳ", "en": "District"},
    "col.performance": {"so": "Waxqabad", "am": "አፈጻጸም", "en": "Performance"},
    "col.timeliness": {"so": "Waqtiga", "am": "ወቅታዊነት", "en": "Timeliness"},
    "col.completeness": {"so": "Dhammaystirnaanta", "am": "ሙሉነት", "en": "Completeness"},
    "col.composite": {"so": "Dhibcaha Guud", "am": "ጥምር ውጤት", "en": "Composite"},
    "col.band": {"so": "Heerka", "am": "ደረጃ ምድብ", "en": "Band"},
    "col.change": {"so": "Isbeddel", "am": "ለውጥ", "en": "Change"},
    "col.sector": {"so": "Waaxda", "am": "ዘርፍ", "en": "Sector"},
    "col.indicator": {"so": "Tilmaame", "am": "አመልካች", "en": "Indicator"},
    "col.unit": {"so": "Cabbir", "am": "መለኪያ", "en": "Unit"},
    "col.target": {"so": "Hadaf", "am": "ዕቅድ", "en": "Target"},
    "col.actual": {"so": "Dhab ahaan", "am": "ክንውን", "en": "Actual"},
    "col.achievement": {"so": "Gaaritaan %", "am": "ክንውን %", "en": "Achievement %"},
    "field.ref": {"so": "Tixraac", "am": "ቁጥር", "en": "Ref. No."},
    "field.date": {"so": "Taariikh", "am": "ቀን", "en": "Date"},
    "field.period": {"so": "Muddada", "am": "ወቅት", "en": "Period"},
    "field.prepared_by": {"so": "Waxaa diyaariyay", "am": "ያዘጋጀው", "en": "Prepared by"},
    "field.checked_by": {"so": "Waxaa hubiyay", "am": "ያረጋገጠው", "en": "Checked by"},
    "field.approved_by": {"so": "Waxaa ansixiyay (Duqa Magaalada)", "am": "ያጸደቀው (ከንቲባ)", "en": "Approved by (Mayor)"},
    "field.name": {"so": "Magaca", "am": "ስም", "en": "Name"},
    "field.signature": {"so": "Saxiix", "am": "ፊርማ", "en": "Signature"},
    "field.page": {"so": "Bogga", "am": "ገጽ", "en": "Page"},
    "field.of": {"so": "ee", "am": "ከ", "en": "of"},
    "field.downloaded_by": {"so": "Waxaa soo dejiyay", "am": "ያወረደው", "en": "Downloaded by"},
    "field.verify": {"so": "Xaqiiji asalnimada", "am": "ትክክለኛነቱን ያረጋግጡ", "en": "Verify authenticity"},
    "field.no_challenges": {"so": "Caqabad lama soo sheegin.", "am": "ምንም ተግዳሮት አልተገለጸም።", "en": "No challenges reported."},
    "field.none": {"so": "Ma jiro", "am": "የለም", "en": "None"},
    # Auto-generated summary / recommendations
    "sum.intro": {
        "so": "Warbixintani waxay soo koobaysaa waxqabadka {n} degmo muddada {period}.",
        "am": "ይህ ሪፖርት የ{n} ወረዳዎችን አፈጻጸም ለ{period} ያጠቃልላል።",
        "en": "This report summarises the performance of {n} districts for {period}.",
    },
    "sum.average": {
        "so": "Celceliska dhibcaha guud waa {avg}% ({band}).",
        "am": "አማካይ ጥምር ውጤት {avg}% ({band}) ነው።",
        "en": "The average composite score is {avg}% ({band}).",
    },
    "sum.best": {
        "so": "Degmada ugu sarreysa waa {name} oo leh {score}%.",
        "am": "ከፍተኛ ውጤት ያስመዘገበው {name} ሲሆን {score}% ነው።",
        "en": "The best performing district is {name} with {score}%.",
    },
    "sum.worst": {
        "so": "Degmada ugu hooseysa waa {name} oo leh {score}%.",
        "am": "ዝቅተኛ ውጤት ያስመዘገበው {name} ሲሆን {score}% ነው።",
        "en": "The lowest performing district is {name} with {score}%.",
    },
    "sum.timeliness": {
        "so": "Celceliska gudbinta waqtigeeda ah waa {t}%; dhammaystirnaantu waa {c}%.",
        "am": "አማካይ ወቅታዊ ሪፖርት {t}%፣ ሙሉነት {c}% ነው።",
        "en": "Average timeliness is {t}% and completeness is {c}%.",
    },
    "sum.below": {
        "so": "{k} degmo ayaa ka hooseeya {th}%.",
        "am": "{k} ወረዳዎች ከ{th}% በታች ናቸው።",
        "en": "{k} district(s) scored below {th}%.",
    },
    "rec.district": {
        "so": "{name}: dhibcaha guud waa {score}%. Waa in la sameeyo qorshe hagaajin ah oo la socod toddobaadle ah.",
        "am": "{name}: ጥምር ውጤት {score}% ነው። የማሻሻያ ዕቅድ ተዘጋጅቶ ሳምንታዊ ክትትል ይደረግ።",
        "en": "{name}: composite score {score}%. Prepare an improvement plan with weekly follow-up.",
    },
    "rec.indicator": {
        "so": "{name} – {indicator}: gaaritaanka waa {ach}%. Dib u eeg kheyraadka iyo hirgelinta.",
        "am": "{name} – {indicator}: ክንውን {ach}% ነው። ሀብትና አፈጻጸም ይገምገም።",
        "en": "{name} – {indicator}: achievement {ach}%. Review resources and implementation.",
    },
    "rec.timeliness": {
        "so": "{name}: gudbinta waqtigeeda waa {t}%. Xusuusin iyo la socod sarkaalka xogta.",
        "am": "{name}: ወቅታዊነት {t}% ነው። የመረጃ ኦፊሰሩ ክትትል ይደረግለት።",
        "en": "{name}: timeliness {t}%. Follow up with the district data officer.",
    },
    "rec.none": {
        "so": "Dhammaan degmooyinka iyo tilmaamayaashu waxay ka sarreeyaan {th}%.",
        "am": "ሁሉም ወረዳዎችና አመልካቾች ከ{th}% በላይ ናቸው።",
        "en": "All districts and indicators are at or above {th}%.",
    },
    # API messages
    "err.forbidden": {"so": "Oggolaansho uma lihid.", "am": "ፈቃድ የለዎትም።", "en": "You do not have permission."},
    "err.locked": {
        "so": "Akoonkan waa la xiray 15 daqiiqo ka dib 5 isku day oo khaldan.",
        "am": "ከ5 የተሳሳቱ ሙከራዎች በኋላ መለያው ለ15 ደቂቃ ተቆልፏል።",
        "en": "Account locked for 15 minutes after 5 failed attempts.",
    },
    "err.credentials": {"so": "Magaca ama erayga sirta waa khalad.", "am": "የተሳሳተ ስም ወይም የይለፍ ቃል።",
                        "en": "Invalid username or password."},
    "err.otp": {"so": "Koodhka xaqiijinta waa khalad.", "am": "የማረጋገጫ ኮድ ትክክል አይደለም።", "en": "Invalid verification code."},
    "err.duplicate": {"so": "Muddadan horay ayaa loo gudbiyay.", "am": "ለዚህ ጊዜ አስቀድሞ ገብቷል።",
                      "en": "Already submitted for this period."},
    "err.required": {"so": "Waa qasab.", "am": "ግዴታ ነው።", "en": "This field is required."},
    "err.range": {"so": "Qiimuhu wuu ka baxsan yahay xadka.", "am": "እሴቱ ከተፈቀደው ክልል ውጭ ነው።",
                  "en": "Value is outside the allowed range."},
    "msg.outlier": {
        "so": "Digniin: qiimahan wuxuu ka badan yahay 3 jeer celceliska 3-dii bilood ee la soo dhaafay.",
        "am": "ማስጠንቀቂያ፦ ይህ እሴት ካለፉት 3 ወራት አማካይ ከ3 እጥፍ በላይ ነው።",
        "en": "Warning: value exceeds 3x the district's 3-month average.",
    },
}


def t(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    entry = LABELS.get(key)
    if not entry:
        return key
    text = entry.get(lang) or entry[DEFAULT_LANG]
    return text.format(**kwargs) if kwargs else text


def norm_lang(lang) -> str:
    lang = (lang or "").lower()[:2]
    return lang if lang in LANGS else DEFAULT_LANG
