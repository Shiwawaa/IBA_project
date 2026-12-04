from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Sécurité et audit"

    def ready(self):
        from . import audit  # noqa: F401  (connects the login/logout signals)
