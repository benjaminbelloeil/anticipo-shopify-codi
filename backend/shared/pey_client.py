"""Cliente del API de pey (https://docs.pey.mx). Montos en MXN."""
import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from .http import Response, Transport, urllib_transport


class PeyError(Exception):
    def __init__(self, status: int, body: dict):
        super().__init__(f"pey respondió {status}: {body.get('message') or body}")
        self.status = status
        self.body = body


def _num(amount: Decimal) -> float:
    return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class PeyClient:
    def __init__(self, api_key: str, base_url: str = "https://api.pey.mx", transport: Transport = urllib_transport):
        self._key = api_key
        self._base = base_url.rstrip("/")
        self._send = transport

    def _call(self, method: str, path: str, body: Optional[dict] = None) -> dict:
        headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        resp: Response = self._send(method, self._base + path, headers, data)
        if resp.status >= 400:
            raise PeyError(resp.status, resp.body)
        return resp.body

    def create_qr(self, amount: Decimal, concept: str, expiration: int, num_ref: str, metadata: dict) -> dict:
        """POST /codi/qr → {id, qrString, qrImage}."""
        return self._call("POST", "/codi/qr", {
            "amount": _num(amount),
            "concept": concept[:40],
            "expiration": expiration,
            "numRef": num_ref,
            "metadata": metadata,
        })

    def create_push(self, amount: Decimal, phone: str, concept: str, expiration: int, num_ref: str, metadata: dict) -> dict:
        """POST /codi/pn → {transactionId, codiId}."""
        return self._call("POST", "/codi/pn", {
            "amount": _num(amount),
            "phoneNumber": phone,
            "concept": concept[:40],
            "expiration": max(360, expiration),
            "numRef": num_ref,
            "metadata": metadata,
        })

    def create_payment_link(self, amount: Decimal, success_url: str, back_url: str, reference: str, metadata: dict) -> dict:
        """POST /payment-link/create → {id, url}."""
        return self._call("POST", "/payment-link/create", {
            "amount": _num(amount),
            "successUrl": success_url,
            "backUrl": back_url,
            "clientReferenceId": reference[:255],
            "metadata": metadata,
        })

    def get_payment_link(self, link_id: str) -> dict:
        return self._call("GET", f"/payment-link/{link_id}")

    def get_transaction(self, transaction_id: str) -> dict:
        return self._call("GET", f"/transaction/{transaction_id}")

    def list_transactions(self, next_token: Optional[str] = None) -> dict:
        """GET /transaction/api-key → {items, nextToken}, más recientes primero."""
        path = "/transaction/api-key" + (f"?nextToken={next_token}" if next_token else "")
        return self._call("GET", path)
