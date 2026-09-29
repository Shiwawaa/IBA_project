from django.db import models
from django.templatetags.static import static


class Service(models.Model):
    TONES = [("blue", "Bleu"), ("gold", "Or"), ("green", "Vert"), ("violet", "Violet"), ("red", "Rouge")]

    title = models.CharField("Titre", max_length=80)
    description = models.TextField("Description")
    details = models.TextField("Détails (un point par ligne)", blank=True)
    icon = models.CharField(
        "Icône", max_length=40, default="flight",
        help_text="Nom d'une icône Material Symbols, ex. : flight, hotel, landscape, verified_user "
                  "(liste : fonts.google.com/icons).")
    tone = models.CharField("Couleur", max_length=10, choices=TONES, default="blue")
    photo = models.ImageField(
        "Photo", upload_to="services/", blank=True,
        help_text="Photo affichée sur la page Services. Si vide, l'image du site (champ suivant) est utilisée.")
    static_image = models.CharField(
        "Image du site", max_length=100, blank=True,
        help_text="Nom d'un fichier du dossier static/website/img/services/, ex. : vols.jpg")
    order = models.PositiveSmallIntegerField("Ordre d'affichage", default=0)
    is_active = models.BooleanField("Affiché sur le site", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "service"
        verbose_name_plural = "services"

    def __str__(self):
        return self.title

    def points(self):
        return [line.strip() for line in self.details.splitlines() if line.strip()]

    @property
    def image_url(self):
        """Photo envoyée depuis l'administration, sinon image du dossier static, sinon rien."""
        if self.photo:
            return self.photo.url
        if self.static_image:
            return static(f"website/img/services/{self.static_image}")
        return ""


class StaffMember(models.Model):
    name = models.CharField("Nom complet", max_length=100)
    role = models.CharField("Poste", max_length=100)
    bio = models.TextField("Présentation courte", blank=True)
    photo = models.ImageField("Photo", upload_to="staff/", blank=True)
    order = models.PositiveSmallIntegerField("Ordre d'affichage", default=0)
    is_active = models.BooleanField("Affiché sur le site", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "membre du personnel"
        verbose_name_plural = "personnel"

    def __str__(self):
        return f"{self.name} — {self.role}"

    @property
    def initials(self):
        return "".join(w[0] for w in self.name.split()[:2]).upper()


class ContactMessage(models.Model):
    name = models.CharField("Nom", max_length=80)
    email = models.EmailField("E-mail")
    phone = models.CharField("Téléphone", max_length=20, blank=True)
    subject = models.CharField("Sujet", max_length=120)
    message = models.TextField("Message")
    created_at = models.DateTimeField("Reçu le", auto_now_add=True)
    email_sent = models.BooleanField("Transmis par e-mail à IBA", default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "message reçu"
        verbose_name_plural = "messages reçus"

    def __str__(self):
        return f"{self.name} — {self.subject}"