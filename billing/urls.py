from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("", views.invoices, name="invoices"),
    path("<str:number>/", views.invoice, name="invoice"),
]
