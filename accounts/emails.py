"""E-mails of the account flows, written in the customer's language."""
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .tokens import make_confirmation_token


def _send(request, user_or_email, template, context, language=None):
    email = getattr(user_or_email, "email", user_or_email)
    language = language or translation.get_language() or settings.LANGUAGE_CODE
    with translation.override(language):
        ctx = {"site_url": request.build_absolute_uri("/").rstrip("/"), **context}
        subject = render_to_string(f"accounts/emails/{template}_subject.txt", ctx).strip()
        body = render_to_string(f"accounts/emails/{template}_body.txt", ctx)
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [email])


def _language_of(user):
    profile = getattr(user, "profile", None)
    return getattr(profile, "preferred_language", None)


def send_confirmation(request, user):
    link = request.build_absolute_uri(reverse("accounts:confirm_email", args=[make_confirmation_token(user)]))
    _send(request, user, "confirm", {"user": user, "link": link}, _language_of(user))


def send_already_registered(request, user):
    """Someone signed up with an address that already has an account: tell its owner, not the visitor."""
    _send(request, user, "already_registered", {
        "user": user,
        "login_link": request.build_absolute_uri(reverse("accounts:login")),
        "reset_link": request.build_absolute_uri(reverse("accounts:password_reset")),
    }, _language_of(user))


def set_password_link(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return request.build_absolute_uri(reverse("accounts:password_reset_confirm", args=[uid, token]))


def send_invitation(request, user, company=None):
    """Account created by IBA staff: the customer chooses a password through this link (valid 3 days)."""
    _send(request, user, "invitation", {"user": user, "company": company, "link": set_password_link(request, user)},
          _language_of(user))
