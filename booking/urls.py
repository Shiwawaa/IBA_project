from django.urls import path

from . import views

app_name = "booking"

urlpatterns = [
    path("api/airports/", views.airports_api, name="airports_api"),
    path("api/dates/", views.dates_api, name="dates_api"),
    path("resultats/", views.results, name="results"),
    path("reserver/", views.checkout, name="checkout"),
    path("reservation/rechercher/", views.manage_lookup, name="manage_lookup"),
    path("reservation/<str:pnr>/", views.detail, name="detail"),
    path("reservation/<str:pnr>/annuler/", views.cancel, name="cancel"),
    path("reservation/<str:pnr>/billet/", views.ticket, name="ticket"),
]
