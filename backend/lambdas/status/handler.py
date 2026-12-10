"""GET /status?order=<id>: estado del cobro para la página de agradecimiento."""
from shared.wiring import build_service, respond


def handler(event, context, service=None):
    params = event.get("queryStringParameters") or {}
    order = params.get("order")
    if not order:
        return respond(400, {"error": "falta el parámetro order"})
    # La extensión manda gid://shopify/OrderIdentity/<n>; guardamos gid://shopify/Order/<n>.
    numeric = order.rstrip("/").rsplit("/", 1)[-1]
    if not numeric.isdigit():
        return respond(400, {"error": "order inválido"})
    order_id = f"gid://shopify/Order/{numeric}"
    svc = service or build_service()
    charges = sorted(svc.store.for_order(svc.shop, order_id), key=lambda c: c.expires_at)
    return respond(200, {"charges": [{
        "kind": c.kind.value,
        "status": c.status.value,
        "amount": str(c.amount),
        "expiresAt": c.expires_at,
        "qrString": c.qr_string if c.status.value == "PENDING" else None,
        "paymentLink": c.pey_link_url,
    } for c in charges]})
