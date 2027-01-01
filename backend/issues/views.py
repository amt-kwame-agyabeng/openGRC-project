from django.views.generic import DetailView, ListView

from organizations.permissions import TenantViewMixin

from .models import Issue


class IssueListView(TenantViewMixin, ListView):
    model = Issue
    ordering = ["pk"]
    permission = "issues.view"
    extra_context = {"nav_active": "issues"}


class IssueDetailView(TenantViewMixin, DetailView):
    model = Issue
    permission = "issues.view"
    extra_context = {"nav_active": "issues"}