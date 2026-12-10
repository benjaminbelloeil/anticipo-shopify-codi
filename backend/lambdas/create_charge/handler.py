"""Webhook orders/create de Shopify: crea el cobro CoDi con pey."""
import json
import logging
from decimal import Decimal

from shared import config
from shared.service import is_codi_order, plan_amounts
from shared.webhooks import InvalidSignature, verify_shopify_hmac
from shared.wiring import build_service, raw_body, respond

log = logging.getLogger()
log.setLevel(logging.INFO)


def phone_from(order: dict):
    for src in (order.get("billing_address") or {}, order.get("customer") or {}, order):
        digits = "".join(ch for ch in str(src.get("phone") or "") if ch.isdigit())
        if len(digits) >= 10:
            return digits[-10:]
    return None


def handler(event, context, service=None, settings=None):
    s = settings or config.load()
    body = raw_body(event)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        verify_shopify_hmac(s.shopify_api_secret, body, headers.get("x-shopify-hmac-sha256"))
    except InvalidSignature as err:
        log.warning("webhook de Shopify rechazado: %s", err)
        return respond(401, {"error": "firma inválida"})

    order = json.loads(body)
    if not is_codi_order(order):
        return respond(200, {"skipped": "no es una orden CoDi"})

    svc = service or build_service(s)
    webhook_id = headers.get("x-shopify-webhook-id") or f"order-{order.get('id')}"
    event_id = f"shopify:{webhook_id}"
    if not svc.store.claim_event(event_id):
        return respond(200, {"duplicate": True})

    order_id = order.get("admin_graphql_api_id") or f"gid://shopify/Order/{order['id']}"
    try:
        tags = svc.shopify.product_tags(order_id)
        (kind, amount), = plan_amounts(Decimal(str(order["total_price"])), tags, s.deposit_tag, s.deposit_percent)
        charge = svc.create_charge(order_id, order.get("name", ""), order.get("order_number", order.get("id")),
                                   kind, amount, phone=phone_from(order))
    except Exception:
        # Si falla, Shopify reintenta con el mismo webhook id: liberar para no tratarlo como duplicado.
        svc.store.release_event(event_id)
        raise
    log.info("cobro %s creado para %s (%s %s)", charge.charge_id, charge.order_name, kind.value, amount)
    return respond(200, {"chargeId": charge.charge_id})
