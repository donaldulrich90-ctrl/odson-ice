"""Notifications WhatsApp (optionnelles).

Deux niveaux, indépendants :
- Les boutons « WhatsApp » des pages de confirmation ouvrent une discussion
  pré-remplie : ils marchent toujours, sans aucune configuration.
- Envoi AUTOMATIQUE côté serveur via l'API WhatsApp Business (Meta Cloud API),
  activé seulement si ODSON_WA_TOKEN et ODSON_WA_PHONE_ID sont renseignés.

Règle d'or : une notification ne doit JAMAIS faire échouer une commande.
Toute erreur (réseau, quota, authentification) est capturée et journalisée.
"""
import json
import logging
import re
import urllib.request

from django.conf import settings

logger = logging.getLogger("odson.notifications")


def _intl(number):
    """Numéro -> chiffres au format international (226 ajouté pour le Burkina)."""
    digits = re.sub(r"\D", "", number or "")
    if len(digits) == 8:
        digits = "226" + digits
    return digits


def _fcfa(n):
    return f"{int(n or 0):,}".replace(",", " ") + " FCFA"


def whatsapp_configured():
    o = settings.ODSON
    return bool(o.get("WA_TOKEN") and o.get("WA_PHONE_ID"))


def send_whatsapp(to, text):
    """Envoie un message texte WhatsApp. Renvoie True si envoyé, False sinon.
    Ne lève jamais d'exception."""
    o = settings.ODSON
    to = _intl(to)
    if not (whatsapp_configured() and to and text):
        return False
    url = f"https://graph.facebook.com/{o['WA_API_VERSION']}/{o['WA_PHONE_ID']}/messages"
    payload = json.dumps({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text[:1000]},
    }).encode("utf-8")
    request = urllib.request.Request(url, data=payload, method="POST", headers={
        "Authorization": f"Bearer {o['WA_TOKEN']}",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=6) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:  # réseau, auth, quota… on n'interrompt jamais le flux
        logger.warning("Échec notification WhatsApp vers %s : %s", to, exc)
        return False


def notify_new_order(order):
    """Prévient l'entreprise (et éventuellement le client) d'une nouvelle commande."""
    o = settings.ODSON
    if o.get("NOTIFY_OWNER"):
        send_whatsapp(o.get("NOTIFY_NUMBER"),
                      f"🧊 Nouvelle commande {order.reference}\n"
                      f"{order.customer_name} ({order.phone})\n"
                      f"Total : {_fcfa(order.total)} · {order.get_payment_method_display()}\n"
                      f"Zone : {order.zone} — {order.address}\n"
                      f"Livraison : {order.delivery_date:%d/%m} ({order.get_delivery_slot_display()})")
    if o.get("NOTIFY_CUSTOMER"):
        send_whatsapp(order.phone,
                      f"Bonjour {order.customer_name}, ODSON ICE a bien reçu votre commande "
                      f"{order.reference} ({_fcfa(order.total)}). Merci ! "
                      f"Nous vous appelons pour la livraison.")


def notify_reservation_confirmed(order):
    """Prévient le client que sa réservation est confirmée (si config + numéro)."""
    o = settings.ODSON
    if o.get("NOTIFY_CUSTOMER") or whatsapp_configured():
        send_whatsapp(order.phone,
                      f"Bonjour {order.customer_name}, votre réservation {order.reference} chez "
                      f"ODSON ICE est CONFIRMÉE. Livraison prévue le {order.delivery_date:%d/%m} "
                      f"({order.get_delivery_slot_display()}). Merci !")


def notify_new_rental(req):
    """Prévient l'entreprise (et éventuellement le client) d'une demande de location."""
    o = settings.ODSON
    if o.get("NOTIFY_OWNER"):
        extra = f" — {req.business_name}" if req.business_name else ""
        send_whatsapp(o.get("NOTIFY_NUMBER"),
                      f"📦 Nouvelle demande de location {req.reference}\n"
                      f"{req.equipment.name} — {_fcfa(req.equipment.rental_price)}/{req.equipment.period_word}\n"
                      f"{req.customer_name} ({req.phone}){extra}")
    if o.get("NOTIFY_CUSTOMER"):
        send_whatsapp(req.phone,
                      f"Bonjour {req.customer_name}, ODSON ICE a bien reçu votre demande de location "
                      f"{req.reference} ({req.equipment.name}). Nous vous rappelons pour la remise.")
