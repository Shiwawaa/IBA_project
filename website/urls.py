from django.urls import path

from . import views

app_name = "website"

urlpatterns = [
    path("", views.home, name="home"),
    path("services/", views.services, name="services"),
    path("equipe/", views.team, name="team"),
    path("contact/", views.contact, name="contact"),
]
