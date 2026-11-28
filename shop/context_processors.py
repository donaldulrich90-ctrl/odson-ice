from datetime import date, datetime

from django.conf import settings
from django.utils import timezone

from .cart import Cart


def _parse_time(value):
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def _delivery_hint():
    """Phrase d'aide selon l'heure : « commandez avant X pour être livré avant Y »."""
    cutoffs = settings.ODSON.get("ORDER_CUTOFFS", [])
    if not cutoffs:
        return ""
    now = timezone.localtime().time()
    for c in cutoffs:
        before = _parse_time(c.get("before"))
        if before and now <= before:
            return f"Commandez avant {c['before'].replace(':', 'h')} pour être livré avant {c['delivered'].replace(':', 'h')}."
    first = cutoffs[0]
    return f"Les commandes passées maintenant seront livrées demain avant {first['delivered'].replace(':', 'h')}."


def shop_context(request):
    odson = settings.ODSON
    ctx = {"odson": odson, "cart_count": Cart(request).count, "delivery_hint": _delivery_hint()}

    # Promotion : active tant que la date de fin n'est pas dépassée.
    promo_end = None
    raw_end = odson.get("PROMO_END")
    if raw_end:
        try:
            promo_end = date.fromisoformat(raw_end)
        except ValueError:
            promo_end = None
    ctx["promo_end_date"] = promo_end
    ctx["promo_active"] = bool(promo_end and timezone.localdate() <= promo_end)

    if request.path.startswith("/gestion/") and request.user.is_authenticated and request.user.is_staff:
        from .models import Customer, Order, RentalRequest

        ctx["nav_new_orders"] = Order.objects.filter(status=Order.STATUS_NEW).count()
        ctx["nav_pending_pros"] = Customer.objects.filter(pro_status=Customer.PRO_PENDING).count()
        ctx["nav_new_rentals"] = RentalRequest.objects.filter(status=RentalRequest.STATUS_REQUESTED).count()
    return ctx
