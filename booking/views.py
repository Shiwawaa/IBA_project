import re
import time
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from accounts.services import active_membership, get_profile
from billing import credit
from core import audit
from core.permissions import public
from core.storage import private_file_response

from . import services
from .access import can_open, remember
from .models import Airport, Booking, Flight

CURRENCIES = ("XAF", "EUR")
NAME_RE = re.compile(r"^[^\W\d_]+(?:[ '’\-][^\W\d_]+)*$", re.UNICODE)
PHONE_RE = re.compile(r"^\+?[0-9 ]{8,20}$")


def _is_xhr(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _airport_dict(a, served=False):
    return {"code": a.code, "city": a.city, "name": a.name, "country": a.country, "served": served}


# ------------------------------------------------------------------ API --
@public
@require_GET
def airports_api(request):
    """Suggestions d'aéroports (tous les aéroports IATA du monde, recherche sans accents).

    ?q=texte   ?exclude=CODE (déjà choisi de l'autre côté)   ?origin=CODE (marque les destinations desservies)
    """
    q = services.norm(request.GET.get("q", ""))
    exclude = request.GET.get("exclude", "").upper()
    origin = request.GET.get("origin", "").upper()
    qs = Airport.objects.filter(is_active=True)
    if exclude:
        qs = qs.exclude(code=exclude)
    qs = qs.filter(search_text__contains=q) if q else qs.filter(priority__gt=0)
    served = services.served_destinations(origin) if origin else set()

    def rank(a):
        if q and a.code.lower() == q:
            match = 0
        elif q and services.norm(a.city).startswith(q):
            match = 1
        elif q and services.norm(a.name).startswith(q):
            match = 2
        else:
            match = 3
        return (0 if a.code in served else 1, match, -a.priority, services.norm(a.city), a.code)

    rows = sorted(qs.order_by("-priority", "city")[:600], key=rank)[:15]
    return JsonResponse({"results": [_airport_dict(a, a.code in served) for a in rows]})


@public
@require_GET
def dates_api(request):
    origin = request.GET.get("origin", "").upper()
    destination = request.GET.get("destination", "").upper()
    dates = services.available_dates(origin, destination)
    return JsonResponse({"dates": [d.isoformat() for d in dates]})


# -------------------------------------------------------------- helpers --
def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _search_params(data):
    p = {"trip": data.get("trip") if data.get("trip") in ("oneway", "round") else "round"}
    p["currency"] = data.get("currency") if data.get("currency") in CURRENCIES else "XAF"
    try:
        p["adults"] = int(data.get("adults", 1))
    except ValueError:
        p["adults"] = 0
    if not 1 <= p["adults"] <= 9:
        raise ValueError(_("Le nombre de passagers doit être compris entre 1 et 9."))
    codes = []
    for key in ("origin", "destination"):
        code = (data.get(key) or "").upper()
        if not Airport.objects.filter(code=code, is_active=True).exists():
            raise ValueError(_("Aéroport de départ ou d'arrivée invalide."))
        codes.append(code)
    if codes[0] == codes[1]:
        raise ValueError(_("Le départ et l'arrivée doivent être différents."))
    p["origin"], p["destination"] = codes
    today = timezone.localdate()
    p["depart"] = _parse_date(data.get("depart"))
    if not p["depart"] or p["depart"] < today:
        raise ValueError(_("Date de départ invalide."))
    p["return"] = None
    if p["trip"] == "round":
        p["return"] = _parse_date(data.get("return"))
        if not p["return"] or p["return"] < p["depart"]:
            raise ValueError(_("Date de retour invalide."))
    return p


def _strip(request, p, param, origin, dest, day, min_day, span=3):
    prices = services.day_prices(origin, dest, day - timedelta(days=span), day + timedelta(days=span), p["adults"])
    query = request.GET.copy()
    items = []
    for i in range(-span, span + 1):
        d = day + timedelta(days=i)
        if d < min_day:
            continue
        query[param] = d.isoformat()
        items.append({"date": d, "price": prices.get(d), "active": i == 0, "url": "?" + query.urlencode()})
    return items


# ---------------------------------------------------------------- pages --
@public
def results(request):
    try:
        p = _search_params(request.GET)
    except ValueError as exc:
        return render(request, "booking/results.html", {"error": str(exc)}, status=400)
    today = timezone.localdate()
    out = services.search_flights(p["origin"], p["destination"], p["depart"], p["adults"])
    ctx = {
        "p": p, "outbound": out,
        "origin": Airport.objects.get(pk=p["origin"]), "destination": Airport.objects.get(pk=p["destination"]),
        "out_strip": _strip(request, p, "depart", p["origin"], p["destination"], p["depart"], today),
    }
    if p["trip"] == "round":
        ctx["inbound"] = services.search_flights(p["destination"], p["origin"], p["return"], p["adults"])
        ctx["in_strip"] = _strip(request, p, "return", p["destination"], p["origin"], p["return"], p["depart"])
    # No flight found: offer to talk to an IBA agent on WhatsApp (website/_help.html).
    ctx["help_now"] = not out.exists() or (p["trip"] == "round" and not ctx["inbound"].exists())
    return render(request, "booking/results.html", ctx)


def _account_contact(user):
    """Checkout pre-filled with the logged-in customer's e-mail and phone."""
    if not user.is_authenticated:
        return {}
    return {"email": user.email, "phone": get_profile(user).phone}


def _checkout_context(data):
    """Charge et valide les vols choisis. Lève ValueError si invalide."""
    currency = data.get("currency") if data.get("currency") in CURRENCIES else "XAF"
    try:
        adults = int(data.get("adults", 1))
        out_id = int(data.get("out"))
        in_id = int(data["in"]) if data.get("in") else None
    except (TypeError, ValueError):
        raise ValueError(_("Sélection de vol invalide.")) from None
    if not 1 <= adults <= 9:
        raise ValueError(_("Le nombre de passagers doit être compris entre 1 et 9."))
    ids = [out_id] + ([in_id] if in_id else [])
    flights = {f.pk: f for f in Flight.objects.filter(pk__in=ids).select_related("origin", "destination")}
    if len(flights) != len(set(ids)):
        raise ValueError(_("Ce vol n'existe plus."))
    out, inn = flights[out_id], flights.get(in_id) if in_id else None
    now = timezone.now()
    for f in filter(None, (out, inn)):
        if not f.is_active or f.departure <= now + services.MIN_LEAD or (f.seats_available or 0) < adults:
            raise ValueError(_("Le vol %(number)s n'est plus disponible pour %(adults)s passager(s).")
                             % {"number": f.number, "adults": adults})
    if inn and (inn.origin_id != out.destination_id or inn.destination_id != out.origin_id
                or inn.departure <= out.arrival):
        raise ValueError(_("Le vol retour n'est pas compatible avec le vol aller."))
    total = adults * (out.price_xaf + (inn.price_xaf if inn else 0))
    return {"out": out, "inn": inn, "adults": adults, "currency": currency, "total": total,
            "rows": [{"i": i, "first": "", "last": ""} for i in range(adults)]}


@public
def checkout(request):
    data = request.POST if request.method == "POST" else request.GET
    try:
        ctx = _checkout_context(data)
    except ValueError as exc:
        return render(request, "booking/checkout.html", {"fatal": str(exc)}, status=400)
    ctx.update(errors=[], values=data if request.method == "POST" else _account_contact(request.user))
    membership = active_membership(request.user)
    if membership and membership.company.credit_limit_xaf > 0:
        available = credit.available_credit(membership.company)
        ctx.update(credit_company=membership.company, credit_available=available,
                   credit_fits=ctx["total"] <= available)
    if request.method == "POST":
        passengers, errors = [], []
        for row in ctx["rows"]:
            i = row["i"]
            first = data.get(f"first_name_{i}", "").strip()
            last = data.get(f"last_name_{i}", "").strip()
            row["first"], row["last"] = first, last
            if not (NAME_RE.match(first) and NAME_RE.match(last)):
                errors.append(_("Passager %(n)s : renseignez un prénom et un nom valides, tels qu'ils figurent sur la pièce d'identité.") % {"n": i + 1})  # noqa: E501 (msgid on one line)
            passengers.append({"first_name": first, "last_name": last})
        email, phone = data.get("email", "").strip(), data.get("phone", "").strip()
        try:
            validate_email(email)
        except ValidationError:
            errors.append(_("Adresse e-mail invalide."))
        if not PHONE_RE.match(phone):
            errors.append(_("Numéro de téléphone invalide (8 à 20 chiffres, « + » autorisé)."))
        if not errors:
            try:
                customer = request.user if request.user.is_authenticated else None
                booking = services.create_booking(
                    outbound_id=ctx["out"].pk, inbound_id=ctx["inn"].pk if ctx["inn"] else None,
                    passengers=passengers, email=email, phone=phone,
                    customer=customer, company=membership.company if membership else None,
                    on_credit=bool(membership) and data.get("payment_mode") == "CREDIT")
            except services.BookingError as exc:
                errors.append(str(exc))
            else:
                remember(request, booking.pnr)
                return redirect(reverse("booking:detail", args=[booking.pnr]) + "?new=1")
        ctx["errors"] = errors
    return render(request, "booking/checkout.html", ctx)


@public
@require_POST
def manage_lookup(request):
    now = time.time()
    attempts = [t for t in request.session.get("bk_attempts", []) if now - t < 600]
    if len(attempts) >= 6:
        msg = _("Trop de tentatives. Réessayez dans quelques minutes.")
        return JsonResponse({"ok": False, "error": msg}, status=429) if _is_xhr(request) else render(
            request, "booking/results.html", {"error": msg}, status=429)
    booking = services.find_booking(request.POST.get("pnr", ""), request.POST.get("last_name", ""))
    if not booking:
        request.session["bk_attempts"] = attempts + [now]
        msg = _("Aucune réservation ne correspond à ces informations.")
        return JsonResponse({"ok": False, "error": msg}, status=404) if _is_xhr(request) else render(
            request, "booking/results.html", {"error": msg}, status=404)
    remember(request, booking.pnr)
    url = reverse("booking:detail", args=[booking.pnr])
    return JsonResponse({"ok": True, "url": url}) if _is_xhr(request) else redirect(url)


@public
def detail(request, pnr):
    services.expire_holds()
    booking = get_object_or_404(
        Booking.objects.select_related("outbound__origin", "outbound__destination",
                                       "inbound__origin", "inbound__destination"), pnr=pnr.upper())
    if not can_open(request, booking):
        return redirect(reverse("website:home") + "#reservation")
    payments = list(booking.payments.select_related("method").order_by("-declared_at")[:1])
    last = payments[0] if payments else None
    declared = last if last and last.status == "DECLARED" else None
    return render(request, "booking/detail.html", {
        "b": booking, "is_new": request.GET.get("new") == "1",
        "can_cancel": booking.status == Booking.Status.PENDING and not declared,
        "declared": declared,
        "declared_method": declared.method.label(translation.get_language()) if declared else "",
        "rejected": last if last and last.status == "REJECTED" else None,
        "has_receipt": booking.payments.filter(status="CONFIRMED").exists(),
        "online_running": last if last and last.status == "PENDING" else None,
    })


@public
@require_POST
def cancel(request, pnr):
    booking = get_object_or_404(Booking, pnr=pnr.upper())
    if not can_open(request, booking):
        return redirect(reverse("website:home") + "#reservation")
    try:
        # Customers may only cancel an unpaid booking.
        services.cancel_booking(booking, allowed=(Booking.Status.PENDING,), request=request,
                                actor_label=None if request.user.is_authenticated else audit.CUSTOMER)
    except services.BookingError:
        pass  # no longer pending: the detail page shows the current status
    return redirect("booking:detail", pnr=booking.pnr)


@public
def ticket(request, pnr):
    """The e-ticket file, for whoever may open the booking."""
    booking = get_object_or_404(Booking, pnr=pnr.upper())
    if not can_open(request, booking):
        return redirect(reverse("website:home") + "#reservation")
    if not booking.ticket_file:
        return redirect("booking:detail", pnr=booking.pnr)
    ext = booking.ticket_file.name.rsplit(".", 1)[-1].lower()
    return private_file_response(booking.ticket_file, download_name=f"billet-IBA-{booking.pnr}.{ext}")
