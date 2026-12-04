from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("reservation/<str:pnr>/", views.pay, name="pay"),
    path("reservation/<str:pnr>/recu/", views.receipt, name="receipt"),
    path("facture/<str:number>/", views.pay_invoice, name="pay_invoice"),
    path("notification/<str:code>/", views.notify, name="notify"),
    path("retour/<str:reference>/", views.online_return, name="online_return"),
    path("test-prestataire/<str:reference>/", views.test_provider_page, name="test_provider_page"),
]
