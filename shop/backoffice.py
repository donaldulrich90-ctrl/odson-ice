"""Back-office de l'équipe ODSON ICE (/gestion/) — réservé au personnel."""
import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, ExpressionWrapper, F, IntegerField, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

import io

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import Http404, HttpResponse

from .forms import (ExpenseForm, OrderStatusForm, ProApprovalForm, ProductForm,
                    PromoVideoForm, StaffAccountForm, StaffMemberForm, StockMovementForm)
from .notifications import notify_reservation_confirmed
from .models import (Customer, Driver, Expense, Order, OrderItem, Product, PromoVideo,
                     RentalPayment, RentalRequest, StockMovement)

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
        "reservations": Order.objects.filter(is_reservation=True, status=Order.STATUS_NEW).count(),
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
    reservation = request.GET.get("reservation") == "1"
    if reservation:
        qs = qs.filter(is_reservation=True)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(customer_name__icontains=q) | Q(phone__icontains=q))
    return render(request, "gestion/orders.html", {
        "orders": qs[:200],
        "status": status,
        "payment": payment or "",
        "date": date.isoformat() if date else "",
        "q": q,
        "reservation": reservation,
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
    elif action == "confirm_resa":
        order.set_status(Order.STATUS_CONFIRMED, user=request.user)
        notify_reservation_confirmed(order)
        messages.success(request, f"Réservation {order.reference} confirmée. Le client est prévenu (si WhatsApp configuré).")
        return redirect(request.POST.get("next") or "shop:orders")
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
    form = StaffAccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                username=data["phone"], password=data["password"], first_name=data["name"][:150])
            customer, _ = Customer.objects.get_or_create(phone=data["phone"], defaults={"name": data["name"]})
            customer.name = data["name"]
            customer.business_name = data["business_name"]
            customer.kind = data["kind"]
            customer.zone = data["zone"]
            customer.address = data["address"]
            customer.pro_status = Customer.PRO_APPROVED
            customer.credit_limit = data["credit_limit"]
            customer.user = user
            customer.save()
        messages.success(request, f"Compte {customer.get_kind_display().lower()} créé pour {customer.business_name}.")
        return redirect("shop:pros")

    pending = Customer.objects.filter(pro_status=Customer.PRO_PENDING).select_related("zone")
    approved = Customer.objects.filter(pro_status=Customer.PRO_APPROVED).select_related("zone")
    for c in approved:
        c.outstanding = c.outstanding_credit()
    return render(request, "gestion/pros.html", {
        "pending": pending, "approved": approved, "account_form": form,
    })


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
    elif action == "pay":
        amount = _to_int(request.POST.get("amount")) or req.equipment.rental_price
        if amount:
            RentalPayment.objects.create(rental=req, amount=amount, created_by=request.user,
                                         note=request.POST.get("note", ""))
            messages.success(request, f"Encaissement de {amount} FCFA enregistré pour {req.reference}.")
        return redirect(request.POST.get("next") or "shop:rentals")
    messages.success(request, f"Location {req.reference} : {req.get_status_display()}")
    return redirect(request.POST.get("next") or "shop:rentals")


# ---------- Comptabilité & rentabilité ----------

LINE_CA = ExpressionWrapper(F("unit_price") * F("quantity"), output_field=IntegerField())


def _period_range(granularity, anchor):
    """Renvoie (début, fin, libellé) pour jour / semaine / mois autour d'anchor."""
    if granularity == "day":
        return anchor, anchor, anchor.strftime("%d/%m/%Y")
    if granularity == "week":
        start = anchor - datetime.timedelta(days=anchor.weekday())
        end = start + datetime.timedelta(days=6)
        return start, end, f"Semaine du {start.strftime('%d/%m')} au {end.strftime('%d/%m/%Y')}"
    # mois
    start = anchor.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1) - datetime.timedelta(days=1)
    else:
        end = start.replace(month=start.month + 1) - datetime.timedelta(days=1)
    return start, end, start.strftime("%B %Y")


def _prev_anchor(granularity, anchor):
    if granularity == "day":
        return anchor - datetime.timedelta(days=1)
    if granularity == "week":
        return anchor - datetime.timedelta(days=7)
    first = anchor.replace(day=1)
    return first - datetime.timedelta(days=1)  # dernier jour du mois précédent


