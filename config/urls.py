from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from billing import views as billing_views

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("console/", include("console.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path("vols/", include("booking.urls")),
    path("paiement/", include("payments.urls")),
    path("carnet/", include("travel.urls")),
    path("visas/", include("visas.urls")),
    path("compte/factures/", include("billing.urls")),
    path("compte/", include("accounts.urls")),
    path("cron/facturation/", billing_views.cron_daily, name="cron_billing"),
    path("", include("website.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)   # photos (development mode only)
