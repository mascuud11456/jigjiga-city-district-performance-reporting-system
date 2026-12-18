from io import StringIO
from django.core.management import call_command
from django.test import TestCase
from apps.catalog.models import District
from apps.common.dbctx import system_context

class SeedDistricts(TestCase):
    def test_official_names(self):
        call_command("seed", stdout=StringIO())
        call_command("seed", districts="Laaca,Qoordheere,Karamardha,Garabcase,Dudahida", stdout=StringIO())
        with system_context():
            active = list(District.objects.filter(is_active=True).values_list("number", "name_so"))
            self.assertEqual(active, [(1, "Laaca"), (2, "Qoordheere"), (3, "Karamardha"), (4, "Garabcase"), (5, "Dudahida")])
            self.assertFalse(District.objects.get(number=6).is_active)
