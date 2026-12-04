from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.decorators.http import require_POST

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
    path("paiements/", views.payments, name="payments"),
    path("paiements/<int:pk>/", views.payment_detail, name="payment_detail"),
    path("paiements/<int:pk>/preuve/", views.payment_proof, name="payment_proof"),
    path("paiements/<int:pk>/confirmer/", require_POST(views.payment_confirm), name="payment_confirm"),
    path("paiements/<int:pk>/refuser/", require_POST(views.payment_reject), name="payment_reject"),
    path("paiements/<int:pk>/traite/", require_POST(views.payment_resolve), name="payment_resolve"),
    path("factures/", views.invoices, name="invoices"),
    path("factures/<str:number>/", views.invoice_detail, name="invoice_detail"),
    path("visas/", views.visas, name="visas"),
    path("visas/<str:reference>/", views.visa_detail, name="visa_detail"),
    path("visas/<str:reference>/visa/", views.visa_file, name="visa_granted_file"),
    path("visas/<str:reference>/document/<int:document_id>/", views.visa_file, name="visa_document"),
    path("reservations/", views.booking_search, name="booking_search"),
    path("reservations/<str:pnr>/", views.booking_detail, name="booking_detail"),
    path("reservations/<str:pnr>/billet/", require_POST(views.booking_ticket), name="booking_ticket"),
    path("reservations/<str:pnr>/billet/voir/", views.booking_ticket_file, name="booking_ticket_file"),
    path("reservations/<str:pnr>/passagers/<int:passenger_id>/<str:kind>/", views.passenger_scan,
         name="passenger_scan"),
]
