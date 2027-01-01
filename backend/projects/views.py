from django.views.generic import DetailView, ListView

from organizations.permissions import TenantViewMixin

from .models import Project


class ProjectListView(TenantViewMixin, ListView):
    model = Project
    ordering = ["name"]
    permission = "projects.view"


class ProjectDetailView(TenantViewMixin, DetailView):
    model = Project
    permission = "projects.view"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["objectives"] = self.object.objectives.order_by("pk")
        return context