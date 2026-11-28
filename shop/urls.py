from django.urls import path

from . import backoffice, views

app_name = "shop"

urlpatterns = [
    path("", views.home, name="home"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("sw.js", views.service_worker, name="service_worker"),
    path("panier/", views.cart_view, name="cart"),
    path("panier/ajouter/<int:pk>/", views.cart_add, name="cart_add"),
    path("panier/maj/", views.cart_update, name="cart_update"),
    path("commander/", views.checkout, name="checkout"),
    path("commande/<str:reference>/merci/", views.order_done, name="order_done"),
    path("commande/<str:reference>/", views.order_detail, name="order_detail"),
    path("commande/<str:reference>/paiement/", views.order_momo, name="order_momo"),
    path("commande/<str:reference>/facture/", views.invoice, name="invoice"),
    path("suivi/", views.track, name="track"),
    path("location/", views.rentals, name="rentals"),
    path("location/demande/<slug:slug>/", views.rental_request, name="rental_request"),
    path("location/confirmation/<str:reference>/", views.rental_done, name="rental_done"),
    path("pro/inscription/", views.pro_signup, name="pro_signup"),
    path("pro/", views.pro_space, name="pro_space"),
    path("connexion/", views.login_view, name="login"),
    path("deconnexion/", views.logout_view, name="logout"),
    # Back-office
    path("gestion/", backoffice.dashboard, name="dashboard"),
    path("gestion/commandes/", backoffice.orders, name="orders"),
    path("gestion/commandes/<str:reference>/", backoffice.order_manage, name="order_manage"),
    path("gestion/commandes/<str:reference>/action/", backoffice.order_quick, name="order_quick"),
    path("gestion/livraisons/", backoffice.deliveries, name="deliveries"),
    path("gestion/stock/", backoffice.stock, name="stock"),
    path("gestion/pros/", backoffice.pros, name="pros"),
    path("gestion/pros/<int:pk>/", backoffice.pro_decide, name="pro_decide"),
    path("gestion/locations/", backoffice.rentals, name="rentals_manage"),
    path("gestion/locations/<str:reference>/action/", backoffice.rental_action, name="rental_action"),
    path("gestion/produits/", backoffice.products, name="products"),
    path("gestion/videos/", backoffice.videos, name="videos"),
    path("gestion/videos/<int:pk>/supprimer/", backoffice.video_delete, name="video_delete"),
    path("gestion/equipe/", backoffice.team, name="team"),
    path("gestion/equipe/<int:pk>/activer/", backoffice.team_toggle, name="team_toggle"),
    path("gestion/comptabilite/", backoffice.accounting, name="accounting"),
    path("gestion/comptabilite/export/<str:fmt>/", backoffice.accounting_export, name="accounting_export"),
    path("gestion/charges/", backoffice.expenses, name="expenses"),
    path("gestion/charges/<int:pk>/supprimer/", backoffice.expense_delete, name="expense_delete"),
]
