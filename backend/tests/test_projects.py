import pytest
from django.core.exceptions import ValidationError

from organizations.models import Role
from projects.models import Project, ProjectType


def make_project(organization, name):
    project_type = ProjectType.objects.create(organization=organization, name="Internal")
    return Project.objects.create(organization=organization, project_type=project_type, name=name)


def test_other_organization_projects_are_hidden(client, make_member):
    mine = make_member("a@example.com", slug="a")
    theirs = make_member("b@example.com", slug="b")
    hidden = make_project(theirs.organization, "Secret audit")
    client.force_login(mine.user)

    assert "Secret audit" not in client.get("/projects/").content.decode()
    assert client.get(f"/projects/{hidden.pk}/").status_code == 404


def test_business_user_is_denied(client, make_member):
    member = make_member("c@example.com", role=Role.BUSINESS_USER)
    client.force_login(member.user)

    assert client.get("/projects/").status_code == 403


def test_project_type_from_another_organization_is_rejected(make_member):
    mine = make_member("a@example.com", slug="a")
    theirs = make_member("b@example.com", slug="b")
    foreign = ProjectType.objects.create(organization=theirs.organization, name="Internal")
    project = Project(organization=mine.organization, project_type=foreign, name="X")

    with pytest.raises(ValidationError):
        project.full_clean()
        
@pytest.mark.parametrize("values", [{}, {"region": "South", "extra": 1}])
def test_invalid_custom_values_are_rejected(make_member, values):
    org = make_member("a@example.com").organization
    project_type = ProjectType.objects.create(
        organization=org, name="Regional", custom_fields=[{"key": "region", "required": True}]
    )
    project = Project(
        organization=org, project_type=project_type, name="X", custom_values=values
    )

    with pytest.raises(ValidationError):
        project.full_clean()
        
def test_labels_fall_back_to_defaults(make_member):
    project = make_project(make_member("a@example.com").organization, "P")
    project.project_type.settings = {"labels": {"project_plural": "Audits"}}

    assert project.labels["project_plural"] == "Audits"
    assert project.labels["objective_plural"] == "Objectives"