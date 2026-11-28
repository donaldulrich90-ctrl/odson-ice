from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (Customer, Expense, Order, Product, PromoVideo, RentalEquipment,
                     RentalPayment, RentalRequest, StockMovement, Zone, normalize_phone)
from .notifications import _intl, send_whatsapp, whatsapp_configured


class BaseData(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="Zogona", distance_km=5, delivery_fee=500)
        self.p5 = Product.objects.create(name="Glaçons", slug="g5", unit_label="sac de 5 kg",
                                         price=1000, pro_price=800, stock=50, weight_kg=5)


class PhoneTests(TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_phone("+226 70 12 34 56"), "70123456")
        self.assertEqual(normalize_phone("0022670123456"), "70123456")
        self.assertEqual(normalize_phone("70-12-34-56"), "70123456")


class CheckoutFlowTests(BaseData):
    def _order(self, **extra):
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 3})
        data = {
            "customer_name": "Awa", "phone": "70 12 34 56", "zone": self.zone.pk,
            "address": "Près du marché", "delivery_date": Order._meta.get_field("delivery_date").default().isoformat(),
            "delivery_slot": "urgent", "payment_method": "cash", "note": "",
        }
        data.update(extra)
        return self.client.post(reverse("shop:checkout"), data)

    def test_home_and_cart(self):
        self.assertContains(self.client.get(reverse("shop:home")), "sac de 5 kg")
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 2})
        self.assertContains(self.client.get(reverse("shop:cart")), "2")

    def test_checkout_creates_order_with_totals(self):
        resp = self._order()
        order = Order.objects.get()
        self.assertRedirects(resp, reverse("shop:order_done", args=[order.reference]))
        self.assertEqual(order.subtotal, 3000)
        self.assertEqual(order.delivery_fee, 500)
        self.assertEqual(order.total, 3500)
        self.assertEqual(order.phone, "70123456")
        self.assertEqual(Customer.objects.get().phone, "70123456")
        self.assertContains(self.client.get(reverse("shop:order_done", args=[order.reference])), order.reference)

    def test_credit_refused_for_public(self):
        resp = self._order(payment_method="credit")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_momo_reference(self):
        self._order(payment_method="orange")
        order = Order.objects.get()
        self.client.post(reverse("shop:order_momo", args=[order.reference]), {"momo_reference": "PP123"})
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PAYMENT_TO_CHECK)

    def test_track_requires_matching_phone(self):
        self._order()
        order = Order.objects.get()
        other = self.client_class()
        self.assertEqual(other.get(reverse("shop:order_detail", args=[order.reference])).status_code, 404)
        resp = other.post(reverse("shop:track"), {"reference": order.reference, "phone": "70123456"})
        self.assertRedirects(resp, reverse("shop:order_detail", args=[order.reference]))


class StockTests(BaseData):
    def test_confirm_deducts_and_cancel_restores(self):
        customer = Customer.objects.create(name="A", phone="70000000")
        order = Order.objects.create(customer=customer, customer_name="A", phone="70000000",
                                     zone=self.zone, address="x")
        order.items.create(product=self.p5, product_name="x", unit_price=1000, quantity=4)
        order.set_status(Order.STATUS_CONFIRMED)
        self.p5.refresh_from_db()
        self.assertEqual(self.p5.stock, 46)
        order.set_status(Order.STATUS_DELIVERING)  # pas de double déduction
        self.p5.refresh_from_db()
        self.assertEqual(self.p5.stock, 46)
        order.set_status(Order.STATUS_CANCELLED)
        self.p5.refresh_from_db()
        self.assertEqual(self.p5.stock, 50)

    def test_cash_paid_on_delivery(self):
        customer = Customer.objects.create(name="A", phone="70000000")
        order = Order.objects.create(customer=customer, customer_name="A", phone="70000000",
                                     zone=self.zone, address="x")
        order.set_status(Order.STATUS_DELIVERED)
        self.assertEqual(order.payment_status, Order.PAYMENT_PAID)

    def test_record_loss_is_negative(self):
        StockMovement.record(self.p5, StockMovement.KIND_LOSS, 5)
        self.p5.refresh_from_db()
        self.assertEqual(self.p5.stock, 45)


