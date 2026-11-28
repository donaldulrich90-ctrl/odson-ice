from django.contrib import admin

from .models import (Customer, Driver, Expense, Order, OrderItem, Product, PromoVideo,
                     RentalEquipment, RentalPayment, RentalRequest, StockMovement, Zone)


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "distance_km", "suggested_fee", "delivery_fee", "is_active", "position")
    list_editable = ("distance_km", "delivery_fee", "is_active", "position")
    search_fields = ("name",)

    @admin.display(description="tarif conseillé")
    def suggested_fee(self, obj):
        return f"{obj.suggested_fee} FCFA"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "unit_label", "weight_kg", "price", "pro_price", "cost_price", "stock", "is_active", "is_example", "position")
    list_editable = ("price", "pro_price", "cost_price", "is_active", "position")
    list_filter = ("is_active", "is_example")
    prepopulated_fields = {"slug": ("name", "unit_label")}
    readonly_fields = ("stock",)
    search_fields = ("name", "unit_label")
    fieldsets = (
        (None, {"fields": ("name", "slug", "unit_label", "weight_kg", "description")}),
        ("Prix", {"fields": ("price", "pro_price", "cost_price")}),
        ("Affichage", {"fields": ("image", "static_image", "is_active", "is_example", "position")}),
        ("Stock", {"fields": ("stock",),
                   "description": "Le stock se modifie depuis Gestion → Stock, pour garder l'historique."}),
    )


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "business_name", "phone", "kind", "pro_status", "credit_limit", "zone", "created_at")
    list_filter = ("kind", "pro_status", "zone")
    search_fields = ("name", "business_name", "phone")
    raw_id_fields = ("user",)


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "is_active")
    list_editable = ("is_active",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "product_name", "unit_price", "quantity")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "customer_name", "phone", "zone", "total", "payment_method",
                    "payment_status", "status", "is_reservation", "driver", "delivery_date", "created_at")
    list_filter = ("status", "payment_status", "payment_method", "is_reservation", "zone", "delivery_date")
    search_fields = ("reference", "customer_name", "phone", "momo_reference")
    readonly_fields = ("reference", "subtotal", "delivery_fee", "total", "created_at", "delivered_at", "paid_at",
                       "status")
    raw_id_fields = ("customer",)
    inlines = [OrderItemInline]
    date_hierarchy = "created_at"


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "product", "kind", "quantity", "order", "created_by", "note")
    list_filter = ("kind", "product")

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False


@admin.register(RentalEquipment)
class RentalEquipmentAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "capacity_label", "rental_price", "rental_period",
                    "deposit", "min_weekly_kg", "stock", "is_active", "position")
    list_editable = ("rental_price", "deposit", "stock", "is_active", "position")
    list_filter = ("kind", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "capacity_label")


@admin.register(RentalPayment)
class RentalPaymentAdmin(admin.ModelAdmin):
    list_display = ("date", "rental", "amount", "note", "created_by")
    list_filter = ("date",)
    search_fields = ("rental__reference", "note")
    date_hierarchy = "date"


@admin.register(PromoVideo)
class PromoVideoAdmin(admin.ModelAdmin):
    list_display = ("title", "youtube_url", "is_active", "position")
    list_editable = ("is_active", "position")
    search_fields = ("title",)


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "category", "label", "amount", "created_by")
    list_filter = ("category", "date")
    search_fields = ("label", "note")
    date_hierarchy = "date"


@admin.register(RentalRequest)
class RentalRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "equipment", "customer_name", "phone", "zone", "start_date",
                    "status", "deposit_paid", "deposit_refunded", "created_at")
    list_filter = ("status", "equipment", "deposit_paid", "deposit_refunded")
    search_fields = ("reference", "customer_name", "phone", "business_name")
    readonly_fields = ("reference", "created_at", "updated_at")
    raw_id_fields = ("customer",)
    date_hierarchy = "created_at"
