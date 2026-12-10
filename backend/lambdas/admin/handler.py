"""Rutas del comercio bajo /admin/*, autenticadas con el session token de Shopify.

GET  /admin/app            página de inicio de la app dentro del admin de Shopify
GET  /admin/charges        cobros recientes de la tienda
GET  /admin/order?id=      cobros de una orden (bloque en la página del pedido)
POST /admin/balance        {"orderId": ...} cobra el resto de un anticipo
"""
import json
import logging

from shared import config, session_token
from shared.service import BalanceError
from shared.views import base_url, charge_json, html, template
from shared.wiring import build_service, raw_body, respond

log = logging.getLogger()
log.setLevel(logging.INFO)


def order_gid(value: str) -> str:
    numeric = (value or "").rstrip("/").rsplit("/", 1)[-1]
    if not numeric.isdigit():
        raise ValueError("id de orden inválido")
    return f"gid://shopify/Order/{numeric}"


def handler(event, context, service=None, settings=None, now=None):
    s = settings or config.load()
    route = ((event.get("pathParameters") or {}).get("proxy") or "").strip("/")
    method = event.get("httpMethod", "GET")

    if route == "app" and method == "GET":
        return html(200, template("app.html", CLIENT_ID=s.shopify_client_id))

    try:
        session_token.verify(session_token.from_headers(event.get("headers")),
                             s.shopify_client_id, s.shopify_api_secret, s.shopify_shop, now=now)
    except session_token.InvalidToken as err:
        log.warning("admin sin sesión válida: %s", err)
        return respond(401, {"error": "sesión inválida"})

    svc = service or build_service(s)
    base = base_url(event)
    try:
        if route == "charges" and method == "GET":
            return respond(200, {"charges": [charge_json(c, base) for c in svc.store.recent()]})
        if route == "order" and method == "GET":
            oid = order_gid((event.get("queryStringParameters") or {}).get("id"))
            charges = sorted(svc.store.for_order(svc.shop, oid), key=lambda c: c.expires_at)
            return respond(200, {"charges": [charge_json(c, base) for c in charges]})
        if route == "balance" and method == "POST":
            oid = order_gid(json.loads(raw_body(event) or b"{}").get("orderId"))
            charge = svc.request_balance(oid)
            return respond(200, {"charge": charge_json(charge, base)})
    except ValueError as err:
        return respond(400, {"error": str(err)})
    except BalanceError as err:
        return respond(409, {"error": str(err)})
    return respond(404, {"error": "ruta no encontrada"})