class ProTests(BaseData):
    def test_signup_then_pro_price_after_approval(self):
        self.client.post(reverse("shop:pro_signup"), {
            "business_name": "Maquis Le Palmier", "name": "Issa", "phone": "76 00 00 01",
            "zone": self.zone.pk, "address": "Rue 12", "password1": "glacon2026!", "password2": "glacon2026!",
        })
        customer = Customer.objects.get(phone="76000001")
        self.assertEqual(customer.pro_status, Customer.PRO_PENDING)
        self.assertEqual(self.p5.price_for(customer), 1000)
        customer.pro_status = Customer.PRO_APPROVED
        customer.credit_limit = 10000
        customer.save()
        self.assertEqual(self.p5.price_for(customer), 800)
        self.assertContains(self.client.get(reverse("shop:pro_space")), "Maquis Le Palmier")

    def test_backoffice_requires_staff(self):
        resp = self.client.get(reverse("shop:dashboard"))
        self.assertEqual(resp.status_code, 302)
        staff = get_user_model().objects.create_user("gerant", password="x", is_staff=True)
        self.client.force_login(staff)
        for name in ["dashboard", "orders", "deliveries", "stock", "pros", "rentals_manage"]:
            self.assertEqual(self.client.get(reverse(f"shop:{name}")).status_code, 200, name)


class DeliveryWeightTests(BaseData):
    def setUp(self):
        super().setUp()
        self.p25 = Product.objects.create(name="Glaçons", slug="g25", unit_label="sac de 25 kg",
                                          price=5000, stock=100, weight_kg=25)

    def _checkout(self):
        data = {
            "customer_name": "Awa", "phone": "70 12 34 56", "zone": self.zone.pk,
            "address": "Marché", "delivery_date": timezone.localdate().isoformat(),
            "delivery_slot": "midi", "payment_method": "cash", "note": "",
        }
        return self.client.post(reverse("shop:checkout"), data)

    def test_free_delivery_from_50kg(self):
        self.client.post(reverse("shop:cart_add", args=[self.p25.pk]), {"quantity": 2})  # 50 kg
        self._checkout()
        order = Order.objects.get()
        self.assertEqual(order.delivery_fee, 0)
        self.assertEqual(order.total, 10000)

    def test_fee_applies_below_threshold(self):
        self.client.post(reverse("shop:cart_add", args=[self.p25.pk]), {"quantity": 1})  # 25 kg
        self._checkout()
        order = Order.objects.get()
        self.assertEqual(order.delivery_fee, 500)
        self.assertEqual(order.total, 5500)

    def test_zone_fee_for_and_suggested(self):
        self.assertEqual(self.zone.fee_for(10), 500)
        self.assertEqual(self.zone.fee_for(60), 0)
        self.assertEqual(self.zone.suggested_fee, 1000)  # 5 km × 200 FCFA


class RentalTests(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="Gounghin", distance_km=6, delivery_fee=1200)
        self.freezer = RentalEquipment.objects.create(
            kind=RentalEquipment.KIND_FREEZER, name="Congélateur 170 L", slug="congelateur-170l",
            capacity_label="170 L", rental_price=7500, rental_period="month",
            deposit=50000, min_weekly_kg=200, stock=5,
        )

    def test_rentals_page_lists_equipment(self):
        self.assertContains(self.client.get(reverse("shop:rentals")), "Congélateur 170 L")

    def test_request_creates_and_links_customer(self):
        resp = self.client.post(reverse("shop:rental_request", args=[self.freezer.slug]), {
            "customer_name": "Issa", "phone": "76 00 00 02", "business_name": "Maquis",
            "zone": self.zone.pk, "address": "Rue 10",
            "start_date": timezone.localdate().isoformat(), "note": "",
        })
        req = RentalRequest.objects.get()
        self.assertRedirects(resp, reverse("shop:rental_done", args=[req.reference]))
        self.assertEqual(req.status, RentalRequest.STATUS_REQUESTED)
        self.assertEqual(req.phone, "76000002")
        self.assertIsNotNone(req.customer)
        self.assertTrue(req.reference.startswith("LOC"))

    def test_staff_workflow_approve_activate_return(self):
        req = RentalRequest.objects.create(
            equipment=self.freezer, customer_name="Issa", phone="76000002",
            zone=self.zone, address="x",
        )
        staff = get_user_model().objects.create_user("g", password="x", is_staff=True)
        self.client.force_login(staff)
        url = reverse("shop:rental_action", args=[req.reference])
        self.client.post(url, {"action": "approve"})
        req.refresh_from_db(); self.assertEqual(req.status, RentalRequest.STATUS_APPROVED)
        self.client.post(url, {"action": "activate"})
        req.refresh_from_db()
        self.assertEqual(req.status, RentalRequest.STATUS_ACTIVE)
        self.assertTrue(req.deposit_paid)
        self.client.post(url, {"action": "return"})
        req.refresh_from_db()
        self.assertEqual(req.status, RentalRequest.STATUS_RETURNED)
        self.assertTrue(req.deposit_refunded)


