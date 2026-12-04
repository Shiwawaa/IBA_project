import logging
import time

from django.conf import settings
from django.core.mail import EmailMessage
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _

from core.permissions import public

from .forms import OTHER, ContactForm
from .models import ContactMessage, Service, StaffMember

log = logging.getLogger(__name__)


@public
def home(request):
    return render(request, "website/home.html")


@public
def services(request):
    return render(request, "website/services.html", {
        "active": "services", "services": Service.objects.filter(is_active=True)})


@public
def team(request):
    return render(request, "website/team.html", {
        "active": "team", "members": StaffMember.objects.filter(is_active=True)})


def _send_to_iba(msg):
    """Envoie le message d'un visiteur à l'adresse d'IBA. Retourne True si l'e-mail est parti."""
    recipient = getattr(settings, "IBA_EMAIL", "").strip()
    if not recipient:
        return False
    if not getattr(settings, "IBA_SMTP_READY", False) and not settings.DEBUG:
        log.error("E-mail non envoyé : IBA_SMTP_USER / IBA_SMTP_PASSWORD ne sont pas configurés.")
        return False
    body = (_("Nouveau message reçu depuis le site IBA") + "\n\n"
            + _("Nom") + f" : {msg.name}\n"
            + _("E-mail") + f" : {msg.email}\n"
            + _("Téléphone") + f" : {msg.phone or '—'}\n"
            + _("Sujet") + f" : {msg.subject}\n\n"
            + f"{msg.message}\n")
    try:
        sent = EmailMessage(subject=f"[Site IBA] {msg.subject} — {msg.name}", body=body,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            to=[recipient], reply_to=[msg.email]).send()
    except Exception:
        log.exception("Envoi du message de contact impossible (destinataire : %s)", recipient)
        return False
    if not sent:
        log.error("Message de contact non remis à %s", recipient)
    return bool(sent)


@public
def contact(request):
    services_qs = list(Service.objects.filter(is_active=True))
    subjects = [(s.title, s.display_title) for s in services_qs]
    if request.method == "POST":
        form = ContactForm(request.POST, subjects=subjects)
        if request.POST.get("website"):                     # honeypot field (anti-bot): pretend to accept
            return redirect(reverse("website:contact") + "?envoye=1#formulaire")
        now = time.time()
        recent = [t for t in request.session.get("contact_sent", []) if now - t < 3600]
        if len(recent) >= 5:
            form.add_error(None, _("Trop de messages envoyés depuis cet appareil. Réessayez dans une heure."))
        elif form.is_valid():
            d = form.cleaned_data
            msg = ContactMessage.objects.create(name=d["name"], email=d["email"], phone=d["phone"],
                                                subject=d["subject"], message=d["message"])
            msg.email_sent = _send_to_iba(msg)
            msg.save(update_fields=["email_sent"])
            request.session["contact_sent"] = recent + [now]
            result = "envoye" if msg.email_sent else "echec"
            return redirect(reverse("website:contact") + f"?{result}=1#formulaire")
    else:
        wanted = request.GET.get("sujet", "")
        subject_values = [value for value, _label in subjects]
        form = ContactForm(initial={"subject": wanted if wanted in subject_values else OTHER}, subjects=subjects)
    return render(request, "website/contact.html", {
        "active": "contact", "form": form,
        "sent": request.GET.get("envoye") == "1",
        "mail_failed": request.GET.get("echec") == "1"})