def _pnl(start, end, with_products=False):
    """Compte de résultat simplifié sur une période [start, end]."""
    orders = Order.objects.filter(created_at__date__range=(start, end)).exclude(status=Order.STATUS_CANCELLED)
    rows = (OrderItem.objects.filter(order__in=orders)
            .values("product_id", "product__name", "product__unit_label",
                    "product__price", "product__cost_price")
            .annotate(qty=Sum("quantity"), ca=Sum(LINE_CA))
            .order_by("-ca"))
    product_rows, ca_products, cogs, cost_missing = [], 0, 0, False
    for r in rows:
        qty = r["qty"] or 0
        ca = r["ca"] or 0
        unit_cost = r["product__cost_price"] or 0
        cost = qty * unit_cost
        if unit_cost == 0 and qty:
            cost_missing = True
        ca_products += ca
        cogs += cost
        if with_products:
            product_rows.append({
                "name": r["product__name"], "unit_label": r["product__unit_label"],
                "qty": qty, "price": r["product__price"], "cost_price": unit_cost,
                "unit_margin": (r["product__price"] or 0) - unit_cost,
                "ca": ca, "cost": cost, "margin": ca - cost,
                "margin_pct": round((ca - cost) * 100 / ca) if ca else 0,
            })
    delivery = orders.aggregate(s=Sum("delivery_fee"))["s"] or 0
    rental_rev = (RentalPayment.objects.filter(date__range=(start, end))
                  .aggregate(s=Sum("amount"))["s"] or 0)
    ca_total = ca_products + delivery + rental_rev
    gross = ca_total - cogs

    charges_qs = (Expense.objects.filter(date__range=(start, end))
                  .values("category").annotate(total=Sum("amount")))
    labels = dict(Expense.CATEGORY_CHOICES)
    charges = sorted(
        [{"label": labels.get(c["category"], c["category"]), "total": c["total"]} for c in charges_qs],
        key=lambda x: -x["total"])
    charges_total = sum(c["total"] for c in charges)
    net = gross - charges_total

    return {
        "orders_count": orders.count(),
        "ca_products": ca_products, "delivery": delivery, "rental_rev": rental_rev,
        "ca_total": ca_total,
        "cogs": cogs, "gross": gross, "charges": charges, "charges_total": charges_total,
        "net": net,
        "gross_pct": round(gross * 100 / ca_total) if ca_total else 0,
        "net_pct": round(net * 100 / ca_total) if ca_total else 0,
        "product_rows": product_rows, "cost_missing": cost_missing,
    }


def _accounting_params(request):
    granularity = request.GET.get("p", "month")
    if granularity not in {"day", "week", "month"}:
        granularity = "month"
    anchor = safe_date(request.GET.get("date")) or timezone.localdate()
    start, end, label = _period_range(granularity, anchor)
    return granularity, anchor, start, end, label


@staff_member_required
def accounting(request):
    granularity, anchor, start, end, label = _accounting_params(request)
    current = _pnl(start, end, with_products=True)

    # Évolution : les dernières périodes (7 jours, 6 semaines ou 6 mois).
    span = 7 if granularity == "day" else 6
    series, a = [], anchor
    for _ in range(span):
        s, e, lbl = _period_range(granularity, a)
        p = _pnl(s, e)
        short = s.strftime("%d/%m") if granularity != "month" else s.strftime("%b")
        series.append({"label": short, "ca": p["ca_total"], "charges": p["charges_total"], "net": p["net"]})
        a = _prev_anchor(granularity, a)
    series.reverse()
    peak = max([abs(x["ca"]) for x in series] + [1])
    for x in series:
        x["pct"] = round(abs(x["ca"]) * 100 / peak)

    return render(request, "gestion/accounting.html", {
        "granularity": granularity, "period_label": label,
        "date": anchor.isoformat(), "pnl": current, "series": series,
    })


def _money(n):
    return f"{n:,}".replace(",", " ") + " FCFA"


def _missing_dep(pkg, kind):
    return HttpResponse(
        f"L'export {kind} nécessite le paquet Python « {pkg} ».\n"
        f"Installez-le puis réessayez :  pip install {pkg}",
        status=503, content_type="text/plain; charset=utf-8",
    )


