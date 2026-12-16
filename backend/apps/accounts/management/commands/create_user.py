"""Create a JCA-DPRS account from the command line (used to bootstrap the first System Administrator).

    python manage.py create_user --username admin1 --role admin --email it@jigjiga.gov.et
    python manage.py create_user --username officer_d3 --role officer --district 3

The password is read interactively (never from the command line) and checked against the
password policy (Argon2id, at least 12 characters). The user enrols TOTP at first login.
"""
import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User
from apps.audit.service import log_event
from apps.catalog.models import District
from apps.common.dbctx import system_context


class Command(BaseCommand):
    help = "Create a user account (password is prompted, never passed as an argument)."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--role", required=True, choices=[r.value for r in Role])
        parser.add_argument("--district", type=int, help="District number (required for officers)")
        parser.add_argument("--email", default="")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--phone", default="")

    def handle(self, *args, **o):
        with system_context():
            if User.objects.filter(username=o["username"]).exists():
                raise CommandError("Username already exists")
            district = None
            if o["role"] == Role.OFFICER:
                if not o["district"]:
                    raise CommandError("--district is required for officers")
                district = District.objects.filter(number=o["district"]).first()
                if not district:
                    raise CommandError(f"District {o['district']} not found")
            user = User(username=o["username"], role=o["role"], district=district, email=o["email"],
                        first_name=o["first_name"], last_name=o["last_name"], phone=o["phone"],
                        is_staff=o["role"] == Role.ADMIN)
            for _ in range(3):
                pw = getpass.getpass("Password: ")
                if pw != getpass.getpass("Password (again): "):
                    self.stderr.write("Passwords do not match.")
                    continue
                try:
                    validate_password(pw, user)
                except ValidationError as exc:
                    self.stderr.write(" ".join(exc.messages))
                    continue
                break
            else:
                raise CommandError("No valid password given")
            user.set_password(pw)
            user.save()
            log_event("USER_CREATED_CLI", obj=user, details={"role": user.role, "district": o["district"]})
        self.stdout.write(self.style.SUCCESS(f"Created {user.username} ({user.role}). TOTP enrolment at first login."))
