"""Verifica el session token (JWT HS256) que Shopify Admin manda a la app."""
import base64
import hashlib
import hmac
import json
import time
from typing import Optional


class InvalidToken(Exception):
    pass


def _b64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _secs(value) -> float:
    """Algunos tokens traen las fechas en milisegundos; se normalizan a segundos."""
    value = float(value or 0)
    return value / 1000 if value > 1e11 else value


def verify(token: str, client_id: str, client_secret: str, shop: str,
           now: Optional[float] = None, leeway: int = 10) -> dict:
    """Devuelve el payload si la firma, la vigencia, la audiencia y la tienda son válidas."""
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(_b64(header_b64))
        payload = json.loads(_b64(payload_b64))
        sig = _b64(sig_b64)
    except (ValueError, json.JSONDecodeError) as err:
        raise InvalidToken("token mal formado") from err
    if header.get("alg") != "HS256":
        raise InvalidToken("algoritmo no soportado")
    expected = hmac.new(client_secret.encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(expected, sig):
        raise InvalidToken("firma inválida")
    now = time.time() if now is None else now
    exp, nbf = _secs(payload.get("exp", 0)), _secs(payload.get("nbf", 0))
    if now > exp + leeway or now < nbf - leeway:
        raise InvalidToken(f"token vencido (now={int(now)} exp={payload.get('exp')} nbf={payload.get('nbf')} iat={payload.get('iat')})")
    if payload.get("aud") != client_id:
        raise InvalidToken("audiencia inválida")
    if payload.get("dest", "").replace("https://", "").rstrip("/") != shop:
        raise InvalidToken("tienda inválida")
    return payload


def from_headers(headers: dict) -> str:
    auth = next((v for k, v in (headers or {}).items() if k.lower() == "authorization"), "")
    if not auth.lower().startswith("bearer "):
        raise InvalidToken("falta el token")
    return auth[7:].strip()
