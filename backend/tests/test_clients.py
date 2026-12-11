import json
from decimal import Decimal

import pytest

from shared.http import Response
from shared.pey_client import PeyClient, PeyError
from shared.shopify_client import ShopifyClient


class Recorder:
    def __init__(self, *responses):
        self.requests, self.responses = [], list(responses)

    def __call__(self, method, url, headers, data):
        self.requests.append((method, url, headers, json.loads(data) if data else None))
        return self.responses.pop(0)


def test_pey_create_qr_request_shape():
    rec = Recorder(Response(201, {"id": "idc", "qrString": "x"}))
    PeyClient("key", transport=rec).create_qr(Decimal("10.005"), "C" * 60, 600, "1001", {"chargeId": "c"})
    method, url, headers, body = rec.requests[0]
    assert (method, url) == ("POST", "https://api.pey.mx/codi/qr")
    assert headers["Authorization"] == "Bearer key"
    assert body == {"amount": 10.01, "concept": "C" * 40, "expiration": 600, "numRef": "1001",
                    "metadata": {"chargeId": "c"}}


def test_pey_push_enforces_min_expiration_and_errors_raise():
    rec = Recorder(Response(200, {"transactionId": "t"}), Response(429, {"message": "slow down"}))
    client = PeyClient("key", transport=rec)
    client.create_push(Decimal("1"), "5512345678", "x", 60, "1", {})
    assert rec.requests[0][3]["expiration"] == 360
    with pytest.raises(PeyError) as err:
        client.get_transaction("t")
    assert err.value.status == 429


def test_shopify_deposit_falls_back_to_tag_when_partial_amount_not_allowed():
    rec = Recorder(
        Response(200, {"data": {"orderCreateManualPayment": {"order": None,
                  "userErrors": [{"message": "Shopify Plus required"}]}}}),
        Response(200, {"data": {"tagsAdd": {"userErrors": []}}}),
    )
    ok = ShopifyClient("demo.myshopify.com", "tok", transport=rec).record_deposit("gid://shopify/Order/1", Decimal("5"))
    assert ok is False
    assert rec.requests[1][3]["variables"]["tags"] == ["anticipo-pagado"]
    assert rec.requests[0][1] == "https://demo.myshopify.com/admin/api/2026-10/graphql.json"


def test_shopify_deposit_failure_is_logged_with_full_error(caplog):
    rec = Recorder(
        Response(200, {"data": {"orderCreateManualPayment": {"order": None,
                  "userErrors": [{"field": ["amount"], "code": "INVALID", "message": "Shopify Plus required"}]}}}),
        Response(200, {"data": {"tagsAdd": {"userErrors": []}}}),
    )
    with caplog.at_level("ERROR"):
        ShopifyClient("d", "t", transport=rec).record_deposit("gid://shopify/Order/9", Decimal("0.01"))
    assert "orderCreateManualPayment" in caplog.text and "Shopify Plus required" in caplog.text and "INVALID" in caplog.text


def test_shopify_user_errors_raise():
    rec = Recorder(Response(200, {"data": {"orderMarkAsPaid": {"userErrors": [{"message": "nope"}]}}}))
    with pytest.raises(Exception, match="nope"):
        ShopifyClient("d", "t", transport=rec).mark_paid("gid://shopify/Order/1")


def test_client_credentials_token_is_cached_and_refreshed():
    from shared.shopify_client import ClientCredentialsToken
    now = [1000.0]
    rec = Recorder(Response(200, {"access_token": "t1", "expires_in": 86399}),
                   Response(200, {"access_token": "t2", "expires_in": 86399}))
    sent = []

    def transport(method, url, headers, data):
        sent.append((url, headers["Content-Type"], data.decode()))
        return rec.responses.pop(0)

    tok = ClientCredentialsToken("demo.myshopify.com", "cid", "sec", transport=transport, clock=lambda: now[0])
    assert tok() == "t1" and tok() == "t1"
    assert sent[0][0] == "https://demo.myshopify.com/admin/oauth/access_token"
    assert "grant_type=client_credentials" in sent[0][2] and "client_id=cid" in sent[0][2]
    now[0] += 86399 - 200
    assert tok() == "t2"


def test_client_credentials_error_raises():
    from shared.shopify_client import ClientCredentialsToken, ShopifyError
    tok = ClientCredentialsToken("d", "c", "s", transport=lambda *a: Response(400, {"error": "shop_not_permitted"}))
    with pytest.raises(ShopifyError, match="shop_not_permitted"):
        tok()
