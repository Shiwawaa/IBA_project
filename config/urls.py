from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    path("vols/", include("booking.urls")),
    path("", include("website.urls")),
]

if settings.SQLITE_SNAPSHOT:
    # En ligne avec la base SQLite embarquée, rien de ce qui est écrit n'est conservé :
    # l'administration et la console ne sont disponibles qu'en local (modifier, puis commiter db.sqlite3).
    # Les photos envoyées en local (dossier media/, commité) sont servies telles quelles.
    urlpatterns.insert(0, re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}))
else:
    urlpatterns[:0] = [
        path("admin/", admin.site.urls),
        path("console/", include("console.urls")),
    ]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)   # photos (mode développement)