@staff_member_required
def accounting_export(request, fmt):
    _, _, start, end, label = _accounting_params(request)
    pnl = _pnl(start, end, with_products=True)
    if fmt == "xlsx":
        return _export_xlsx(pnl, label)
    if fmt == "pdf":
        return _export_pdf(pnl, label)
    raise Http404


def _pnl_lines(pnl):
    """Lignes du compte de résultat (libellé, montant signé)."""
    lines = [
        ("Ventes de glaçons", pnl["ca_products"]),
        ("Livraisons encaissées", pnl["delivery"]),
        ("Revenus de location", pnl["rental_rev"]),
        ("Chiffre d'affaires", pnl["ca_total"]),
        ("Coût des glaçons vendus", -pnl["cogs"]),
        ("Marge brute", pnl["gross"]),
    ]
    for c in pnl["charges"]:
        lines.append((c["label"], -c["total"]))
    lines.append(("Total charges", -pnl["charges_total"]))
    lines.append(("Résultat net", pnl["net"]))
    return lines


def _export_xlsx(pnl, label):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return _missing_dep("openpyxl", "Excel")
    wb = Workbook()
    ws = wb.active
    ws.title = "Résultat"
    ws.append(["ODSON ICE — Compte de résultat", label])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    for lbl, amount in _pnl_lines(pnl):
        ws.append([lbl, amount])
    for row in (3, 8, ws.max_row):
        ws.cell(row=row, column=1).font = Font(bold=True)
        ws.cell(row=row, column=2).font = Font(bold=True)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 16

    ws2 = wb.create_sheet("Rentabilité par sachet")
    headers = ["Produit", "Conditionnement", "Qté vendue", "Prix vente", "Prix revient",
               "Marge/unité", "CA", "Coût", "Marge totale", "Marge %"]
    ws2.append(headers)
    for c in ws2[1]:
        c.font = Font(bold=True)
    for r in pnl["product_rows"]:
        ws2.append([r["name"], r["unit_label"], r["qty"], r["price"], r["cost_price"],
                    r["unit_margin"], r["ca"], r["cost"], r["margin"], r["margin_pct"]])

    ws3 = wb.create_sheet("Charges")
    ws3.append(["Catégorie", "Montant"])
    ws3["A1"].font = Font(bold=True)
    ws3["B1"].font = Font(bold=True)
    for c in pnl["charges"]:
        ws3.append([c["label"], c["total"]])

    resp = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="odson-comptabilite.xlsx"'
    wb.save(resp)
    return resp


def _export_pdf(pnl, label):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        return _missing_dep("reportlab", "PDF")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="ODSON ICE — Comptabilité",
                            topMargin=28, bottomMargin=28, leftMargin=28, rightMargin=28)
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0a2d6e")
    story = [Paragraph("ODSON ICE — Compte de résultat", styles["Title"]),
             Paragraph(str(label), styles["Normal"]), Spacer(1, 12)]

    pnl_data = [["Compte de résultat", "Montant"]] + [[lbl, _money(v)] for lbl, v in _pnl_lines(pnl)]
    t = Table(pnl_data, colWidths=[320, 150], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d7e3f4")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6faff")]),
    ]))
    story += [t, Spacer(1, 16), Paragraph("Rentabilité par sachet", styles["Heading2"])]

    prod = [["Produit", "Qté", "Vente", "Revient", "CA", "Marge", "%"]]
    for r in pnl["product_rows"]:
        prod.append([f'{r["name"]} ({r["unit_label"]})', str(r["qty"]), _money(r["price"]),
                     _money(r["cost_price"]), _money(r["ca"]), _money(r["margin"]), f'{r["margin_pct"]}%'])
    if len(prod) == 1:
        prod.append(["Aucune vente sur la période", "", "", "", "", "", ""])
    pt = Table(prod, hAlign="LEFT")
    pt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d7e3f4")),
    ]))
    story.append(pt)

    doc.build(story)
    pdf = buf.getvalue()
    buf.close()
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="odson-comptabilite.pdf"'
    return resp


