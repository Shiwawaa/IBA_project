import unicodedata

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.services import visible_bookings
from core.permissions import customer_required, public
from core.storage import private_file_response
from payments import online
from payments import services as payment_services
from payments.models import PaymentMethod
from travel.models import Country, EntryRule, RequiredDocument

from . import services
from .forms import ApplicationForm, DocumentForm, PayVisaForm
from .models import VisaApplication

NATIONALITY = "CM"   # passports handled online for now (see docs/OPEN_QUESTIONS.md)


def _plain(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def _rule_row(rule, language):
    return {"rule": rule, "country": rule.country, "name": rule.country.name(language),
            "online": rule.iba_fee_xaf is not None and rule.regime in (EntryRule.Regime.E_VISA, EntryRule.Regime.EMBASSY)}


@public
def country_list(request):
    language = translation.get_language()
    q = request.GET.get("q", "").strip()
    rules = EntryRule.objects.filter(country__published=True, nationality=NATIONALITY).select_related("country")
    rows = sorted((_rule_row(r, language) for r in rules), key=lambda row: _plain(row["name"]))
    if q:
        rows = [row for row in rows if _plain(q) in _plain(row["name"])]
    return render(request, "visas/list.html", {"rows": rows, "q": q})


@public
def country_detail(request, code):
    country = get_object_or_404(Country, code=code.upper(), published=True)
    rule = EntryRule.objects.filter(country=country, nationality=NATIONALITY).prefetch_related("documents").first()
    if rule is None:
        raise Http404
    language = translation.get_language()
    return render(request, "visas/country.html", {
        **_rule_row(rule, language), "notes": rule.notes(language),
        "documents": [d.label(language) for d in rule.documents.all()],
        "health": country.health(language), "advice": country.advice(language),
    })


@customer_required
def new_application(request, rule_id):
    rule = get_object_or_404(services.available_rules(), pk=rule_id)
    bookings = [b for b in visible_bookings(request.user).filter(customer=request.user, status__in=["PENDING", "CONFIRMED"])
                .select_related("outbound__origin", "outbound__destination")
                if b.outbound.destination.country_code == rule.country_id]
    initial = {"first_name": request.user.first_name, "last_name": request.user.last_name}
    form = ApplicationForm(request.POST or None, bookings=bookings, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        booking = next((b for b in bookings if str(b.pk) == data["booking"]), None)
        try:
            app = services.create_application(request.user, rule, first_name=data["first_name"],
                                              last_name=data["last_name"], travel_from=data["travel_from"],
                                              travel_to=data["travel_to"], booking=booking, request=request)
        except services.VisaError as exc:
            form.add_error(None, str(exc))
        else:
            return redirect("visas:application", reference=app.reference)
    language = translation.get_language()
    return render(request, "visas/new.html", {"form": form, "rule": rule, "name": rule.country.name(language)})


@customer_required
def my_applications(request):
    apps = VisaApplication.objects.filter(customer=request.user).select_related("rule__country")
    language = translation.get_language()
    for app in apps:
        app.country_name = app.rule.country.name(language)
    return render(request, "visas/mine.html", {"apps": apps})


def _own(request, reference):
    return get_object_or_404(VisaApplication.objects.select_related("rule__country"), reference=reference,
                             customer=request.user)


@customer_required
def application(request, reference):
    app = _own(request, reference)
    language = translation.get_language()
    sent = {d.required_id: d for d in app.documents.all()}
    documents = [{"req": req, "label": req.label(language), "sent": sent.get(req.pk)} for req in app.rule.documents.all()]
    pay_form = None
    running = None
    if app.status == VisaApplication.Status.PAYMENT:      # an online attempt may have ended meanwhile
        running = online.pending_attempt(app)
        app.refresh_from_db()
    if app.status == VisaApplication.Status.DRAFT and not services.missing_documents(app):
        pay_form = PayVisaForm(request.POST or None, request.FILES or None) if request.method == "POST" else PayVisaForm()
        if request.method == "POST" and pay_form.is_valid():
            data = pay_form.cleaned_data
            try:
                services.accept_conditions(app, request=request)
                if data["method"].is_online:
                    return redirect(online.start_online_payment(app, data["method"], request=request))
                payment_services.declare_visa_payment(app, data["method"], reference=data["reference"],
                                                      proof=data["proof"], request=request)
            except payment_services.PaymentError as exc:
                pay_form.add_error(None, str(exc))
            else:
                messages.success(request, _("Merci ! IBA vérifie votre paiement puis traite votre demande."))
                return redirect("visas:application", reference=app.reference)
    methods = [{"obj": m, "label": m.label(language), "instructions": m.instructions(language), "online": m.is_online}
               for m in PaymentMethod.objects.filter(is_active=True).exclude(kind=PaymentMethod.Kind.CASH)]
    return render(request, "visas/application.html", {
        "a": app, "documents": documents, "missing": services.missing_documents(app),
        "country_name": app.rule.country.name(language), "pay_form": pay_form, "methods": methods,
        "doc_form": DocumentForm(), "running": running,
    })


@customer_required
@require_POST
def upload(request, reference, document_id):
    app = _own(request, reference)
    required = get_object_or_404(RequiredDocument, pk=document_id, rule=app.rule)
    form = DocumentForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            services.upload_document(app, required, form.cleaned_data["file"], request=request)
        except services.VisaError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, _("Document reçu : %(label)s.") % {"label": required.label(translation.get_language())})
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("visas:application", reference=app.reference)


@customer_required
@require_POST
def resubmit(request, reference):
    app = _own(request, reference)
    try:
        services.change_status(app, VisaApplication.Status.SUBMITTED, request=request)
    except services.VisaError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Merci : IBA reprend le traitement de votre demande."))
    return redirect("visas:application", reference=app.reference)


@customer_required
def granted_visa(request, reference):
    app = _own(request, reference)
    if app.status != VisaApplication.Status.GRANTED or not app.visa_file:
        return redirect("visas:application", reference=app.reference)
    ext = app.visa_file.name.rsplit(".", 1)[-1].lower()
    return private_file_response(app.visa_file, download_name=f"visa-{app.reference}.{ext}")
