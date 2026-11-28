from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static as static_url
from django.views.decorators.http import require_POST

from .cart import Cart, current_customer
from .notifications import notify_new_order, notify_new_rental
from .forms import (CheckoutForm, LoginForm, MomoReferenceForm, ProSignupForm,
                    RentalRequestForm, TrackForm)
from .models import (Customer, Order, OrderItem, Product, PromoVideo, RentalEquipment,
                     RentalRequest, Zone, normalize_phone)

SESSION_ORDERS = "odson_my_orders"


def _remember_order(request, order):
    refs = request.session.get(SESSION_ORDERS, [])
    if order.reference not in refs:
        refs.append(order.reference)
    request.session[SESSION_ORDERS] = refs[-20:]


def _can_view_order(request, order):
    if request.user.is_staff:
        return True
    if order.reference in request.session.get(SESSION_ORDERS, []):
        return True
    customer = current_customer(request)
    return customer is not None and order.customer_id == customer.pk


def home(request):
    customer = current_customer(request)
    products = list(Product.objects.filter(is_active=True))
    for p in products:
        p.display_price = p.price_for(customer)
    return render(request, "shop/home.html", {
        "products": products,
        "has_examples": any(p.is_example for p in products),
        "customer": customer,
        "zones": Zone.objects.filter(is_active=True),
        "promo_videos": PromoVideo.objects.filter(is_active=True),
    })


@require_POST
def cart_add(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    try:
        qty = max(1, int(request.POST.get("quantity", 1)))
    except ValueError:
        qty = 1
    Cart(request).add(product, qty)
    messages.success(request, f"{qty} × {product.name} ajouté au panier.")
    return redirect(request.POST.get("next") or "shop:cart")


@require_POST
def cart_update(request):
    cart = Cart(request)
    for key, value in request.POST.items():
        if key.startswith("qty_"):
            try:
                cart.set(int(key[4:]), int(value or 0))
            except ValueError:
                continue
    if "checkout" in request.POST:
        return redirect("shop:checkout")
    messages.info(request, "Panier mis à jour.")
    return redirect("shop:cart")


def cart_view(request):
    cart = Cart(request)
    lines = cart.lines()
    return render(request, "shop/cart.html", {
        "lines": lines, "subtotal": cart.subtotal(),
        "reservation": any(l["reserved"] for l in lines),
    })


def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, "Votre panier est vide.")
        return redirect("shop:home")
    customer = current_customer(request)
    subtotal = sum(l["total"] for l in lines)
    weight = cart.weight()
    reservation = any(l["reserved"] for l in lines)

    initial = {}
    if customer:
        initial = {"customer_name": customer.business_name or customer.name, "phone": customer.phone,
                   "zone": customer.zone_id, "address": customer.address}

    form = CheckoutForm(request.POST or None, customer=customer, total=subtotal, weight=weight, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            if customer is None:
                customer, created = Customer.objects.get_or_create(
                    phone=data["phone"],
                    defaults={"name": data["customer_name"], "zone": data["zone"], "address": data["address"]},
                )
                if not created:
                    customer.zone = data["zone"]
                    customer.address = data["address"]
                    customer.save(update_fields=["zone", "address"])
            order = Order.objects.create(
                customer=customer,
                customer_name=data["customer_name"],
                phone=data["phone"],
                zone=data["zone"],
                address=data["address"],
                delivery_date=data["delivery_date"],
                delivery_slot=data["delivery_slot"],
                payment_method=data["payment_method"],
                note=data["note"],
                delivery_fee=data["zone"].fee_for(weight),
                is_reservation=reservation,
            )
            for line in lines:
                OrderItem.objects.create(
                    order=order, product=line["product"], quantity=line["quantity"],
                    unit_price=line["unit_price"],
                    product_name=f'{line["product"].name} — {line["product"].unit_label}',
                )
            order.recompute_totals()
            order.save()
        cart.clear()
        _remember_order(request, order)
        notify_new_order(order)
        return redirect("shop:order_done", reference=order.reference)

    zones = list(Zone.objects.filter(is_active=True).values("id", "delivery_fee"))
    free_kg = settings.ODSON["FREE_DELIVERY_KG"]
    return render(request, "shop/checkout.html", {
        "form": form, "lines": lines, "subtotal": subtotal, "zones": zones, "customer": customer,
        "weight": weight, "free_kg": free_kg, "free_reached": weight >= free_kg,
        "reservation": reservation,
    })


def order_done(request, reference):
    order = get_object_or_404(Order, reference=reference)
    if not _can_view_order(request, order):
        raise Http404
    return render(request, "shop/order_done.html", {
        "order": order, "momo_form": MomoReferenceForm(), "first_time": True,
    })


@require_POST
def order_momo(request, reference):
    order = get_object_or_404(Order, reference=reference)
    if not _can_view_order(request, order):
        raise Http404
    form = MomoReferenceForm(request.POST)
    if form.is_valid() and order.is_mobile_money and order.payment_status != Order.PAYMENT_PAID:
        order.momo_reference = form.cleaned_data["momo_reference"].strip()
        order.payment_status = Order.PAYMENT_TO_CHECK
        order.save(update_fields=["momo_reference", "payment_status", "updated_at"])
        messages.success(request, "Merci ! Référence reçue, nous vérifions votre paiement.")
    else:
        messages.error(request, "Référence invalide.")
    return redirect("shop:order_detail", reference=order.reference)


def order_detail(request, reference):
    order = get_object_or_404(Order, reference=reference)
    if not _can_view_order(request, order):
        raise Http404
    return render(request, "shop/order_done.html", {
        "order": order, "momo_form": MomoReferenceForm(), "first_time": False,
    })


def track(request):
    form = TrackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        order = Order.objects.filter(
            reference=form.cleaned_data["reference"], phone=form.cleaned_data["phone"]
        ).first()
        if order:
            _remember_order(request, order)
            return redirect("shop:order_detail", reference=order.reference)
        form.add_error(None, "Aucune commande ne correspond à cette référence et ce numéro.")
    return render(request, "shop/track.html", {"form": form})


def invoice(request, reference):
    order = get_object_or_404(Order.objects.select_related("customer", "zone"), reference=reference)
    if not _can_view_order(request, order):
        raise Http404
    return render(request, "shop/invoice.html", {"order": order})


# ---------- Location de matériel ----------

def rentals(request):
    equipments = RentalEquipment.objects.filter(is_active=True)
    freezers = [e for e in equipments if e.kind == RentalEquipment.KIND_FREEZER]
    coolers = [e for e in equipments if e.kind == RentalEquipment.KIND_COOLER]
    return render(request, "shop/rentals.html", {
        "freezers": freezers, "coolers": coolers, "has_any": bool(equipments),
    })


def rental_request(request, slug):
    equipment = get_object_or_404(RentalEquipment, slug=slug, is_active=True)
    customer = current_customer(request)
    initial = {}
    if customer:
        initial = {"customer_name": customer.business_name or customer.name, "phone": customer.phone,
                   "business_name": customer.business_name, "zone": customer.zone_id, "address": customer.address}
    form = RentalRequestForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            if customer is None:
                customer, _ = Customer.objects.get_or_create(
                    phone=data["phone"],
                    defaults={"name": data["customer_name"], "zone": data["zone"], "address": data["address"]},
                )
            req = RentalRequest.objects.create(
                equipment=equipment, customer=customer,
                customer_name=data["customer_name"], phone=data["phone"],
                business_name=data["business_name"], zone=data["zone"],
                address=data["address"], start_date=data["start_date"], note=data["note"],
            )
        notify_new_rental(req)
        messages.success(request, "Votre demande de location est enregistrée. Nous vous rappelons pour organiser la remise.")
        return redirect("shop:rental_done", reference=req.reference)
    return render(request, "shop/rental_request.html", {"equipment": equipment, "form": form})


def rental_done(request, reference):
    req = get_object_or_404(RentalRequest.objects.select_related("equipment", "zone"), reference=reference)
    return render(request, "shop/rental_done.html", {"req": req})


# ---------- Comptes pros ----------

def pro_signup(request):
    if request.user.is_authenticated:
        return redirect("shop:pro_space")
    form = ProSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                username=data["phone"], password=data["password1"], first_name=data["name"][:150],
            )
            customer, _ = Customer.objects.get_or_create(phone=data["phone"], defaults={"name": data["name"]})
            customer.name = data["name"]
            customer.business_name = data["business_name"]
            customer.zone = data["zone"]
            customer.address = data["address"]
            customer.kind = Customer.KIND_PRO
            customer.pro_status = Customer.PRO_PENDING
            customer.user = user
            customer.save()
        login(request, user)
        messages.success(request, "Compte créé ! Nous validons votre compte pro très vite.")
        return redirect("shop:pro_space")
    return render(request, "shop/pro_signup.html", {"form": form})


