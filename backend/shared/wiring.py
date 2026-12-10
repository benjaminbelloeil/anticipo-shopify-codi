"""Construye el Service a partir del entorno, y utilidades para eventos de API Gateway."""
import base64
import json

from . import config
from .pey_client import PeyClient
from .service import Service
from .shopify_client import ClientCredentialsToken, ShopifyClient
from .store import ChargeStore


_TOKENS = {}  # se reutiliza entre invocaciones del mismo contenedor


def build_service(settings=None) -> Service:
    s = settings or config.load()
    key = (s.shopify_shop, s.shopify_client_id)
    if key not in _TOKENS:
        _TOKENS[key] = ClientCredentialsToken(s.shopify_shop, s.shopify_client_id, s.shopify_api_secret)
    return Service(
        store=ChargeStore.from_name(s.table_name),
        pey=PeyClient(s.pey_api_key, s.pey_base_url),
        shopify=ShopifyClient(s.shopify_shop, _TOKENS[key]),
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
