from django.urls import path
from . import views
urlpatterns = [
    path("", views.index, name="index"),
    path("home/", views.home, name="home"),
    path("logout/", views.logout_view, name="logout"),
    path("member/", views.member, name="member"),
    path("treasurer/", views.treasurer, name="treasurer"),
    path("auditor/", views.auditor, name="auditor"),
    path("members/", views.members, name="members"),
]
