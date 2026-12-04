from django.conf import settings
from django.db import models


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Le journal d'audit est en ajout seul.")

    def delete(self):
        raise PermissionError("Le journal d'audit est en ajout seul.")


class AuditLog(models.Model):
    """Append-only record of who did what. Write it ONLY through core.audit.record()."""

    created_at = models.DateTimeField("Date", auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="+", verbose_name="Utilisateur")
    actor_label = models.CharField("Auteur", max_length=150,
                                   help_text="Nom d'utilisateur au moment de l'action, « client » ou « système ».")
    action = models.CharField("Action", max_length=60, db_index=True)
    object_type = models.CharField("Type d'objet", max_length=60, blank=True)
    object_id = models.CharField("Identifiant", max_length=64, blank=True, db_index=True)
    object_repr = models.CharField("Objet", max_length=200, blank=True)
    changes = models.JSONField("Avant / après", default=dict, blank=True)
    ip = models.GenericIPAddressField("Adresse IP", null=True, blank=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"

    def __str__(self):
        return f"{self.created_at:%d/%m/%Y %H:%M} {self.actor_label} {self.action} {self.object_repr}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Le journal d'audit est en ajout seul.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Le journal d'audit est en ajout seul.")


class RateLimitHit(models.Model):
    """One attempt at a rate-limited action (sign-up, password reset…). Old rows are pruned on use."""

    key = models.CharField(max_length=120, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "tentative limitée"
        verbose_name_plural = "tentatives limitées"