@staff_member_required
def expenses(request):
    form = ExpenseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.created_by = request.user
        expense.save()
        messages.success(request, "Charge enregistrée.")
        return redirect("shop:expenses")
    today = timezone.localdate()
    month_start = today.replace(day=1)
    month_total = (Expense.objects.filter(date__range=(month_start, today))
                   .aggregate(s=Sum("amount"))["s"] or 0)
    return render(request, "gestion/expenses.html", {
        "form": form,
        "expenses": Expense.objects.select_related("created_by")[:60],
        "month_total": month_total,
    })


@staff_member_required
@require_POST
def expense_delete(request, pk):
    Expense.objects.filter(pk=pk).delete()
    messages.info(request, "Charge supprimée.")
    return redirect("shop:expenses")


# ---------- Produits & prix (sans passer par /admin/) ----------

def _to_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


# ---------- Vidéos publicitaires ----------

@staff_member_required
def videos(request):
    form = PromoVideoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Vidéo ajoutée.")
        return redirect("shop:videos")
    return render(request, "gestion/videos.html", {"form": form, "videos": PromoVideo.objects.all()})


@staff_member_required
@require_POST
def video_delete(request, pk):
    PromoVideo.objects.filter(pk=pk).delete()
    messages.info(request, "Vidéo supprimée.")
    return redirect("shop:videos")


# ---------- Équipe (réservé au patron / superuser) ----------

@staff_member_required
def team(request):
    if not request.user.is_superuser:
        messages.error(request, "Seul l'administrateur peut gérer l'équipe.")
        return redirect("shop:dashboard")
    User = get_user_model()
    form = StaffMemberForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        User.objects.create_user(
            username=data["username"], password=data["password"], first_name=data["name"][:150],
            is_staff=True, is_superuser=data["is_admin"])
        role = "administrateur" if data["is_admin"] else "gérant"
        messages.success(request, f"Compte {role} créé pour {data['name']}.")
        return redirect("shop:team")
    members = User.objects.filter(is_staff=True).order_by("-is_superuser", "username")
    return render(request, "gestion/team.html", {"form": form, "members": members})


@staff_member_required
@require_POST
def team_toggle(request, pk):
    if not request.user.is_superuser:
        messages.error(request, "Seul l'administrateur peut gérer l'équipe.")
        return redirect("shop:dashboard")
    user = get_object_or_404(get_user_model(), pk=pk)
    if user == request.user:
        messages.error(request, "Vous ne pouvez pas désactiver votre propre compte.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"{user.get_username()} : {'activé' if user.is_active else 'désactivé'}.")
    return redirect("shop:team")


@staff_member_required
def products(request):
    form = ProductForm()
    if request.method == "POST":
        if request.POST.get("action") == "create":
            form = ProductForm(request.POST, request.FILES)
            if form.is_valid():
                product = form.save()
                messages.success(request, f"Produit « {product.name} » créé.")
                return redirect("shop:products")
        elif request.POST.get("action") == "photo":
            product = Product.objects.filter(pk=request.POST.get("product")).first()
            if product and request.FILES.get("image"):
                product.image = request.FILES["image"]
                product.save(update_fields=["image"])
                messages.success(request, f"Photo de « {product.name} » mise à jour.")
            else:
                messages.error(request, "Choisissez un produit et une image.")
            return redirect("shop:products")
        else:  # mise à jour groupée des prix
            updated = 0
            for p in Product.objects.all():
                price = _to_int(request.POST.get(f"price_{p.pk}"))
                cost = _to_int(request.POST.get(f"cost_{p.pk}"))
                pro_raw = request.POST.get(f"pro_{p.pk}", "").strip()
                pro = _to_int(pro_raw) if pro_raw else None
                active = f"active_{p.pk}" in request.POST
                changed = False
                if price is not None and price != p.price:
                    p.price = price; changed = True
                if cost is not None and cost != p.cost_price:
                    p.cost_price = cost; changed = True
                if pro != p.pro_price:
                    p.pro_price = pro; changed = True
                if active != p.is_active:
                    p.is_active = active; changed = True
                if changed:
                    p.save(update_fields=["price", "cost_price", "pro_price", "is_active"])
                    updated += 1
            messages.success(request, f"{updated} produit(s) mis à jour.")
            return redirect("shop:products")
    return render(request, "gestion/products.html", {
        "form": form, "products": Product.objects.all(),
    })
