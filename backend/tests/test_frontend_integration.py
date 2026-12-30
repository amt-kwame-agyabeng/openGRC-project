import pytest
from django.urls import reverse

from organizations.models import Role
from projects.models import Objective, Project, ProjectType


def make_project(organization, name, custom_fields=None, custom_values=None):
    project_type = ProjectType.objects.create(
        organization=organization,
        name=f"Type-{name}",
        custom_fields=custom_fields or [],
    )
    return Project.objects.create(
        organization=organization,
        project_type=project_type,
        name=name,
        custom_values=custom_values or {},
    )


def test_login_page_returns_200_with_email_field(client):
    response = client.get(reverse("login"))
    body = response.content.decode()

    assert response.status_code == 200
    assert 'type="email"' in body
    assert 'name="username"' in body
    assert "Email" in body


def test_unauthenticated_home_redirects_to_login(client):
    response = client.get(reverse("home"))

    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


@pytest.mark.parametrize(
    "role",
    [Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER],
)
def test_project_list_allows_permitted_roles(client, make_member, role):
    member = make_member(f"{role}@example.com", role=role)
    make_project(member.organization, "Q4 Payroll Audit")
    client.force_login(member.user)

    response = client.get(reverse("project-list"))

    assert response.status_code == 200
    assert "Q4 Payroll Audit" in response.content.decode()


def test_project_list_denies_business_user_with_403_template(client, make_member):
    member = make_member("biz@example.com", role=Role.BUSINESS_USER)
    client.force_login(member.user)

    response = client.get(reverse("project-list"))

    assert response.status_code == 403
    assert "403.html" in [t.name for t in response.templates]
    assert "No access" in response.content.decode()


def test_other_organization_project_detail_returns_404(client, make_member):
    mine = make_member("a@example.com", slug="a")
    theirs = make_member("b@example.com", slug="b")
    foreign_project = make_project(theirs.organization, "Foreign Audit")
    client.force_login(mine.user)

    response = client.get(reverse("project-detail", args=[foreign_project.pk]))

    assert response.status_code == 404


def test_project_detail_shows_objective_and_custom_field(client, make_member):
    member = make_member("auditor@example.com", role=Role.AUDITOR)
    project = make_project(
        member.organization,
        "AP Controls Review",
        custom_fields=[{"key": "region", "label": "Region", "required": True}],
        custom_values={"region": "North America"},
    )
    Objective.objects.create(
        organization=member.organization,
        project=project,
        title="Verify vendor approvals",
        description="Confirm dual sign-off on new vendors.",
    )
    client.force_login(member.user)

    response = client.get(reverse("project-detail", args=[project.pk]))
    body = response.content.decode()

    assert response.status_code == 200
    assert "Verify vendor approvals" in body
    assert "Region" in body
    assert "North America" in body


def test_sidebar_shows_projects_for_admin_not_business_user(client, make_member):
    admin = make_member("admin@example.com", role=Role.ADMIN)
    biz = make_member("biz@example.com", role=Role.BUSINESS_USER)

    client.force_login(admin.user)
    admin_body = client.get(reverse("home")).content.decode()
    assert f'href="{reverse("project-list")}"' in admin_body
    assert ">Projects<" in admin_body

    client.force_login(biz.user)
    biz_body = client.get(reverse("home")).content.decode()
    assert f'href="{reverse("project-list")}"' not in biz_body


def test_member_list_allows_admin_and_denies_auditor(client, make_member):
    admin = make_member("admin@example.com", role=Role.ADMIN)
    auditor = make_member("auditor@example.com", role=Role.AUDITOR)

    client.force_login(admin.user)
    admin_response = client.get(reverse("organizations:members"))
    assert admin_response.status_code == 200
    assert "organizations/membership_list.html" in [t.name for t in admin_response.templates]
    assert "admin@example.com" in admin_response.content.decode()

    client.force_login(auditor.user)
    auditor_response = client.get(reverse("organizations:members"))
    assert auditor_response.status_code == 403
    assert "403.html" in [t.name for t in auditor_response.templates]
