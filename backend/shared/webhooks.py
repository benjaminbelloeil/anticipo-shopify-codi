"""Verificación de firmas: Standard Webhooks (pey) y HMAC de Shopify."""
import base64
import hashlib
import hmac
import time
from typing import Mapping, Optional


class InvalidSignature(Exception):
    pass


def _header(headers: Mapping[str, str], name: str) -> Optional[str]:
    for key, value in (headers or {}).items():
        if key.lower() == name:
            return value
    return None


def verify_standard_webhook(secret: str, headers: Mapping[str, str], body: bytes,
                            tolerance: int = 300, now: Optional[int] = None) -> str:
    """Verifica un webhook de pey según standardwebhooks.com. Devuelve el webhook-id."""
    msg_id = _header(headers, "webhook-id")
    timestamp = _header(headers, "webhook-timestamp")
    signatures = _header(headers, "webhook-signature")
    if not (msg_id and timestamp and signatures):
        raise InvalidSignature("faltan encabezados de firma")
    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise InvalidSignature("timestamp inválido") from exc
    current = int(time.time()) if now is None else now
    if abs(current - ts) > tolerance:
        raise InvalidSignature("timestamp fuera de tolerancia")

    key = secret[len("whsec_"):] if secret.startswith("whsec_") else secret
    signed = f"{msg_id}.{timestamp}.".encode() + body
    expected = base64.b64encode(hmac.new(base64.b64decode(key), signed, hashlib.sha256).digest()).decode()

    for part in signatures.split():
        version, _, sig = part.partition(",")
        if version == "v1" and hmac.compare_digest(sig, expected):
            return msg_id
    raise InvalidSignature("firma no coincide")


def verify_shopify_hmac(secret: str, body: bytes, hmac_header: Optional[str]) -> None:
    """Verifica X-Shopify-Hmac-Sha256 de un webhook de Shopify."""
    if not hmac_header:
        raise InvalidSignature("falta X-Shopify-Hmac-Sha256")
    expected = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    if not hmac.compare_digest(expected, hmac_header):
        raise InvalidSignature("HMAC de Shopify no coincide")
