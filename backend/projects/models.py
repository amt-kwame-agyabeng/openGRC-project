from django.core.exceptions import ValidationError
from django.db import models

from organizations.models import TenantModel

DEFAULT_LABELS = {
    "project_singular": "Project",
    "project_plural": "Projects",
    "objective_singular": "Objective",
    "objective_plural": "Objectives",
}

class ProjectType(TenantModel):
    name = models.CharField(max_length=100)
    rating_scale = models.JSONField(default=list, blank=True)
    audit_rounds = models.PositiveSmallIntegerField(default=1)
    # Example: [{"key": "region", "required": True}]
    custom_fields = models.JSONField(default=list, blank=True)
    settings = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"], name="unique_project_type_per_org"
            )
        ]

    def __str__(self):
        return self.name


class Project(TenantModel):
    project_type = models.ForeignKey(ProjectType, on_delete=models.PROTECT, related_name="projects")
    name = models.CharField(max_length=200)
    custom_values = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    @property
    def labels(self):
        return {**DEFAULT_LABELS, **self.project_type.settings.get("labels", {})}

    def clean(self):
        if not self.project_type_id:
            return
        if self.project_type.organization_id != self.organization_id:
            raise ValidationError("Project type belongs to another organization.")
        defined = {f["key"]: f for f in self.project_type.custom_fields}
        unknown = set(self.custom_values) - set(defined)
        missing = [
            key for key, f in defined.items()
            if f.get("required") and self.custom_values.get(key) in (None, "")
        ]
        if unknown or missing:
            raise ValidationError(f"Unknown fields: {sorted(unknown)}. Missing fields: {missing}.")

    def __str__(self):
        return self.name


class Objective(TenantModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="objectives")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    def clean(self):
        if self.project_id and self.project.organization_id != self.organization_id:
            raise ValidationError("Project belongs to another organization.")

    def __str__(self):
        return self.title