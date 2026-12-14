"""Rutas del comercio bajo /admin/*, autenticadas con el session token de Shopify.

GET  /admin/app            página de inicio de la app dentro del admin de Shopify
GET  /admin/charges        cobros recientes de la tienda
GET  /admin/order?id=      cobros de una orden (bloque en la página del pedido)
POST /admin/balance        {"orderId": ...} cobra el resto de un anticipo

Rutas del cliente (session token de Cuentas de clientes; sub = gid://shopify/Customer/...):
GET  /admin/customer/order?id=   cobros de un pedido propio
POST /admin/customer/balance     {"orderId": ...} el cliente paga el resto él mismo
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
        claims = session_token.verify(session_token.from_headers(event.get("headers")),
                                      s.shopify_client_id, s.shopify_api_secret, s.shopify_shop, now=now)
    except session_token.InvalidToken as err:
        log.warning("admin sin sesión válida: %s", err)
        return respond(401, {"error": "sesión inválida"})

    # Los tokens de Cuentas de clientes se firman con el mismo secreto: separar los dos mundos.
    customer = str(claims.get("sub") or "")
    iss = str(claims.get("iss") or "")
    # Admin: iss .../admin. Cuentas de clientes y checkout: iss .../checkouts (sub solo si Shopify lo incluye).
    is_customer = customer.startswith("gid://shopify/Customer/") or not iss.endswith("/admin")
    if route.startswith("customer/") != is_customer:
        log.warning("403 ruta=%s sub=%s iss=%s claves=%s", route, customer[:40], str(claims.get("iss"))[:60], sorted(claims))
        return respond(403, {"error": "no autorizado"})

    svc = service or build_service(s)
    base = base_url(event)
    if is_customer:
        return customer_route(route, method, event, svc, base, customer)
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


def customer_route(route, method, event, svc, base, customer):
    try:
        if route == "customer/order" and method == "GET":
            oid = order_gid((event.get("queryStringParameters") or {}).get("id"))
        elif route == "customer/balance" and method == "POST":
            oid = order_gid(json.loads(raw_body(event) or b"{}").get("orderId"))
        else:
            return respond(404, {"error": "ruta no encontrada"})
        owner = svc.shopify.order_customer_id(oid) if customer else None
        if customer and owner != customer:
            log.warning("403 pedido %s: dueño=%s token=%s", oid, owner, customer)
            return respond(403, {"error": "este pedido no es tuyo"})
        if route == "customer/order":
            charges = sorted(svc.store.for_order(svc.shop, oid), key=lambda c: c.expires_at)
            return respond(200, {"charges": [charge_json(c, base) for c in charges]})
        charge = svc.request_balance(oid)
        return respond(200, {"charge": charge_json(charge, base)})
    except ValueError as err:
        return respond(400, {"error": str(err)})
    except BalanceError as err:
        return respond(409, {"error": str(err)})
