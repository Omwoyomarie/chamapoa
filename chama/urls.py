from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("logout/", views.logout_view, name="logout"),
    path("idle-logout/", views.idle_logout, name="idle_logout"),
    path("ping/", views.ping, name="ping"),

    path("member/", views.member_dashboard, name="member_dashboard"),
    path("member/apply/", views.member_apply, name="member_apply"),

    path("treasurer/", views.treasurer_dashboard, name="treasurer_dashboard"),
    path("treasurer/contribution/", views.add_contribution, name="add_contribution"),
    path("treasurer/loans/<int:pk>/repay/", views.loan_repay, name="loan_repay"),
    path("treasurer/loans/<int:pk>/<str:action>/", views.loan_action, name="loan_action"),

    path("committee/", views.committee_dashboard, name="committee_dashboard"),
    path("flags/<int:pk>/review/", views.review_flag, name="review_flag"),
]
