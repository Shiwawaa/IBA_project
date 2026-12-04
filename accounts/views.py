from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from core import audit, ratelimit
from core.permissions import customer_required, public

from . import emails, services
from .forms import ClaimBookingForm, CustomerAuthenticationForm, EmailOnlyForm, ProfileForm, SignUpForm
from .models import CustomerProfile, User
from .tokens import read_confirmation_token


def too_many():
    return _("Trop de tentatives depuis votre connexion. Réessayez dans une heure.")


# --------------------------------------------------------------- login --
class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = CustomerAuthenticationForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        return str(reverse_lazy("accounts:dashboard"))

    def form_valid(self, form):
        """Show the site in the customer's language from now on."""
        response = super().form_valid(form)
        profile = getattr(form.get_user(), "profile", None)
        if profile:
            translation.activate(profile.preferred_language)
            _set_language(response, profile.preferred_language)
        return response


login_view = public(LoginView.as_view())
logout_view = public(auth_views.LogoutView.as_view(next_page="website:home"))


# ------------------------------------------------------------- sign-up --
@public
def signup(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not ratelimit.allow(request, "signup"):
            form.add_error(None, too_many())
            return render(request, "accounts/signup.html", {"form": form}, status=429)
        data = form.cleaned_data
        existing = User.objects.filter(email=data["email"]).first()
        if existing:
            # Same answer as a new sign-up: the visitor must not learn that the address has an account.
            emails.send_already_registered(request, existing)
        else:
            try:
                with transaction.atomic():
                    user = User.objects.create_user(data["email"], password=data["password1"],
                                                    first_name=data["first_name"], last_name=data["last_name"])
                    CustomerProfile.objects.create(
                        user=user, phone=data["phone"],
                        preferred_language="en" if translation.get_language() == "en" else "fr")
                    audit.record("user.signed_up", user, actor=user, request=request)
            except IntegrityError:      # the same address submitted twice at the same moment
                pass
            else:
                emails.send_confirmation(request, user)
        return redirect("accounts:signup_done")
    return render(request, "accounts/signup.html", {"form": form})


@public
def signup_done(request):
    return render(request, "accounts/signup_done.html")


@public
def confirm_email(request, token):
    found = read_confirmation_token(token)
    user = None
    if found:
        user = User.objects.filter(pk=found[0], email=found[1], is_active=True).first()
    if user is None:
        return render(request, "accounts/confirm_invalid.html", status=400)
    if user.email_verified_at is None:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
        audit.record("user.email_confirmed", user, actor=user, request=request)
    messages.success(request, _("Votre adresse e-mail est confirmée. Vous pouvez vous connecter."))
    return redirect("accounts:login")


@public
def resend_confirmation(request):
    form = EmailOnlyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not ratelimit.allow(request, "resend_confirmation"):
            form.add_error(None, too_many())
            return render(request, "accounts/resend_confirmation.html", {"form": form}, status=429)
        user = User.objects.filter(email=form.cleaned_data["email"], is_active=True,
                                   email_verified_at__isnull=True).first()
        if user:
            emails.send_confirmation(request, user)
        return redirect("accounts:signup_done")
    return render(request, "accounts/resend_confirmation.html", {"form": form})


# ---------------------------------------------- forgotten password ------
class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/emails/password_reset_body.txt"
    subject_template_name = "accounts/emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def form_valid(self, form):
        if not ratelimit.allow(self.request, "password_reset"):
            form.add_error(None, too_many())
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().form_valid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    """Also used by invitations. Choosing a password through the e-mailed link proves the address."""

    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        if user.email_verified_at is None:
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified_at"])
        audit.record("user.password_set", user, actor=user, request=self.request)
        return response


password_reset = public(PasswordResetView.as_view())
password_reset_done = public(
    auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"))
password_reset_confirm = public(PasswordResetConfirmView.as_view())
password_reset_complete = public(
    auth_views.PasswordResetCompleteView.as_view(template_name="accounts/password_reset_complete.html"))


# -------------------------------------------------------------- my space --
def _bookings(user):
    return (services.visible_bookings(user)
            .select_related("outbound__origin", "outbound__destination", "inbound", "customer")
            .order_by("-created_at"))


@customer_required
def dashboard(request):
    return render(request, "accounts/dashboard.html", {
        "recent": _bookings(request.user)[:5],
        "membership": services.active_membership(request.user),
    })


@customer_required
def my_bookings(request):
    page = Paginator(_bookings(request.user), 20).get_page(request.GET.get("page"))
    return render(request, "accounts/bookings.html", {
        "page": page, "membership": services.active_membership(request.user)})


def _set_language(response, language):
    response.set_cookie(settings.LANGUAGE_COOKIE_NAME, language, max_age=365 * 24 * 3600,
                        samesite="Lax", secure=settings.SESSION_COOKIE_SECURE)
    return response


@customer_required
def profile(request):
    user, prof = request.user, services.get_profile(request.user)
    initial = {"first_name": user.first_name, "last_name": user.last_name, "phone": prof.phone,
               "preferred_language": prof.preferred_language}
    form = ProfileForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user.first_name, user.last_name = data["first_name"], data["last_name"]
            user.save(update_fields=["first_name", "last_name"])
            prof.phone, prof.preferred_language = data["phone"], data["preferred_language"]
            prof.save(update_fields=["phone", "preferred_language"])
            changed = {k: v for k, v in data.items() if initial.get(k) != v}
            if changed:
                audit.record("user.profile_updated", user, request=request,
                             before={k: initial[k] for k in changed}, after=changed)
        translation.activate(data["preferred_language"])
        messages.success(request, _("Votre profil est enregistré."))
        return _set_language(redirect("accounts:profile"), data["preferred_language"])
    return render(request, "accounts/profile.html", {"form": form})


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        audit.record("user.password_changed", self.request.user, request=self.request)
        messages.success(self.request, _("Votre mot de passe est modifié."))
        return response


password_change = customer_required(PasswordChangeView.as_view())


@customer_required
def claim_booking(request):
    """Attach a booking made without an account: PNR + a passenger's surname, like "manage my booking"."""
    from booking.services import find_booking
    form = ClaimBookingForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not ratelimit.allow(request, "claim_booking", limit=10):
            form.add_error(None, too_many())
            return render(request, "accounts/claim_booking.html", {"form": form}, status=429)
        booking = find_booking(form.cleaned_data["pnr"], form.cleaned_data["last_name"])
        # A booking already in someone else's account is answered like an unknown one.
        if booking is None or (booking.customer_id and booking.customer_id != request.user.pk):
            form.add_error(None, _("Aucune réservation ne correspond à ces informations."))
        else:
            if booking.customer_id is None:
                booking.customer = request.user
                booking.save(update_fields=["customer"])
                audit.record("booking.claimed", booking, request=request)
            messages.success(request, _("La réservation %(pnr)s est dans votre compte.") % {"pnr": booking.pnr})
            return redirect("accounts:dashboard")
    return render(request, "accounts/claim_booking.html", {"form": form})
