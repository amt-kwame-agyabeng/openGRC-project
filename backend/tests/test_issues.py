import datetime

import pytest
from django.core.exceptions import ValidationError

from issues.models import Action, Issue
from projects.models import Project, ProjectType


def make_issue(org, **fields):
    project_type = ProjectType.objects.create(
        organization=org, name="Internal", rating_scale=["Low", "High"]
    )
    project = Project.objects.create(organization=org, project_type=project_type, name="P")
    return Issue(organization=org, project=project, title="Missing approval", **fields)


def test_severity_must_match_rating_scale(make_member):
    issue = make_issue(make_member("a@example.com").organization, severity="Extreme")

    with pytest.raises(ValidationError):
        issue.full_clean()


def test_action_owner_from_another_organization_is_rejected(make_member):
    mine = make_member("a@example.com", slug="a")
    theirs = make_member("b@example.com", slug="b")
    issue = make_issue(mine.organization)
    issue.save()
    action = Action(
        organization=mine.organization,
        issue=issue,
        title="Fix",
        owner=theirs.user,
        due_date=datetime.date(2027, 1, 31),
    )

    with pytest.raises(ValidationError):
        action.full_clean()
        
def test_other_organization_issues_are_hidden(client, make_member):
    mine = make_member("a@example.com", slug="a")
    theirs = make_member("b@example.com", slug="b")
    hidden = make_issue(theirs.organization)
    hidden.save()
    client.force_login(mine.user)

    assert hidden.title not in client.get("/issues/").content.decode()
    assert client.get(f"/issues/{hidden.pk}/").status_code == 404
    
def test_sidebar_shows_issues_link(client, make_member):
    client.force_login(make_member("a@example.com").user)

    assert 'href="/issues/"' in client.get("/projects/").content.decode()