from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (Customer, Order, Product, RentalEquipment, RentalRequest,
                     StockMovement, Zone, normalize_phone)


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
