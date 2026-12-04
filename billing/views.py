import hmac

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from accounts.models import CompanyMember
from accounts.services import active_membership
from core.permissions import customer_required, public

from . import credit, services
from .models import Invoice


def _managed_company(user):
    """The company whose invoices `user` may see: only an active MANAGER of an active company."""
    membership = active_membership(user)
    if membership is None or membership.role != CompanyMember.Role.MANAGER:
        raise PermissionDenied
    return membership.company


@customer_required
def invoices(request):
    company = _managed_company(request.user)
    rows = list(Invoice.objects.filter(company=company).order_by("-issued_on", "-number"))
    return render(request, "billing/invoices.html", {
        "company": company, "invoices": rows, "balance": credit.open_balance(company),
        "available": credit.available_credit(company),
    })


@customer_required
def invoice(request, number):
    company = _managed_company(request.user)
    inv = get_object_or_404(Invoice.objects.select_related("company"), number=number, company=company)
    return render(request, "billing/invoice.html", {
        "i": inv, "lines": inv.lines.select_related("booking"),
        "payments": inv.payments.filter(status="CONFIRMED").select_related("method"),
    })


@public   # protected by the CRON_SECRET shared with the scheduler (Vercel Cron sends it as a Bearer token)
# Daily jobs: invoices (billing) and deletion of old passport / visa scans (travel).
@require_GET
def cron_daily(request):
    secret = getattr(settings, "CRON_SECRET", "")
    sent = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(sent.encode(), f"Bearer {secret}".encode()):
        raise Http404
    from travel.services import purge_old_scans
    result = services.run_daily()
    result["scans_purged"] = purge_old_scans()
    from payments.online import reconcile_pending
    result["online_payments_checked"] = reconcile_pending()
    return JsonResponse(result)
