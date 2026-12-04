"""Travel notebook checks: pure functions on dates, so every rule is easy to test and to read.

Each check is green (ok), red (error: must be fixed before travelling) or blue (info: to read and accept).
The notebook is complete when nothing is red and the practical information has been read.
(Messages stay on one line each: the translation script only reads single-line strings.)
"""
from dataclasses import dataclass
from datetime import date

from django.utils.translation import gettext as _

OK, ERROR, INFO = "ok", "error", "info"


@dataclass(frozen=True)
class Trip:
    arrival: date              # arrival in the destination country
    leave: date | None         # departure from it (None for a one-way ticket)
    back: date | None          # arrival home (None for a one-way ticket)

    @property
    def last_day(self):
        return self.back or self.leave or self.arrival


@dataclass(frozen=True)
class Check:
    key: str
    level: str
    message: str


def _d(day):
    return day.strftime("%d/%m/%Y")


def add_months(day, months):
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    for last in (31, 30, 29, 28):
        try:
            return date(year, month, min(day.day, last))
        except ValueError:
            continue
    raise ValueError(day)


def passport_check(trip, expires_on, months):
    if expires_on is None:
        return Check("passport", ERROR, _("Indiquez la date d'expiration de votre passeport."))
    needed = add_months(trip.last_day, months)
    if expires_on < needed:
        return Check("passport", ERROR, _("Votre passeport expire le %(expiry)s : il doit être valable au moins %(months)s mois après votre retour, soit jusqu'au %(needed)s. Renouvelez-le avant de partir.")
                     % {"expiry": _d(expires_on), "months": months, "needed": _d(needed)})
    return Check("passport", OK, _("Passeport valable jusqu'au %(expiry)s.") % {"expiry": _d(expires_on)})


def visa_checks(trip, rule, nationality, valid_from=None, valid_until=None):
    """`rule`: the EntryRule for this nationality in a PUBLISHED country, or None if IBA has none."""
    if rule is None:
        return [Check("visa", ERROR, _("IBA n'a pas encore vérifié les conditions d'entrée pour un passeport %(nationality)s dans ce pays : contactez-nous avant de voyager.")
                      % {"nationality": nationality})]
    checks = []
    regime = rule.regime
    leave = trip.leave or trip.arrival
    if regime == "VISA_FREE":
        checks.append(Check("visa", OK, _("Pas de visa nécessaire pour votre passeport.")))
    elif regime == "ON_ARRIVAL":
        checks.append(Check("visa", OK, _("Visa délivré à l'arrivée : prévoyez les documents et les frais demandés.")))
    elif valid_from is None or valid_until is None:
        checks.append(Check("visa", ERROR, _("Un visa est obligatoire : indiquez ses dates de validité, ou demandez-le avec IBA.")))
    elif valid_from > trip.arrival:
        checks.append(Check("visa", ERROR, _("Votre visa commence le %(start)s mais vous arrivez le %(arrival)s : vous seriez refusé à l'embarquement.")
                            % {"start": _d(valid_from), "arrival": _d(trip.arrival)}))
    elif valid_until < leave:
        checks.append(Check("visa", ERROR, _("Votre visa expire le %(end)s mais vous repartez le %(leave)s.")
                            % {"end": _d(valid_until), "leave": _d(leave)}))
    else:
        checks.append(Check("visa", OK, _("Visa valable du %(start)s au %(end)s : il couvre votre séjour.")
                            % {"start": _d(valid_from), "end": _d(valid_until)}))
    if rule.max_stay_days and trip.leave and (trip.leave - trip.arrival).days > rule.max_stay_days:
        checks.append(Check("stay", ERROR, _("Votre séjour dure %(days)s jours : le maximum autorisé est de %(max)s jours.")
                            % {"days": (trip.leave - trip.arrival).days, "max": rule.max_stay_days}))
    return checks


def vaccine_check(required, vaccinated):
    if not required:
        return None
    if vaccinated:
        return Check("vaccine", OK, _("Vaccin contre la fièvre jaune : confirmé (emportez votre carnet jaune)."))
    return Check("vaccine", ERROR, _("Le vaccin contre la fièvre jaune est exigé : confirmez-le (carnet de vaccination international)."))


def evaluate(trip, country, rule, docs):
    """All checks for one passenger. `docs`: TravelDocuments (or any object with the same fields)."""
    if not country.published:
        return [Check("country", ERROR, _("Les conditions d'entrée de ce pays n'ont pas encore été vérifiées par IBA : contactez-nous avant de voyager."))]
    checks = [passport_check(trip, docs.passport_expires_on, country.passport_validity_months)]
    checks += visa_checks(trip, rule, docs.nationality, docs.visa_valid_from, docs.visa_valid_until)
    vaccine = vaccine_check(country.yellow_fever_required, docs.yellow_fever_vaccinated)
    if vaccine:
        checks.append(vaccine)
    if docs.advice_read_at:
        checks.append(Check("advice", OK, _("Informations pratiques lues.")))
    else:
        checks.append(Check("advice", INFO, _("Lisez les informations pratiques (monnaie, santé, conseils), puis cliquez sur « J'ai lu ces informations ».")))
    return checks


def is_complete(checks):
    return all(c.level == OK for c in checks)
