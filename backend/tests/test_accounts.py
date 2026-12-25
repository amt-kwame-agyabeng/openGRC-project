import pytest
from django.db import IntegrityError

from accounts.models import User

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


def test_email_is_normalized_and_login_ignores_case(client):
    user = User.objects.create_user(" Person@Example.TEST ", PASSWORD)
    assert user.email == "person@example.test"
    assert client.login(email="PERSON@example.test", password=PASSWORD)


def test_email_required():
    with pytest.raises(ValueError):
        User.objects.create_user("", PASSWORD)


def test_duplicate_email_rejected_by_database():
    User.objects.create_user("a@example.test", PASSWORD)
    with pytest.raises(IntegrityError):
        User.objects.bulk_create([User(email="A@example.test")])


def test_superuser_flags():
    user = User.objects.create_superuser("root@example.test", PASSWORD)
    assert user.is_staff and user.is_superuser
