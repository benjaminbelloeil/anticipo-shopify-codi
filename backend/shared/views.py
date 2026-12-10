"""Serialización de cobros y respuestas HTML compartidas por las Lambdas."""
from pathlib import Path

from .charges import Charge

TEMPLATES = Path(__file__).parent / "templates"


def charge_json(c: Charge, base_url: str = "") -> dict:
    pending = c.status.value == "PENDING"
    return {
        "id": c.charge_id,
        "orderId": c.order_id,
        "orderName": c.order_name,
        "kind": c.kind.value,
        "status": c.status.value,
        "amount": str(c.amount),
        "paidAmount": str(c.paid_amount) if c.paid_amount is not None else None,
        "expiresAt": c.expires_at,
        "qrString": c.qr_string if pending else None,
        "paymentLink": c.pey_link_url,
        "payUrl": f"{base_url}pay/{c.charge_id}" if base_url else None,
    }


def base_url(event: dict) -> str:
    """URL pública de la API (https://host/stage/) a partir del evento de API Gateway."""
    ctx = event.get("requestContext") or {}
    host = (event.get("headers") or {}).get("Host") or ctx.get("domainName") or ""
    stage = ctx.get("stage") or ""
    return f"https://{host}/{stage}/" if host else ""


def html(status: int, body: str) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "text/html; charset=utf-8",
                    "Content-Security-Policy": "frame-ancestors https://*.myshopify.com https://admin.shopify.com"},
        "body": body,
    }


def template(name: str, **values: str) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text