def login_view(request):
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        raw, password = form.cleaned_data["phone"], form.cleaned_data["password"]
        # Les pros se connectent avec leur numéro ; l'équipe peut utiliser son identifiant.
        user = authenticate(request, username=normalize_phone(raw), password=password) \
            or authenticate(request, username=raw, password=password)
        if user is None:
            form.add_error(None, "Numéro ou mot de passe incorrect.")
        else:
            login(request, user)
            nxt = request.GET.get("next")
            if nxt and nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect("shop:dashboard" if user.is_staff else "shop:pro_space")
    return render(request, "registration/login.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("shop:home")


# ---------- Application installable (PWA) ----------

def manifest(request):
    data = {
        "name": settings.ODSON["NAME"],
        "short_name": settings.ODSON["NAME"],
        "description": f'{settings.ODSON["NAME"]} — {settings.ODSON["SLOGAN"]}',
        "lang": "fr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#ffffff",
        "theme_color": "#0a2d6e",
        "icons": [
            {"src": static_url("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static_url("img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static_url("img/icon-512-maskable.png"), "sizes": "512x512",
             "type": "image/png", "purpose": "maskable"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


SERVICE_WORKER = """
const CACHE = 'odson-ice-v1';
const CORE = ['/static/css/style.css', '/static/img/logo.png', '/static/img/icon-192.png'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(
    ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))
  )).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  e.respondWith(
    fetch(req).then((res) => {
      if (req.url.includes('/static/')) {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy));
      }
      return res;
    }).catch(() => caches.match(req))
  );
});
"""


def service_worker(request):
    resp = HttpResponse(SERVICE_WORKER, content_type="application/javascript")
    resp["Service-Worker-Allowed"] = "/"
    resp["Cache-Control"] = "no-cache"
    return resp


# ---------- Comptes pros ----------


@login_required
def pro_space(request):
    customer = current_customer(request)
    if customer is None:
        if request.user.is_staff:
            return redirect("shop:dashboard")
        raise Http404
    orders = customer.orders.prefetch_related("items")[:50]
    return render(request, "shop/pro_space.html", {
        "customer": customer, "orders": orders,
        "outstanding": customer.outstanding_credit(),
        "available": customer.available_credit(),
    })
