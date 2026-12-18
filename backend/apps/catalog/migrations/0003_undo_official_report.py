"""
Undo the official daily report experiment (catalog 0002): the City Administration chose to keep
the original report form. Removes the layout/per-day columns and, if `load_catalog` was run,
puts the original indicators back as they were. Nothing submitted is deleted.
"""
from django.db import migrations

ORIGINAL_SECTORS = {"REV": "Dakhliga", "HLT": "Caafimaadka", "EDU": "Waxbarashada", "SAN": "Nadaafadda",
                    "SEC": "Nabadgelyada", "SVC": "Adeegga Bulshada"}
OFFICIAL_PREFIXES = ("REV-BUS", "REV-PROP", "REV-MKT", "REV-LAND", "REV-SVC", "REV-ADV", "REV-OTH", "SEC-PATROL",
                     "SEC-INC-", "SEC-CRIME", "SEC-INSPECT", "SEC-MEET", "SEC-PREVENT", "SEC-COORD", "SEC-CMP-",
                     "EMG-")


def restore(apps, schema_editor):
    Sector = apps.get_model("catalog", "Sector")
    Indicator = apps.get_model("catalog", "Indicator")
    Target = apps.get_model("catalog", "Target")
    if not Sector.objects.filter(code="EMG").exists():
        return  # load_catalog was never run: nothing to undo
    official = [i.pk for i in Indicator.objects.all() if i.code.startswith(OFFICIAL_PREFIXES)]
    Target.objects.filter(indicator_id__in=official).delete()  # daily figures would read as yearly ones
    Indicator.objects.filter(pk__in=official).update(is_active=False)
    Sector.objects.filter(code="EMG").update(is_active=False)
    for code, name in ORIGINAL_SECTORS.items():
        Sector.objects.filter(code=code).update(is_active=True, name_so=name)
    Indicator.objects.exclude(pk__in=official).update(is_active=True)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_indicator_layout_col_indicator_layout_row_and_more")]

    operations = [
        migrations.RunPython(restore, migrations.RunPython.noop),
        migrations.RemoveField(model_name="indicator", name="layout_row"),
        migrations.RemoveField(model_name="indicator", name="layout_col"),
        migrations.RemoveField(model_name="sector", name="layout"),
        migrations.RemoveField(model_name="sector", name="layout_meta"),
        migrations.RemoveField(model_name="target", name="per_day"),
    ]
