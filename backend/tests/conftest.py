import pytest

from accounts.models import User
from organizations.models import Membership, Organization, Role

PASSWORD = "Str0ng-test-passphrase"


@pytest.fixture
def make_member(db):
    def make(email, slug="kestrel", role=Role.ADMIN):
        org, _ = Organization.objects.get_or_create(slug=slug, defaults={"name": slug})
        user = User.objects.create_user(email, PASSWORD)
        return Membership.objects.create(organization=org, user=user, role=role)

    return make
