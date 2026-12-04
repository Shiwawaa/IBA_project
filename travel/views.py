from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from booking.access import can_open
from booking.models import Booking
from core.permissions import public

from . import services
from .forms import TravelDocumentsForm

OPEN_STATUSES = (Booking.Status.PENDING, Booking.Status.CONFIRMED)


def _booking(request, pnr):
    booking = get_object_or_404(Booking.objects.select_related(
        "outbound__origin", "outbound__destination", "inbound__origin", "inbound__destination"), pnr=pnr.upper())
    if not can_open(request, booking):
        return None, redirect(reverse("website:home") + "#reservation")
    if booking.status not in OPEN_STATUSES:
        return None, redirect("booking:detail", pnr=booking.pnr)
    return booking, None


def _initial(docs):
    return {"nationality": docs.nationality, "passport_expires_on": docs.passport_expires_on,
            "visa_valid_from": docs.visa_valid_from, "visa_valid_until": docs.visa_valid_until,
            "yellow_fever_vaccinated": docs.yellow_fever_vaccinated}


@public
def notebook(request, pnr):
    booking, refusal = _booking(request, pnr)
    if refusal:
        return refusal
    data = services.notebook(booking)
    posted = request.POST.get("passenger") if request.method == "POST" else None
    language = translation.get_language()
    for row in data["passengers"]:
        prefix = f"p{row['passenger'].pk}"
        if posted == str(row["passenger"].pk):
            form = TravelDocumentsForm(request.POST, request.FILES, prefix=prefix)
            if form.is_valid():
                services.save_documents(row["docs"], form.cleaned_data, request=request)
                messages.success(request, _("Informations enregistrées pour %(name)s.")
                                 % {"name": f"{row['passenger'].first_name} {row['passenger'].last_name}"})
                return redirect("travel:notebook", pnr=booking.pnr)
        else:
            form = TravelDocumentsForm(initial=_initial(row["docs"]), prefix=prefix)
        row["form"] = form
        row["documents"] = [d.label(language) for d in row["rule"].documents.all()] if row["rule"] else []
    country = data["country"]
    return render(request, "travel/notebook.html", {
        "b": booking, **data,
        "country_name": country.name(language) if country else "",
        "health": country.health(language) if country else "",
        "advice": country.advice(language) if country else "",
        "advice_read": all(r["docs"].advice_read_at for r in data["passengers"]),
    })


@public
@require_POST
def acknowledge(request, pnr):
    booking, refusal = _booking(request, pnr)
    if refusal:
        return refusal
    services.acknowledge_advice(booking, request=request)
    return redirect("travel:notebook", pnr=booking.pnr)


@public
def printable(request, pnr):
    booking, refusal = _booking(request, pnr)
    if refusal:
        return refusal
    data = services.notebook(booking)
    if not data["complete"]:
        messages.error(request, _("Votre carnet n'est pas encore complet : corrigez les points en rouge."))
        return redirect("travel:notebook", pnr=booking.pnr)
    language = translation.get_language()
    country = data["country"]
    return render(request, "travel/printable.html", {
        "b": booking, **data, "country_name": country.name(language),
        "health": country.health(language), "advice": country.advice(language)})
