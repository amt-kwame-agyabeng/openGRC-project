from django.views.generic import DetailView, ListView

from .models import Membership
from .permissions import TenantViewMixin


class MemberList(TenantViewMixin, ListView):
    permission = "members.view"
    queryset = Membership.objects.select_related("user").order_by("user__email")


class MemberDetail(TenantViewMixin, DetailView):
    permission = "members.view"
    queryset = Membership.objects.select_related("user")
