"""Webhooks obligatorios de privacidad de Shopify (customers/data_request, customers/redact, shop/redact).

Anticipo no guarda datos personales del cliente: por cada cobro solo guarda el id y el nombre del
pedido (#1001), montos, estado y el QR de pey. El teléfono se usa para la notificación push y no se guarda.
"""
import json
import logging

from shared import config
from shared.webhooks import InvalidSignature, verify_shopify_hmac
from shared.wiring import build_service, raw_body, respond

log = logging.getLogger()
log.setLevel(logging.INFO)


def _order_gid(order_id) -> str:
    text = str(order_id)
    return text if text.startswith("gid://") else f"gid://shopify/Order/{text}"


def handler(event, context, service=None, settings=None):
    s = settings or config.load()
    body = raw_body(event)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        verify_shopify_hmac(s.shopify_api_secret, body, headers.get("x-shopify-hmac-sha256"))
    except InvalidSignature as err:
        log.warning("webhook de privacidad rechazado: %s", err)
        return respond(401, {"error": "firma inválida"})

    topic = headers.get("x-shopify-topic", "")
    payload = json.loads(body or b"{}")
    shop = payload.get("shop_domain", "")

    if topic == "customers/data_request":
        # No guardamos datos personales del cliente: no hay nada que entregar más allá de los pedidos de Shopify.
        orders = payload.get("orders_requested") or []
        log.info("data_request de %s: %d pedidos, sin datos personales almacenados", shop, len(orders))
        return respond(200, {"ok": True, "personalData": False})

    svc = service or build_service(s)
    if topic == "customers/redact":
        deleted = 0
        for order_id in payload.get("orders_to_redact") or []:
            for charge in svc.store.for_order(svc.shop, _order_gid(order_id)):
                svc.store.delete(charge.charge_id)
                deleted += 1
        log.info("customers/redact de %s: %d cobros borrados", shop, deleted)
        return respond(200, {"ok": True, "deleted": deleted})

    if topic == "shop/redact":
        deleted = 0
        for charge in svc.store.all_charges():
            if not shop or charge.shop == shop:
                svc.store.delete(charge.charge_id)
                deleted += 1
        log.info("shop/redact de %s: %d cobros borrados", shop, deleted)
        return respond(200, {"ok": True, "deleted": deleted})

    log.info("tema de privacidad no reconocido: %s", topic)
    return respond(200, {"ok": True})
