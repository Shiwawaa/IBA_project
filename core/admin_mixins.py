"""Admin screens that write every create / change / delete to the audit log."""
from django.db import transaction
from django.forms.models import model_to_dict

from . import audit

SECRET_FIELDS = {"password"}


def snapshot(obj):
    """Field values worth auditing: JSON-safe, secrets left out."""
    if obj is None or obj.pk is None:
        return None
    data = model_to_dict(obj, exclude=SECRET_FIELDS)
    return {k: (v if isinstance(v, (str, int, float, bool, type(None))) else str(v)) for k, v in data.items()}


def _changed(before, after):
    if before is None:
        return None, after
    keys = [k for k in after if before.get(k) != after.get(k)]
    return {k: before.get(k) for k in keys}, {k: after.get(k) for k in keys}


class AuditedAdminMixin:
    """Mix into a ModelAdmin (and its inlines are covered through save_formset)."""

    def _label(self, obj):
        return obj._meta.model_name

    def save_model(self, request, obj, form, change):
        before = snapshot(type(obj).objects.filter(pk=obj.pk).first()) if change and obj.pk else None
        with transaction.atomic():
            super().save_model(request, obj, form, change)
            old, new = _changed(before, snapshot(obj))
            if not change or new:
                audit.record(f"{self._label(obj)}.{'updated' if change else 'created'}", obj,
                             request=request, before=old, after=new)

    def delete_model(self, request, obj):
        before = snapshot(obj)
        with transaction.atomic():
            audit.record(f"{self._label(obj)}.deleted", obj, request=request, before=before)
            super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        with transaction.atomic():
            for obj in queryset:
                audit.record(f"{self._label(obj)}.deleted", obj, request=request, before=snapshot(obj))
            super().delete_queryset(request, queryset)

    def save_formset(self, request, form, formset, change):
        befores = {f.instance.pk: snapshot(type(f.instance).objects.filter(pk=f.instance.pk).first())
                   for f in formset.forms if f.instance.pk}
        with transaction.atomic():
            for deleted in getattr(formset, "deleted_forms", []):   # known before saving
                obj = deleted.instance
                if obj.pk:
                    audit.record(f"{self._label(obj)}.deleted", obj, request=request, before=snapshot(obj))
            super().save_formset(request, form, formset, change)
            for obj in getattr(formset, "new_objects", []):
                audit.record(f"{self._label(obj)}.created", obj, request=request, after=snapshot(obj))
            for obj, _fields in getattr(formset, "changed_objects", []):
                old, new = _changed(befores.get(obj.pk), snapshot(obj))
                if new:
                    audit.record(f"{self._label(obj)}.updated", obj, request=request, before=old, after=new)
