import base64
import hashlib
import hmac
import json
from decimal import Decimal

from shared.config import Settings
from shared.charges import Status

from fakes import make_service
from test_webhooks import SECRET, sign
from lambdas.create_charge import handler as create_charge
from lambdas.pey_webhook import handler as pey_webhook
from lambdas.status import handler as status

SETTINGS = Settings("t", "k", SECRET, "https://api.pey.mx", "shpss", "demo.myshopify.com", "client-id", 1800, "anticipo", 50)


def shopify_event(order, webhook_id="w1"):
    body = json.dumps(order).encode()
    sig = base64.b64encode(hmac.new(b"shpss", body, hashlib.sha256).digest()).decode()
    return {"body": body.decode(), "headers": {"X-Shopify-Hmac-Sha256": sig, "X-Shopify-Webhook-Id": webhook_id}}


ORDER = {"id": 42, "admin_graphql_api_id": "gid://shopify/Order/42", "name": "#1001", "order_number": 1001,
         "total_price": "1000.00", "payment_gateway_names": ["CoDi (sin comisión)"],
         "billing_address": {"phone": "+52 55 1234 5678"}}


def test_orders_create_full_flow_to_paid():
    svc = make_service()
    resp = create_charge.handler(shopify_event(ORDER), None, service=svc, settings=SETTINGS)
    assert resp["statusCode"] == 200
    charge_id = json.loads(resp["body"])["chargeId"]
    assert [c[0] for c in svc.pey.calls] == ["qr", "pn"]
    assert svc.pey.calls[1][2] == "5512345678"

    body = json.dumps({"type": "codi.qr.payment_received", "amount": 1000,
                       "metadata": {"chargeId": charge_id}, "datePaid": 1}).encode()
    import time
    headers = sign("evt_1", int(time.time()), body)
    resp = pey_webhook.handler({"body": body.decode(), "headers": headers}, None, service=svc, settings=SETTINGS)
    assert json.loads(resp["body"]) == {"status": "PAID"}
    resp = pey_webhook.handler({"body": body.decode(), "headers": headers}, None, service=svc, settings=SETTINGS)
    assert json.loads(resp["body"]) == {"duplicate": True}

    st = json.loads(status.handler({"queryStringParameters": {"order": "42"}}, None, service=svc)["body"])
    assert st["charges"][0]["status"] == "PAID" and st["charges"][0]["qrString"] is None
    ident = {"queryStringParameters": {"order": "gid://shopify/OrderIdentity/42"}}
    assert json.loads(status.handler(ident, None, service=svc)["body"])["charges"][0]["status"] == "PAID"


def test_deposit_product_charges_percentage():
    svc = make_service(tags=[{"anticipo"}, set()])
    create_charge.handler(shopify_event(ORDER), None, service=svc, settings=SETTINGS)
    assert svc.pey.calls[0][1] == Decimal("500.00")


def test_bad_shopify_signature_rejected():
    svc = make_service()
    event = shopify_event(ORDER)
    event["headers"]["X-Shopify-Hmac-Sha256"] = "bad"
    assert create_charge.handler(event, None, service=svc, settings=SETTINGS)["statusCode"] == 401
    assert svc.pey.calls == []


def test_non_codi_orders_and_duplicate_webhooks_skipped():
    svc = make_service()
    other = dict(ORDER, payment_gateway_names=["shopify_payments"])
    assert "skipped" in create_charge.handler(shopify_event(other), None, service=svc, settings=SETTINGS)["body"]
    create_charge.handler(shopify_event(ORDER, "w9"), None, service=svc, settings=SETTINGS)
    create_charge.handler(shopify_event(ORDER, "w9"), None, service=svc, settings=SETTINGS)
    assert len([c for c in svc.pey.calls if c[0] == "qr"]) == 1


def test_bad_pey_signature_rejected():
    resp = pey_webhook.handler({"body": "{}", "headers": {}}, None, service=make_service(), settings=SETTINGS)
    assert resp["statusCode"] == 401


def test_failed_charge_releases_claim_so_shopify_retry_works():
    import pytest
    svc = make_service()
    real_qr = svc.pey.create_qr

    def boom(*a, **k):
        raise RuntimeError("pey caído")
    svc.pey.create_qr = boom
    with pytest.raises(RuntimeError):
        create_charge.handler(shopify_event(ORDER, "w7"), None, service=svc, settings=SETTINGS)

    svc.pey.create_qr = real_qr
    resp = create_charge.handler(shopify_event(ORDER, "w7"), None, service=svc, settings=SETTINGS)
    assert "chargeId" in json.loads(resp["body"])