class AccountingTests(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="Zogona", distance_km=5, delivery_fee=500)
        self.p = Product.objects.create(name="Glaçons", slug="g2", unit_label="paquet 2 kg",
                                        price=400, cost_price=250, weight_kg=2, stock=100)
        self.staff = get_user_model().objects.create_user("compta", password="x", is_staff=True)
        self.client.force_login(self.staff)

    def _make_sale(self, qty=10, fee=0):
        c = Customer.objects.create(name="A", phone="70000000")
        order = Order.objects.create(customer=c, customer_name="A", phone="70000000",
                                     zone=self.zone, address="x", delivery_fee=fee)
        order.items.create(product=self.p, product_name="Glaçons", unit_price=400, quantity=qty)
        return order

    def test_profit_and_loss(self):
        self._make_sale(qty=10)  # CA 4000, coût 2500 → marge brute 1500
        Expense.objects.create(date=timezone.localdate(), category=Expense.CAT_ENERGIE,
                               label="SONABEL", amount=500)
        resp = self.client.get(reverse("shop:accounting"), {"p": "day", "date": timezone.localdate().isoformat()})
        pnl = resp.context["pnl"]
        self.assertEqual(pnl["ca_products"], 4000)
        self.assertEqual(pnl["cogs"], 2500)
        self.assertEqual(pnl["gross"], 1500)
        self.assertEqual(pnl["charges_total"], 500)
        self.assertEqual(pnl["net"], 1000)
        self.assertEqual(pnl["product_rows"][0]["margin"], 1500)

    def test_expense_creation_and_delete(self):
        self.client.post(reverse("shop:expenses"), {
            "date": timezone.localdate().isoformat(), "category": "carburant",
            "label": "Essence moto", "amount": 3000, "note": "",
        })
        exp = Expense.objects.get()
        self.assertEqual(exp.amount, 3000)
        self.client.post(reverse("shop:expense_delete", args=[exp.pk]))
        self.assertFalse(Expense.objects.exists())

    def test_rental_revenue_counts_in_pnl(self):
        equip = RentalEquipment.objects.create(
            kind=RentalEquipment.KIND_FREEZER, name="Congélateur", slug="cong",
            capacity_label="170 L", rental_price=7500, rental_period="month", deposit=50000, stock=1)
        req = RentalRequest.objects.create(equipment=equip, customer_name="B", phone="70000001",
                                           zone=self.zone, address="x", status=RentalRequest.STATUS_ACTIVE)
        RentalPayment.objects.create(rental=req, amount=7500, date=timezone.localdate())
        resp = self.client.get(reverse("shop:accounting"), {"p": "day", "date": timezone.localdate().isoformat()})
        self.assertEqual(resp.context["pnl"]["rental_rev"], 7500)

    def test_exports_respond(self):
        self._make_sale(qty=5)
        for fmt in ("xlsx", "pdf"):
            resp = self.client.get(reverse("shop:accounting_export", args=[fmt]),
                                   {"p": "month", "date": timezone.localdate().isoformat()})
            # 200 si openpyxl/reportlab installés, 503 sinon (message d'installation)
            self.assertIn(resp.status_code, (200, 503))


