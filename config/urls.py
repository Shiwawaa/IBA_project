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
    # Online with the embedded SQLite database, nothing written is persisted:
    # the admin and console are only available locally (edit, then commit db.sqlite3).
    # Photos uploaded locally (media/ folder, committed) are served as-is.
    urlpatterns.insert(0, re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}))
else:
    urlpatterns[:0] = [
        path(settings.ADMIN_URL, admin.site.urls),
        path("console/", include("console.urls")),
    ]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)   # photos (development mode)
