"""
Seed development / pilot data.

  python manage.py seed                      # districts, sectors, indicators, targets, settings
  python manage.py seed --users              # + one account per role (passwords printed once)
  python manage.py seed --users --demo-days 60   # + 60 days of synthetic submissions
  python manage.py seed --districts "Laaca,Qoordheere,Karamardha,Garabcase,Dudahida"
                                             # official district names, numbered 1..N in this order;
                                             # any other district is set inactive

District names, sectors, indicators and targets here are PLACEHOLDERS.
Production data must be loaded only after the City Administration supplies
the official district names, logo, indicator list and targets.
"""
import random
import secrets
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.catalog.models import District, Indicator, Sector, SystemSettings, Target
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.schedule import EAT, is_working_day

DISTRICTS = [(n, f"D{n}", f"Degmada {n} (magac ku-meel-gaar ah)", f"ወረዳ {n}", f"District {n} (placeholder)")
             for n in range(1, 7)]

SECTORS = [
    ("REV", 1, "Dakhliga", "ገቢ", "Revenue"),
    ("HLT", 2, "Caafimaadka", "ጤና", "Health"),
    ("EDU", 3, "Waxbarashada", "ትምህርት", "Education"),
    ("SAN", 4, "Nadaafadda", "ጽዳትና ውበት", "Sanitation"),
    ("SEC", 5, "Nabadgelyada", "ሰላምና ፀጥታ", "Peace & Security"),
    ("SVC", 6, "Adeegga Bulshada", "የሕዝብ አገልግሎት", "Public Services"),
]

# code, sector, so, am, en, unit, direction, aggregation, weight, frequency, required, min, max, yearly target
INDICATORS = [
    ("REV-01", "REV", "Dakhliga canshuurta la ururiyay", "የተሰበሰበ የግብር ገቢ", "Tax revenue collected", "ETB",
     "HIGHER", "SUM", "3", "DAILY", True, 0, 50_000_000, 120_000_000),
    ("REV-02", "REV", "Ruqsadaha ganacsiga la cusbooneysiiyay", "የታደሱ የንግድ ፈቃዶች", "Business licences renewed",
     "count", "HIGHER", "SUM", "1", "DAILY", True, 0, 500, 4_000),
    ("HLT-01", "HLT", "Bukaannada la daaweeyay", "የታከሙ ታካሚዎች", "Patients treated", "count", "HIGHER", "SUM",
     "2", "DAILY", True, 0, 5_000, 90_000),
    ("HLT-02", "HLT", "Carruurta la tallaalay", "የተከተቡ ሕፃናት", "Children vaccinated", "count", "HIGHER", "SUM",
     "2", "DAILY", True, 0, 1_000, 12_000),
    ("HLT-03", "HLT", "Dhimashada hooyada", "የእናቶች ሞት", "Maternal deaths", "count", "LOWER", "SUM", "2",
     "MONTHLY", True, 0, 50, 2),
    ("EDU-01", "EDU", "Imaanshaha ardayda", "የተማሪዎች ክትትል", "Student attendance rate", "%", "HIGHER", "AVG",
     "2", "DAILY", True, 0, 100, 95),
    ("EDU-02", "EDU", "Macallimiinta maqan", "የቀሩ መምህራን", "Teachers absent", "count", "LOWER", "AVG", "1",
     "DAILY", False, 0, 500, 5),
    ("SAN-01", "SAN", "Qashinka la ururiyay", "የተሰበሰበ ደረቅ ቆሻሻ", "Solid waste collected", "ton", "HIGHER",
     "SUM", "2", "DAILY", True, 0, 500, 9_000),
    ("SAN-02", "SAN", "Cabashooyinka nadaafadda", "የጽዳት ቅሬታዎች", "Sanitation complaints", "count", "LOWER",
     "SUM", "1", "DAILY", False, 0, 500, 600),
    ("SEC-01", "SEC", "Dambiyada la diiwaangeliyay", "የተመዘገቡ ወንጀሎች", "Crimes reported", "count", "LOWER",
     "SUM", "2", "DAILY", True, 0, 300, 400),
    ("SEC-02", "SEC", "Kulamada nabadgelyada bulshada", "የማኅበረሰብ የፀጥታ ውይይቶች", "Community security meetings",
     "count", "HIGHER", "SUM", "1", "WEEKLY", True, 0, 50, 104),
    ("SVC-01", "SVC", "Codsiyada adeegga la dhammeeyay", "የተጠናቀቁ የአገልግሎት ጥያቄዎች",
     "Service requests completed", "count", "HIGHER", "SUM", "2", "DAILY", True, 0, 2_000, 30_000),
    ("SVC-02", "SVC", "Celceliska waqtiga sugitaanka", "አማካይ የመጠባበቂያ ጊዜ", "Average waiting time", "min",
     "LOWER", "AVG", "1", "DAILY", True, 0, 600, 30),
    ("SVC-03", "SVC", "Dhismayaasha la oggolaaday", "የተፈቀዱ ግንባታዎች", "Building permits issued", "count",
     "HIGHER", "SUM", "1", "WEEKLY", False, 0, 200, 600),
]


