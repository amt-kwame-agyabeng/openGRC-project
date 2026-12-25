from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("members/", views.MemberList.as_view(), name="members"),
    path("members/<int:pk>/", views.MemberDetail.as_view(), name="member"),
]