class ReservationTests(BaseData):
    def _checkout(self):
        return self.client.post(reverse("shop:checkout"), {
            "customer_name": "Awa", "phone": "70 12 34 56", "zone": self.zone.pk,
            "address": "Marché", "delivery_date": timezone.localdate().isoformat(),
            "delivery_slot": "midi", "payment_method": "cash", "note": "",
        })

    def test_order_within_stock_is_not_reservation(self):
        self.p5.stock = 10
        self.p5.save()
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 3})
        self._checkout()
        self.assertFalse(Order.objects.get().is_reservation)

    def test_order_above_stock_is_reservation(self):
        self.p5.stock = 2
        self.p5.save()
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 5})
        self._checkout()
        order = Order.objects.get()
        self.assertTrue(order.is_reservation)
        self.assertEqual(order.items.first().quantity, 5)

    def test_out_of_stock_product_still_orderable(self):
        self.p5.stock = 0
        self.p5.save()
        home = self.client.get(reverse("shop:home"))
        self.assertContains(home, "Sur réservation")
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 4})
        self._checkout()
        self.assertTrue(Order.objects.get().is_reservation)

    def test_confirm_reservation_one_click(self):
        self.p5.stock = 2
        self.p5.save()
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 5})
        self._checkout()
        order = Order.objects.get()
        self.assertEqual(order.status, Order.STATUS_NEW)
        staff = get_user_model().objects.create_user("g", password="x", is_staff=True)
        self.client.force_login(staff)
        self.client.post(reverse("shop:order_quick", args=[order.reference]), {"action": "confirm_resa"})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CONFIRMED)
        self.p5.refresh_from_db()
        self.assertEqual(self.p5.stock, -3)  # 2 − 5 = reste à produire


class NotificationTests(BaseData):
    def test_intl_formatting(self):
        self.assertEqual(_intl("70 12 34 56"), "22670123456")
        self.assertEqual(_intl("+226 62 17 17 38"), "22662171738")
        self.assertEqual(_intl("22662171738"), "22662171738")

    def test_send_is_noop_without_config(self):
        # Pas de WA_TOKEN/WA_PHONE_ID par défaut : aucun envoi, aucune exception.
        self.assertFalse(whatsapp_configured())
        self.assertFalse(send_whatsapp("70123456", "test"))

    def test_order_whatsapp_message(self):
        customer = Customer.objects.create(name="Awa", phone="70123456")
        order = Order.objects.create(customer=customer, customer_name="Awa", phone="70123456",
                                     zone=self.zone, address="Marché", total=3500)
        order.items.create(product=self.p5, product_name="Glaçons 5 kg", unit_price=1000, quantity=3)
        msg = order.whatsapp_message()
        self.assertIn(order.reference, msg)
        self.assertIn("3 x Glaçons 5 kg", msg)

    def test_checkout_still_works_with_notifications_on(self):
        # NOTIFY_OWNER=True par défaut ; sans API configurée la commande doit aboutir.
        self.client.post(reverse("shop:cart_add", args=[self.p5.pk]), {"quantity": 2})
        resp = self.client.post(reverse("shop:checkout"), {
            "customer_name": "Awa", "phone": "70 12 34 56", "zone": self.zone.pk,
            "address": "Marché", "delivery_date": timezone.localdate().isoformat(),
            "delivery_slot": "midi", "payment_method": "cash", "note": "",
        })
        self.assertEqual(Order.objects.count(), 1)
        self.assertRedirects(resp, reverse("shop:order_done", args=[Order.objects.get().reference]))


