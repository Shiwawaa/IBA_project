from django.contrib.auth import views as auth_views
from django.urls import path

from core.permissions import public

from . import views
from .forms import StaffAuthenticationForm

app_name = "console"

urlpatterns = [
    path(
        "login/",
        public(auth_views.LoginView.as_view(template_name="console/login.html",
                                            authentication_form=StaffAuthenticationForm)),
        name="login",
    ),
    path("logout/", public(auth_views.LogoutView.as_view()), name="logout"),
    path("", views.dashboard, name="dashboard"),
]
