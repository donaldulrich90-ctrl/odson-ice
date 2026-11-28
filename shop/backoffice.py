"""Back-office de l'équipe ODSON ICE (/gestion/) — réservé au personnel."""
import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import OrderStatusForm, ProApprovalForm, StockMovementForm
from .models import (Customer, Driver, Order, OrderItem, Product, RentalRequest,
                     StockMovement)

ACTIVE = ~Q(status=Order.STATUS_CANCELLED)


def safe_date(value):
    try:
        return parse_date(value or "")
    except ValueError:
        return None


@staff_member_required
def dashboard(request):
    today = timezone.localdate()
    todays = Order.objects.filter(created_at__date=today)
    revenue_today = todays.filter(ACTIVE).aggregate(s=Sum("total"))["s"] or 0
    cashed_today = Order.objects.filter(paid_at__date=today).aggregate(s=Sum("total"))["s"] or 0

    # Ventes des 7 derniers jours (hors annulées)
    days = []
    for i in range(6, -1, -1):
        d = today - datetime.timedelta(days=i)
        total = Order.objects.filter(ACTIVE, created_at__date=d).aggregate(s=Sum("total"))["s"] or 0
        days.append({"date": d, "total": total})
    peak = max((d["total"] for d in days), default=0) or 1
    for d in days:
        d["pct"] = round(d["total"] * 100 / peak)

    top_products = (
        OrderItem.objects.filter(order__created_at__date__gte=today - datetime.timedelta(days=6))
        .exclude(order__status=Order.STATUS_CANCELLED)
        .values("product__name", "product__unit_label")
        .annotate(qty=Sum("quantity"))
        .order_by("-qty")[:5]
    )

    unpaid_credit = (
        Order.objects.filter(ACTIVE, payment_method=Order.PAY_CREDIT, payment_status=Order.PAYMENT_PENDING)
        .aggregate(s=Sum("total"))["s"] or 0
    )

    return render(request, "gestion/dashboard.html", {
        "today": today,
        "orders_today": todays.filter(ACTIVE).count(),
        "revenue_today": revenue_today,
        "cashed_today": cashed_today,
        "counts": dict(Order.objects.values_list("status").annotate(n=Count("id")).order_by()),
        "to_deliver": Order.objects.filter(
            status__in=[Order.STATUS_CONFIRMED, Order.STATUS_DELIVERING]).count(),
        "to_check": Order.objects.filter(ACTIVE, payment_status=Order.PAYMENT_TO_CHECK).count(),
        "new_orders": Order.objects.filter(status=Order.STATUS_NEW).select_related("zone")[:10],
        "low_stock": Product.objects.filter(is_active=True, stock__lt=settings.ODSON["LOW_STOCK"]),
        "pending_pros": Customer.objects.filter(pro_status=Customer.PRO_PENDING).count(),
        "unpaid_credit": unpaid_credit,
        "days": days,
        "top_products": top_products,
        "new_rentals": RentalRequest.objects.filter(status=RentalRequest.STATUS_REQUESTED).count(),
        "active_rentals": RentalRequest.objects.filter(status=RentalRequest.STATUS_ACTIVE).count(),
    })


@staff_member_required
def orders(request):
    qs = Order.objects.select_related("zone", "driver", "customer")
    status = request.GET.get("status", "open")
    if status == "open":
        qs = qs.exclude(status__in=[Order.STATUS_DELIVERED, Order.STATUS_CANCELLED])
    elif status in dict(Order.STATUS_CHOICES):
        qs = qs.filter(status=status)
    payment = request.GET.get("payment")
    if payment in dict(Order.PAYMENT_STATUS_CHOICES):
        qs = qs.filter(payment_status=payment)
    date = safe_date(request.GET.get("date"))
    if date:
        qs = qs.filter(delivery_date=date)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(customer_name__icontains=q) | Q(phone__icontains=q))
    return render(request, "gestion/orders.html", {
        "orders": qs[:200],
        "status": status,
        "payment": payment or "",
        "date": date.isoformat() if date else "",
        "q": q,
        "status_choices": Order.STATUS_CHOICES,
        "payment_choices": Order.PAYMENT_STATUS_CHOICES,
    })


@staff_member_required
def order_manage(request, reference):
    order = get_object_or_404(Order.objects.select_related("zone", "driver", "customer"), reference=reference)
    form = OrderStatusForm(request.POST or None, initial={"status": order.status, "driver": order.driver})
    if request.method == "POST" and form.is_valid():
        order.driver = form.cleaned_data["driver"]
        order.staff_note = request.POST.get("staff_note", order.staff_note)
        order.save(update_fields=["driver", "staff_note", "updated_at"])
        if form.cleaned_data["status"] != order.status:
            order.set_status(form.cleaned_data["status"], user=request.user)
        messages.success(request, f"Commande {order.reference} mise à jour.")
        return redirect("shop:order_manage", reference=order.reference)
    return render(request, "gestion/order_detail.html", {"order": order, "form": form})


