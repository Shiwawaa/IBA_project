import logging
import time

from django.conf import settings
from django.core.mail import EmailMessage
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import OTHER, ContactForm
from .models import ContactMessage, Service, StaffMember

log = logging.getLogger(__name__)


def home(request):
    return render(request, "website/home.html")


def services(request):
    return render(request, "website/services.html", {
        "active": "services", "services": Service.objects.filter(is_active=True)})


def team(request):
    return render(request, "website/team.html", {
        "active": "team", "members": StaffMember.objects.filter(is_active=True)})


def _send_to_iba(msg):
    """Envoie le message d'un visiteur à l'adresse d'IBA. Retourne True si l'e-mail est parti."""
    recipient = getattr(settings, "IBA_EMAIL", "").strip()
    if not recipient:
        return False
    body = (f"Nouveau message reçu depuis le site IBA\n\n"
            f"Nom : {msg.name}\nE-mail : {msg.email}\nTéléphone : {msg.phone or '—'}\nSujet : {msg.subject}\n\n"
            f"{msg.message}\n")
    try:
        EmailMessage(subject=f"[Site IBA] {msg.subject} — {msg.name}", body=body,
                     to=[recipient], reply_to=[msg.email]).send()
    except Exception:
        log.exception("Envoi du message de contact impossible")
        return False
    return True


def contact(request):
    subjects = list(Service.objects.filter(is_active=True).values_list("title", flat=True))
    if request.method == "POST":
        form = ContactForm(request.POST, subjects=subjects)
        if request.POST.get("website"):                     # champ piège (anti-robots) : on fait semblant d'accepter
            return redirect(reverse("website:contact") + "?envoye=1#formulaire")
        now = time.time()
        recent = [t for t in request.session.get("contact_sent", []) if now - t < 3600]
        if len(recent) >= 5:
            form.add_error(None, "Trop de messages envoyés depuis cet appareil. Réessayez dans une heure.")
        elif form.is_valid():
            d = form.cleaned_data
            msg = ContactMessage.objects.create(name=d["name"], email=d["email"], phone=d["phone"],
                                                subject=d["subject"], message=d["message"])
            msg.email_sent = _send_to_iba(msg)
            msg.save(update_fields=["email_sent"])
            request.session["contact_sent"] = recent + [now]
            return redirect(reverse("website:contact") + "?envoye=1#formulaire")
    else:
        wanted = request.GET.get("sujet", "")
        form = ContactForm(initial={"subject": wanted if wanted in subjects else OTHER}, subjects=subjects)
    return render(request, "website/contact.html", {
        "active": "contact", "form": form, "sent": request.GET.get("envoye") == "1"})