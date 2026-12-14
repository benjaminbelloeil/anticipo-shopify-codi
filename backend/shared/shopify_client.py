"""Llamadas al Admin GraphQL API de Shopify."""
import json
import logging
import time
import urllib.parse
from decimal import Decimal
from typing import Callable, List, Optional, Union

from .http import Transport, urllib_transport

log = logging.getLogger(__name__)

API_VERSION = "2026-10"

TAG_DEPOSIT_PAID = "anticipo-pagado"
TAG_ON_HOLD = "codi-monto-distinto"
TAG_BALANCE_EXPIRED = "codi-resto-vencido"
TAG_EXPIRED = "codi-vencido"


class ShopifyError(Exception):
    pass


class ClientCredentialsToken:
    """Token de Admin API por client credentials grant (app y tienda en la misma organización).

    Shopify emite tokens de 24 h; se guardan en memoria y se renuevan 5 minutos antes de vencer.
    """

    def __init__(self, shop: str, client_id: str, client_secret: str,
                 transport: Transport = urllib_transport, clock: Callable[[], float] = time.time):
        self._url = f"https://{shop}/admin/oauth/access_token"
        self._form = urllib.parse.urlencode({
            "grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret,
        }).encode()
        self._send, self._clock = transport, clock
        self._token: Optional[str] = None
        self._expires = 0.0

    def __call__(self) -> str:
        if self._token is None or self._clock() > self._expires - 300:
            resp = self._send("POST", self._url, {
                "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
            }, self._form)
            if resp.status >= 400 or "access_token" not in resp.body:
                raise ShopifyError(f"no se pudo obtener token de Shopify ({resp.status}): {resp.body}")
            self._token = resp.body["access_token"]
            self._expires = self._clock() + int(resp.body.get("expires_in", 86399))
        return self._token


class ShopifyClient:
    def __init__(self, shop: str, token: Union[str, Callable[[], str]], transport: Transport = urllib_transport):
        self._url = f"https://{shop}/admin/api/{API_VERSION}/graphql.json"
        self._token = token if callable(token) else (lambda: token)
        self._send = transport

    def graphql(self, query: str, variables: dict) -> dict:
        resp = self._send("POST", self._url, {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": self._token(),
        }, json.dumps({"query": query, "variables": variables}).encode())
        if resp.status >= 400 or resp.body.get("errors"):
            raise ShopifyError(f"Shopify {resp.status}: {resp.body.get('errors') or resp.body}")
        return resp.body["data"]

    @staticmethod
    def _check(payload: dict, key: str = "userErrors") -> dict:
        errors = payload.get(key) or []
        if errors:
            raise ShopifyError("; ".join(f"{e.get('code') or ''} {e.get('field') or ''} {e.get('message', str(e))}".strip() for e in errors))
        return payload

    def product_tags(self, order_id: str) -> List[set]:
        """Etiquetas del producto de cada línea de la orden."""
        data = self.graphql(
            "query($id: ID!) { order(id: $id) { lineItems(first: 100) { nodes { product { tags } } } } }",
            {"id": order_id},
        )
        nodes = data["order"]["lineItems"]["nodes"]
        return [set((n.get("product") or {}).get("tags") or []) for n in nodes]

    def order_summary(self, order_id: str) -> dict:
        """Total actual, saldo pendiente y teléfono del cliente."""
        data = self.graphql(
            "query($id: ID!) { order(id: $id) { name phone"
            " currentTotalPriceSet { shopMoney { amount } }"
            " totalOutstandingSet { shopMoney { amount } }"
            " billingAddress { phone } shippingAddress { phone } customer { phone } } }",
            {"id": order_id},
        )
        o = data["order"] or {}
        phone = (o.get("phone") or (o.get("billingAddress") or {}).get("phone")
                 or (o.get("shippingAddress") or {}).get("phone") or (o.get("customer") or {}).get("phone"))
        return {
            "name": o.get("name", ""),
            "total": Decimal(str(o["currentTotalPriceSet"]["shopMoney"]["amount"])),
            "outstanding": Decimal(str(o["totalOutstandingSet"]["shopMoney"]["amount"])),
            "phone": phone,
        }

    def mark_paid(self, order_id: str) -> None:
        data = self.graphql(
            "mutation($input: OrderMarkAsPaidInput!) { orderMarkAsPaid(input: $input) {"
            " order { id displayFinancialStatus } userErrors { field message } } }",
            {"input": {"id": order_id}},
        )
        self._check(data["orderMarkAsPaid"])

    def order_customer_id(self, order_id: str):
        data = self.graphql("query($id: ID!) { order(id: $id) { customer { id } } }", {"id": order_id})["order"] or {}
        return (data.get("customer") or {}).get("id")

    def payment_state(self, order_id: str) -> dict:
        data = self.graphql("query($id: ID!) { order(id: $id) { displayFinancialStatus totalReceivedSet { shopMoney { amount } } } }",
                            {"id": order_id})["order"]
        return {"status": data["displayFinancialStatus"],
                "received": Decimal(data["totalReceivedSet"]["shopMoney"]["amount"])}

    def record_deposit(self, order_id: str, amount: Decimal, currency: str = "MXN") -> bool:
        """Registra el anticipo como pago parcial.

        `amount` en orderCreateManualPayment solo funciona en tiendas Shopify Plus.
        Si Shopify lo rechaza, etiquetamos la orden y devolvemos False.
        """
        try:
            data = self.graphql(
                "mutation($id: ID!, $amount: MoneyInput, $name: String) {"
                " orderCreateManualPayment(id: $id, amount: $amount, paymentMethodName: $name) {"
                " order { id displayFinancialStatus } userErrors { field message code } } }",
                {"id": order_id, "amount": {"amount": str(amount), "currencyCode": currency},
                 "name": "CoDi"},
            )
            self._check(data["orderCreateManualPayment"])
            self.add_tags(order_id, [TAG_DEPOSIT_PAID])
            return True
        except ShopifyError as err:
            # No se traga el error: queda en CloudWatch para saber por qué Shopify no registró el anticipo.
            log.error("orderCreateManualPayment falló para %s (%s %s): %s", order_id, amount, currency, err)
            self.add_tags(order_id, [TAG_DEPOSIT_PAID])
            return False

    def cancel_and_restock(self, order_id: str, note: str) -> None:
        data = self.graphql(
            "mutation($orderId: ID!, $note: String) { orderCancel(orderId: $orderId, reason: OTHER,"
            " restock: true, notifyCustomer: true, staffNote: $note,"
            " refundMethod: { originalPaymentMethodsRefund: false }) {"
            " job { id } orderCancelUserErrors { field message code } } }",
            {"orderId": order_id, "note": note[:255]},
        )
        self._check(data["orderCancel"], "orderCancelUserErrors")
        self.add_tags(order_id, [TAG_EXPIRED])

    def add_tags(self, order_id: str, tags: List[str]) -> None:
        data = self.graphql(
            "mutation($id: ID!, $tags: [String!]!) { tagsAdd(id: $id, tags: $tags) { userErrors { message } } }",
            {"id": order_id, "tags": tags},
        )
        self._check(data["tagsAdd"])
