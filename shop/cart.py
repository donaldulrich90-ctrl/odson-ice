"""Panier stocké en session : {product_id (str): quantité}."""
from .models import Product

SESSION_KEY = "odson_cart"


def current_customer(request):
    """Client lié à l'utilisateur connecté (compte pro), sinon None."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return None
    return getattr(user, "customer", None)
MAX_QTY = 500


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.data = self.session.get(SESSION_KEY, {})
        self.customer = current_customer(request)

    def _save(self):
        self.session[SESSION_KEY] = self.data
        self.session.modified = True

    def add(self, product, quantity=1):
        key = str(product.pk)
        self.data[key] = min(self.data.get(key, 0) + int(quantity), MAX_QTY)
        self._save()

    def set(self, product_id, quantity):
        key = str(product_id)
        quantity = int(quantity)
        if quantity <= 0:
            self.data.pop(key, None)
        else:
            self.data[key] = min(quantity, MAX_QTY)
        self._save()

    def clear(self):
        self.data = {}
        self._save()

    def lines(self):
        products = Product.objects.filter(pk__in=self.data.keys(), is_active=True)
        lines = []
        for product in products:
            qty = self.data.get(str(product.pk), 0)
            unit = product.price_for(self.customer)
            available = max(product.stock, 0)
            lines.append({
                "product": product, "quantity": qty, "unit_price": unit, "total": unit * qty,
                "available": available, "reserved": qty > available,
            })
        lines.sort(key=lambda l: (l["product"].position, l["product"].name))
        return lines

    def has_reservation(self):
        """True si au moins un article dépasse le stock disponible (→ réservation)."""
        return any(l["reserved"] for l in self.lines())

    @property
    def count(self):
        return sum(self.data.values())

    def subtotal(self):
        return sum(l["total"] for l in self.lines())

    def weight(self):
        """Poids total du panier en kg (float), pour la livraison offerte dès 50 kg."""
        return float(sum((l["product"].weight_kg or 0) * l["quantity"] for l in self.lines()))

    def __bool__(self):
        return bool(self.data)