class ManagerToolsTests(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="Pissy", distance_km=8, delivery_fee=1600)
        self.staff = get_user_model().objects.create_user("patron", password="x", is_staff=True)
        self.client.force_login(self.staff)

    def test_create_product_and_edit_prices(self):
        self.client.post(reverse("shop:products"), {
            "action": "create", "name": "Glaçons", "unit_label": "sac 10 kg",
            "weight_kg": "10", "price": "2000", "pro_price": "1800", "cost_price": "1200",
            "static_image": "", "position": "1", "is_active": "on",
        })
        p = Product.objects.get(unit_label="sac 10 kg")
        self.assertEqual(p.price, 2000)
        self.assertTrue(p.slug)
        # Mise à jour groupée des prix
        self.client.post(reverse("shop:products"), {
            f"price_{p.pk}": "2100", f"cost_{p.pk}": "1300", f"pro_{p.pk}": "1900",
            f"active_{p.pk}": "on",
        })
        p.refresh_from_db()
        self.assertEqual(p.price, 2100)
        self.assertEqual(p.cost_price, 1300)

    def test_create_reseller_account_gets_wholesale_price(self):
        p = Product.objects.create(name="Glaçons", slug="g5b", unit_label="sac 5 kg",
                                   price=1000, pro_price=850, stock=10)
        self.client.post(reverse("shop:pros"), {
            "kind": Customer.KIND_REVENDEUR, "business_name": "Dépôt Nord", "name": "Salif",
            "phone": "76 11 22 33", "zone": self.zone.pk, "address": "Marché",
            "credit_limit": "20000", "password": "glacon2026!",
        })
        c = Customer.objects.get(phone="76112233")
        self.assertEqual(c.kind, Customer.KIND_REVENDEUR)
        self.assertTrue(c.is_approved_pro)
        self.assertEqual(c.credit_limit, 20000)
        self.assertEqual(p.price_for(c), 850)
        self.assertTrue(get_user_model().objects.filter(username="76112233").exists())


class PromoVideoTests(BaseData):
    def test_embed_url_youtube_and_vimeo(self):
        self.assertEqual(PromoVideo(youtube_url="https://youtu.be/abc12345").embed_url,
                         "https://www.youtube.com/embed/abc12345")
        self.assertEqual(PromoVideo(youtube_url="https://www.youtube.com/watch?v=abc12345").embed_url,
                         "https://www.youtube.com/embed/abc12345")
        self.assertEqual(PromoVideo(youtube_url="https://vimeo.com/76979871").embed_url,
                         "https://player.vimeo.com/video/76979871")

    def test_active_video_shows_on_home(self):
        PromoVideo.objects.create(title="Spot ODSON", youtube_url="https://youtu.be/abc12345", is_active=True)
        resp = self.client.get(reverse("shop:home"))
        self.assertContains(resp, "youtube.com/embed/abc12345")
        self.assertContains(resp, "En vidéo")

    def test_staff_adds_video(self):
        staff = get_user_model().objects.create_user("g", password="x", is_staff=True)
        self.client.force_login(staff)
        self.client.post(reverse("shop:videos"), {
            "title": "Pub", "youtube_url": "https://youtu.be/abc12345", "position": 0, "is_active": "on",
        })
        self.assertTrue(PromoVideo.objects.filter(title="Pub").exists())


class TeamTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.patron = self.User.objects.create_user("patron", password="x", is_staff=True, is_superuser=True)

    def test_superuser_creates_manager_who_can_login(self):
        self.client.force_login(self.patron)
        self.assertEqual(self.client.get(reverse("shop:team")).status_code, 200)
        self.client.post(reverse("shop:team"), {
            "name": "Fatim", "username": "fatim", "password": "glacon2026!", "is_admin": "",
        })
        gerant = self.User.objects.get(username="fatim")
        self.assertTrue(gerant.is_staff)
        self.assertFalse(gerant.is_superuser)
        # Le gérant se connecte et arrive sur le tableau de bord.
        other = self.client_class()
        resp = other.post(reverse("shop:login"), {"phone": "fatim", "password": "glacon2026!"})
        self.assertRedirects(resp, reverse("shop:dashboard"))

    def test_plain_staff_cannot_access_team(self):
        staff = self.User.objects.create_user("gerant", password="x", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("shop:team")).status_code, 302)

    def test_toggle_deactivates_member(self):
        self.client.force_login(self.patron)
        member = self.User.objects.create_user("x", password="x", is_staff=True)
        self.client.post(reverse("shop:team_toggle", args=[member.pk]))
        member.refresh_from_db()
        self.assertFalse(member.is_active)
