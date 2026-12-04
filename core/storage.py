"""Private files (payment proofs, passports, visa documents).

Rules:
- stored only in the "private" storage (local private_media/ folder, or a private bucket online);
- checked on upload: extension, real file type (first bytes) and size;
- served only by a view that has ALREADY checked the user's permission, via private_file_response().
Never put these files, or their names, in URLs, logs or WhatsApp links.
"""
import os
import uuid

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.storage import InvalidStorageError, storages
from django.http import FileResponse, HttpResponseRedirect
from django.utils.translation import gettext as _

# extension -> (content type, accepted first bytes)
FILE_TYPES = {
    "pdf": ("application/pdf", (b"%PDF-",)),
    "jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    "jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    "png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
}
DEFAULT_TYPES = ("pdf", "jpg", "jpeg", "png")


def private_storage():
    try:
        return storages["private"]
    except InvalidStorageError:
        raise ImproperlyConfigured(
            "Stockage privé non configuré : définissez MEDIA_PRIVATE_S3_BUCKET (voir DEPLOIEMENT.md). "
            "Les documents privés ne sont jamais enregistrés sur le disque du serveur en ligne.") from None


def private_upload_to(prefix):
    """upload_to for FileFields: <prefix>/<random>.<ext>. The customer's file name is never kept."""
    def upload_to(instance, filename):
        ext = os.path.splitext(filename)[1].lower().lstrip(".")
        return f"{prefix}/{uuid.uuid4().hex}.{ext}"
    upload_to.__name__ = f"private_upload_to_{prefix}"
    return upload_to


def validate_upload(uploaded, allowed=DEFAULT_TYPES, max_bytes=None):
    """Raises ValidationError unless the file is an allowed type (by extension AND content) and small enough."""
    max_bytes = max_bytes or settings.PRIVATE_UPLOAD_MAX_BYTES
    ext = os.path.splitext(uploaded.name or "")[1].lower().lstrip(".")
    if ext not in allowed or ext not in FILE_TYPES:
        raise ValidationError(_("Type de fichier non accepté. Formats acceptés : %(types)s.")
                              % {"types": ", ".join(t.upper() for t in allowed)})
    if uploaded.size > max_bytes:
        raise ValidationError(_("Fichier trop volumineux (maximum %(mb)s Mo).")
                              % {"mb": round(max_bytes / 1024 / 1024, 1)})
    uploaded.seek(0)
    head = uploaded.read(16)
    uploaded.seek(0)
    if not any(head.startswith(magic) for magic in FILE_TYPES[ext][1]):
        raise ValidationError(_("Le contenu du fichier ne correspond pas à son format."))


def private_file_response(fieldfile, download_name=None):
    """Return the file to a user WHOSE PERMISSION THE CALLING VIEW HAS ALREADY CHECKED.

    Local disk: streamed by Django. Private bucket: redirect to a signed link valid 2 minutes.
    """
    storage = fieldfile.storage
    if hasattr(storage, "path"):
        try:
            path = storage.path(fieldfile.name)
        except NotImplementedError:
            path = None
        if path:
            response = FileResponse(open(path, "rb"), as_attachment=False, filename=download_name)
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            return response
    response = HttpResponseRedirect(storage.url(fieldfile.name))
    response["Cache-Control"] = "private, no-store"
    return response
