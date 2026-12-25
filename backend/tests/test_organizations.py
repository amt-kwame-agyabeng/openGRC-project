import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection
from django.urls import reverse

from accounts.models import User
from organizations.models import Membership, Role

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db
COMMAND = "organizations.management.commands.create_organization.getpass"


def test_anonymous_redirected(client):
    response = client.get(reverse("organizations:members"))
    assert response.status_code == 302
    assert response.url.startswith("/login/")


@pytest.mark.parametrize("role", Role.values)
def test_role_access(client, make_member, role):
    member = make_member("u@example.test", role=role)
    client.force_login(member.user)
    allowed = role in {Role.ADMIN, Role.PROJECT_MANAGER}
    for url in (
        reverse("organizations:members"),
        reverse("organizations:member", args=[member.pk]),
    ):
        assert client.get(url).status_code == (200 if allowed else 403)


def test_other_organization_is_not_found(client, make_member):
    mine = make_member("mine@example.test")
    theirs = make_member("theirs@example.test", slug="other")
    client.force_login(mine.user)
    detail = client.get(reverse("organizations:member", args=[theirs.pk]))
    assert detail.status_code == 404
    listing = client.get(reverse("organizations:members"))
    assert b"theirs@example.test" not in listing.content


def test_user_without_membership_gets_404(client):
    client.force_login(User.objects.create_user("x@example.test", PASSWORD))
    assert client.get(reverse("organizations:members")).status_code == 404


def test_invalid_role_rejected_by_database(make_member):
    member = make_member("u@example.test")
    with pytest.raises(IntegrityError):
        Membership.objects.filter(pk=member.pk).update(role="owner")


def test_create_organization(monkeypatch):
    monkeypatch.setattr(COMMAND, lambda _: PASSWORD)
    call_command("create_organization", "Kestrel", "kestrel", "boss@example.test")
    assert Membership.objects.get().role == Role.ADMIN


def test_create_organization_rejects_weak_password(monkeypatch):
    monkeypatch.setattr(COMMAND, lambda _: "123")
    with pytest.raises(CommandError):
        call_command("create_organization", "Kestrel", "kestrel", "boss@example.test")
    assert not User.objects.exists()


def test_pgvector_enabled():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        assert cursor.fetchone()
