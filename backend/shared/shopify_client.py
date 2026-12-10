"""Llamadas al Admin GraphQL API de Shopify."""
import json
from decimal import Decimal
from typing import List

from .http import Transport, urllib_transport

API_VERSION = "2026-10"

TAG_DEPOSIT_PAID = "anticipo-pagado"
TAG_ON_HOLD = "codi-monto-distinto"
TAG_BALANCE_EXPIRED = "codi-resto-vencido"
TAG_EXPIRED = "codi-vencido"


class ShopifyError(Exception):
    pass


class ShopifyClient:
    def __init__(self, shop: str, access_token: str, transport: Transport = urllib_transport):
        self._url = f"https://{shop}/admin/api/{API_VERSION}/graphql.json"
        self._token = access_token
        self._send = transport

    def graphql(self, query: str, variables: dict) -> dict:
        resp = self._send("POST", self._url, {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": self._token,
        }, json.dumps({"query": query, "variables": variables}).encode())
        if resp.status >= 400 or resp.body.get("errors"):
            raise ShopifyError(f"Shopify {resp.status}: {resp.body.get('errors') or resp.body}")
        return resp.body["data"]

    @staticmethod
    def _check(payload: dict, key: str = "userErrors") -> dict:
        errors = payload.get(key) or []
        if errors:
            raise ShopifyError("; ".join(e.get("message", str(e)) for e in errors))
        return payload

    def product_tags(self, order_id: str) -> List[set]:
        """Etiquetas del producto de cada línea de la orden."""
        data = self.graphql(
            "query($id: ID!) { order(id: $id) { lineItems(first: 100) { nodes { product { tags } } } } }",
            {"id": order_id},
        )
        nodes = data["order"]["lineItems"]["nodes"]
        return [set((n.get("product") or {}).get("tags") or []) for n in nodes]

    def mark_paid(self, order_id: str) -> None:
        data = self.graphql(
            "mutation($input: OrderMarkAsPaidInput!) { orderMarkAsPaid(input: $input) {"
            " order { id displayFinancialStatus } userErrors { field message } } }",
            {"input": {"id": order_id}},
        )
        self._check(data["orderMarkAsPaid"])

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
                 "name": "CoDi (anticipo)"},
            )
            self._check(data["orderCreateManualPayment"])
            self.add_tags(order_id, [TAG_DEPOSIT_PAID])
            return True
        except ShopifyError:
            self.add_tags(order_id, [TAG_DEPOSIT_PAID])
            return False

    def cancel_and_restock(self, order_id: str, note: str) -> None:
        data = self.graphql(
            "mutation($orderId: ID!, $note: String) { orderCancel(orderId: $orderId, reason: DECLINED,"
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
