from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from organizations.models import Membership, Organization, Role


class Command(BaseCommand):
    help = "Create an organization and its first Admin."

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("slug")
        parser.add_argument("admin_email")

    @transaction.atomic
    def handle(self, *args, name, slug, admin_email, **options):
        password = getpass("Admin password: ")
        user = User(email=admin_email.strip().lower())
        org = Organization(name=name, slug=slug)
        try:
            validate_password(password, user)
            user.set_password(password)
            user.full_clean()
            org.full_clean()
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from error
        user.save()
        org.save()
        Membership.objects.create(organization=org, user=user, role=Role.ADMIN)
        self.stdout.write(f"Created {org} with admin {user.email}")
