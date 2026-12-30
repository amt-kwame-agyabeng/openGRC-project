from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from organizations.models import TenantModel


class Status(models.TextChoices):
    OPEN = "open", "Open"
    IN_PROGRESS = "in_progress", "In progress"
    CLOSED = "closed", "Closed"


class Issue(TenantModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="issues"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=Status, default=Status.OPEN)

    def clean(self):
        if not self.project_id:
            return
        if self.project.organization_id != self.organization_id:
            raise ValidationError("Project belongs to another organization.")
        scale = self.project.project_type.rating_scale
        if self.severity and scale and self.severity not in scale:
            raise ValidationError({"severity": f"Choose one of: {scale}"})

    def __str__(self):
        return self.title


class Action(TenantModel):
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name="actions")
    title = models.CharField(max_length=200)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="actions"
    )
    due_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status, default=Status.OPEN)

    def clean(self):
        if self.issue_id and self.issue.organization_id != self.organization_id:
            raise ValidationError("Issue belongs to another organization.")
        if self.owner_id:
            membership = getattr(self.owner, "membership", None)
            if membership is None or membership.organization_id != self.organization_id:
                raise ValidationError({"owner": "Owner must belong to this organization."})

    def __str__(self):
        return self.title