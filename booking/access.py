"""Who may open a booking page: the browser that booked or checked PNR + surname, or the owning account."""
from accounts.services import visible_bookings

SESSION_KEY = "bk_pnrs"


def verified_pnrs(request):
    return request.session.get(SESSION_KEY, [])


def remember(request, pnr):
    pnrs = verified_pnrs(request)
    if pnr not in pnrs:
        request.session[SESSION_KEY] = pnrs + [pnr]


def can_open(request, booking):
    return booking.pnr in verified_pnrs(request) or visible_bookings(request.user).filter(pk=booking.pk).exists()
