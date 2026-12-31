"""Server-side role checks. Anything not listed here is denied."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404

from .models import Role

# Provisional: confirm with the team before adding workflow permissions.
PERMISSIONS = {
    "members.view": {Role.ADMIN, Role.PROJECT_MANAGER},
    "projects.view": {Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER},
    "issues.view": {Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER},
    "risks.view": {Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER},
    "actions.view": {Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER},
    "reports.view": {Role.ADMIN, Role.PROJECT_MANAGER, Role.AUDITOR, Role.VIEWER},
}


def has_permission(membership, permission):
    return membership.role in PERMISSIONS.get(permission, set())


class TenantViewMixin(LoginRequiredMixin):
    """Checks the role, then limits every query to the user's organization.

    No membership or another organization's record: 404. Wrong role: 403.
    """

    permission = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        membership = getattr(request.user, "membership", None)
        if membership is None:
            raise Http404
        if not has_permission(membership, self.permission):
            raise PermissionDenied
        self.membership = membership
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return super().get_queryset().for_organization(self.membership.organization)
