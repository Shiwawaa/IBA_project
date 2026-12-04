from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("reservation/<str:pnr>/", views.pay, name="pay"),
    path("reservation/<str:pnr>/recu/", views.receipt, name="receipt"),
]
