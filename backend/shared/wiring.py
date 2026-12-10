"""Construye el Service a partir del entorno, y utilidades para eventos de API Gateway."""
import base64
import json

from . import config
from .pey_client import PeyClient
from .service import Service
from .shopify_client import ShopifyClient
from .store import ChargeStore


def build_service(settings=None) -> Service:
    s = settings or config.load()
    return Service(
        store=ChargeStore.from_name(s.table_name),
        pey=PeyClient(s.pey_api_key, s.pey_base_url),
        shopify=ShopifyClient(s.shopify_shop, s.shopify_access_token),
        shop=s.shopify_shop,
        expiration=s.charge_expiration_seconds,
    )


def raw_body(event: dict) -> bytes:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode()


def respond(status: int, payload: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(payload),
    }