class Command(BaseCommand):
    help = "Seed placeholder districts, sectors, indicators, targets (and optionally users/demo data)."

    def add_arguments(self, parser):
        parser.add_argument("--users", action="store_true")
        parser.add_argument("--demo-days", type=int, default=0)
        parser.add_argument("--password", help="Use one known password for all seeded users (dev only)")
        parser.add_argument("--districts", help="Comma-separated official district names (numbered 1..N)")

    @transaction.atomic
    def handle(self, *args, **opts):
        with system_context():
            SystemSettings.load()
            rows = DISTRICTS
            if opts.get("districts"):
                names = [x.strip() for x in opts["districts"].split(",") if x.strip()]
                if not names:
                    raise CommandError("--districts needs at least one name")
                rows = [(n, f"D{n}", name, name, name) for n, name in enumerate(names, start=1)]
            districts = []
            for n, code, so, am, en in rows:
                d, _ = District.objects.update_or_create(number=n, defaults={"code": code, "name_so": so,
                                                                              "name_am": am, "name_en": en,
                                                                              "is_active": True})
                districts.append(d)
            District.objects.exclude(number__in=[d.number for d in districts]).update(is_active=False)
            if Sector.objects.filter(code="EMG").exists():  # official catalogue loaded: keep it as is
                self.stdout.write(self.style.SUCCESS(f"Seeded {len(districts)} districts (official catalogue kept)."))
                if opts["users"]:
                    self._users(districts, opts.get("password"))
                return
            sectors = {}
            for code, order, so, am, en in SECTORS:
                sectors[code], _ = Sector.objects.update_or_create(code=code, defaults={
                    "order": order, "name_so": so, "name_am": am, "name_en": en})
            inds = []
            for i, (code, sec, so, am, en, unit, direction, agg, w, freq, req, mn, mx, yearly) in \
                    enumerate(INDICATORS):
                ind, _ = Indicator.objects.update_or_create(code=code, defaults={
                    "sector": sectors[sec], "name_so": so, "name_am": am, "name_en": en, "unit": unit,
                    "direction": direction, "aggregation": agg, "weight": Decimal(w), "frequency": freq,
                    "required": req, "min_value": mn, "max_value": mx, "order": i})
                inds.append((ind, yearly))
            today = timezone.now().astimezone(EAT).date()
            for efy_date in (today - timedelta(days=365), today):
                efy = P.period_for(efy_date, P.YEAR, P.EC)
                gy = P.period_for(efy_date, P.YEAR, P.GC)
                for d in districts:
                    factor = Decimal("0.8") + Decimal(d.number) / Decimal(15)  # different district sizes
                    for ind, yearly in inds:
                        val = Decimal(yearly) * (factor if ind.aggregation == "SUM" else 1)
                        for p in (efy, gy):
                            Target.objects.update_or_create(indicator=ind, district=d, period_key=p.key,
                                                            defaults={"period_type": P.YEAR, "value": val})
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(districts)} districts, {len(sectors)} sectors, "
                                                 f"{len(inds)} indicators and yearly targets (EFY + GC)."))
            if opts["users"]:
                self._users(districts, opts.get("password"))
            if opts["demo_days"]:
                self._demo(districts, opts["demo_days"])

    def _users(self, districts, password):
        accounts = [("mayor", Role.MAYOR, None, "Duqa", "Magaalada"),
                    ("deputy", Role.DEPUTY_MAYOR, None, "Ku-xigeenka", "Duqa"),
                    ("sysadmin", Role.ADMIN, None, "Maamulaha", "Nidaamka")]
        accounts += [(f"officer{d.number}", Role.OFFICER, d, "Sarkaalka", f"Degmada {d.number}") for d in districts]
        self.stdout.write("\nSeeded accounts (each must enrol an authenticator app at first login):")
        for username, role, district, first, last in accounts:
            pw = password or secrets.token_urlsafe(12)
            u, created = User.objects.get_or_create(username=username, defaults={
                "role": role, "district": district, "first_name": first, "last_name": last,
                "email": f"{username}@example.invalid"})
            if created or password:
                u.set_password(pw)
                u.save()
                self.stdout.write(f"  {username:<10} {role:<13} {pw}")
            else:
                self.stdout.write(f"  {username:<10} {role:<13} (exists – password unchanged)")

    def _demo(self, districts, days):
        """Synthetic history so dashboards and reports have something to show. Never use in production."""
        from apps.analytics.aggregation import run_aggregation
        from apps.submissions.models import Submission, SubmissionValue
        from apps.submissions.schedule import slot_for
        from apps.submissions.service import content_hash

        rng = random.Random(42)
        cfg = SystemSettings.load()
        today = timezone.now().astimezone(EAT).date()
        start = today - timedelta(days=days)
        indicators = list(Indicator.objects.filter(is_active=True))
        targets = {(t.indicator_id, t.district_id): t.value for t in
                   Target.objects.filter(period_key=P.period_for(today, P.YEAR, P.EC).key)}
        created = 0
        for d in districts:
            officer = User.objects.filter(role=Role.OFFICER, district=d).first()
            if not officer:
                continue
            skill = 0.55 + d.number * 0.08  # districts perform differently
            for day in P.iter_days(start, today - timedelta(days=1)):
                for ft in ("DAILY", "WEEKLY", "MONTHLY"):
                    slot = slot_for(ft, day, cfg)
                    if ft == "DAILY" and not is_working_day(day, cfg):
                        continue
                    if ft != "DAILY" and day != slot.due_date:
                        continue
                    if rng.random() > 0.80 + d.number * 0.03:  # some missing days
                        continue
                    if Submission.objects.filter(district=d, form_type=ft, slot_key=slot.key).exists():
                        continue
                    late = rng.random() > 0.70 + d.number * 0.04
                    at = datetime.combine(day, cfg.daily_deadline, tzinfo=EAT) + timedelta(
                        minutes=rng.randint(10, 300) if late else -rng.randint(10, 400))
                    values = {}
                    for ind in [i for i in indicators if i.frequency == ft]:
                        if not ind.required and rng.random() < 0.3:
                            values[ind.id] = None
                            continue
                        yearly = targets.get((ind.id, d.id), Decimal(1))
                        if ind.aggregation == "SUM":
                            per = yearly / {"DAILY": 250, "WEEKLY": 52, "MONTHLY": 12}[ft]
                        else:
                            per = yearly
                        mult = skill if ind.direction == "HIGHER" else (2 - skill)
                        v = max(Decimal(0), per * Decimal(str(mult * rng.uniform(0.75, 1.2))))
                        values[ind.id] = v.quantize(Decimal("1" if ind.unit != "%" else "0.1"))
                    seq = Submission.objects.filter(receipt_no__startswith=f"JJG-D{d.number}-{day:%Y%m%d}-").count()
                    receipt = f"JJG-D{d.number}-{day:%Y%m%d}-{seq + 1:03d}"
                    req = [i for i in indicators if i.frequency == ft and i.required]
                    sub = Submission.objects.create(
                        district=d, form_type=ft, report_date=day, slot_key=slot.key, submitted_by=officer,
                        submitted_at=at, deadline_at=slot.deadline, is_late=at > slot.deadline, receipt_no=receipt,
                        content_hash=content_hash({"demo": receipt, "values": {str(k): str(v) for k, v in
                                                                               values.items()}}),
                        comments="", challenges=rng.choice(["", "", "", "Koronto la'aan", "Gaadiid yari",
                                                            "Shaqaale yari"]),
                        required_expected=len(req), required_filled=sum(1 for i in req if values.get(i.id)))
                    SubmissionValue.objects.bulk_create([SubmissionValue(
                        submission=sub, indicator_id=k, district=d, report_date=day, value=v)
                        for k, v in values.items()])
                    created += 1
        run_aggregation(start, today)
        self.stdout.write(self.style.SUCCESS(f"Created {created} demo submissions and aggregates."))