@staff_member_required
@require_POST
def order_quick(request, reference):
    """Actions rapides depuis la liste : confirmer, en livraison, livrée, payée, annuler."""
    order = get_object_or_404(Order, reference=reference)
    action = request.POST.get("action")
    if action == "paid":
        order.mark_paid()
    elif action in dict(Order.STATUS_CHOICES):
        order.set_status(action, user=request.user)
    messages.success(request, f"{order.reference} : {order.get_status_display()} · {order.get_payment_status_display()}")
    return redirect(request.POST.get("next") or "shop:orders")


@staff_member_required
def deliveries(request):
    date = safe_date(request.GET.get("date")) or timezone.localdate()
    qs = (
        Order.objects.filter(delivery_date=date, status__in=[Order.STATUS_CONFIRMED, Order.STATUS_DELIVERING])
        .select_related("zone", "driver").prefetch_related("items")
        .order_by("driver__name", "zone__name", "delivery_slot")
    )
    groups = {}
    for order in qs:
        groups.setdefault(order.driver.name if order.driver else "Non assigné", []).append(order)
    return render(request, "gestion/deliveries.html", {
        "groups": groups, "date": date.isoformat(), "drivers": Driver.objects.filter(is_active=True),
    })


@staff_member_required
def stock(request):
    form = StockMovementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        StockMovement.record(data["product"], data["kind"], data["quantity"], user=request.user, note=data["note"])
        messages.success(request, "Mouvement de stock enregistré.")
        return redirect("shop:stock")
    return render(request, "gestion/stock.html", {
        "form": form,
        "products": Product.objects.all(),
        "movements": StockMovement.objects.select_related("product", "created_by", "order")[:50],
        "low": settings.ODSON["LOW_STOCK"],
    })


@staff_member_required
def pros(request):
    pending = Customer.objects.filter(pro_status=Customer.PRO_PENDING).select_related("zone")
    approved = Customer.objects.filter(pro_status=Customer.PRO_APPROVED).select_related("zone")
    for c in approved:
        c.outstanding = c.outstanding_credit()
    return render(request, "gestion/pros.html", {"pending": pending, "approved": approved})


@staff_member_required
@require_POST
def pro_decide(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.POST.get("decision") == "approve":
        form = ProApprovalForm(request.POST, instance=customer)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.pro_status = Customer.PRO_APPROVED
            customer.save()
            messages.success(request, f"{customer} validé comme client pro.")
    elif request.POST.get("decision") == "reject":
        customer.pro_status = Customer.PRO_REJECTED
        customer.save(update_fields=["pro_status"])
        messages.info(request, f"Demande de {customer} refusée.")
    elif request.POST.get("decision") == "credit":
        form = ProApprovalForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, f"Plafond de crédit de {customer} mis à jour.")
    return redirect("shop:pros")


@staff_member_required
def rentals(request):
    qs = RentalRequest.objects.select_related("equipment", "zone", "customer")
    status = request.GET.get("status", "open")
    if status == "open":
        qs = qs.filter(status__in=RentalRequest.OPEN_STATUSES)
    elif status in dict(RentalRequest.STATUS_CHOICES):
        qs = qs.filter(status=status)
    return render(request, "gestion/rentals.html", {
        "requests": qs[:200],
        "status": status,
        "status_choices": RentalRequest.STATUS_CHOICES,
        "counts": dict(RentalRequest.objects.values_list("status").annotate(n=Count("id")).order_by()),
    })


@staff_member_required
@require_POST
def rental_action(request, reference):
    """Actions du suivi de location : valider, remettre, clôturer, annuler, caution."""
    req = get_object_or_404(RentalRequest, reference=reference)
    action = request.POST.get("action")
    status_actions = {
        "approve": RentalRequest.STATUS_APPROVED,
        "activate": RentalRequest.STATUS_ACTIVE,
        "return": RentalRequest.STATUS_RETURNED,
        "cancel": RentalRequest.STATUS_CANCELLED,
    }
    if action in status_actions:
        req.status = status_actions[action]
        if action == "activate":
            req.deposit_paid = True
        if action == "return":
            req.deposit_refunded = True
        req.save()
    elif action == "deposit_paid":
        req.deposit_paid = not req.deposit_paid
        req.save(update_fields=["deposit_paid", "updated_at"])
    elif action == "deposit_refunded":
        req.deposit_refunded = not req.deposit_refunded
        req.save(update_fields=["deposit_refunded", "updated_at"])
    elif action == "note":
        req.staff_note = request.POST.get("staff_note", req.staff_note)
        req.save(update_fields=["staff_note", "updated_at"])
    messages.success(request, f"Location {req.reference} : {req.get_status_display()}")
    return redirect(request.POST.get("next") or "shop:rentals")
