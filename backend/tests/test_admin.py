import base64
import hashlib
import hmac
import json
from decimal import Decimal

import pytest

from fakes import make_service
from lambdas.admin import handler as admin
from lambdas.pay import handler as pay
from shared import session_token
from shared.charges import Kind, Status
from shared.config import Settings
from shared.service import BalanceError

SHOP = "demo.myshopify.com"
SETTINGS = Settings(table_name="t", pey_api_key="k", pey_webhook_secret="w", pey_base_url="u",
                    shopify_api_secret="secret", shopify_shop=SHOP, shopify_client_id="cid",
                    charge_expiration_seconds=1800, deposit_tag="anticipo", deposit_percent=50)
NOW = 1_800_000_000


def b64(obj) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


def token(secret="secret", **over):
    payload = {"iss": f"https://{SHOP}/admin", "dest": f"https://{SHOP}", "aud": "cid",
               "exp": NOW + 60, "nbf": NOW - 5, "iat": NOW - 5, "sub": "1"}
    payload.update(over)
    head = b64({"alg": "HS256", "typ": "JWT"})
    body = b64(payload)
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{base64.urlsafe_b64encode(sig).rstrip(b'=').decode()}"


def event(route, method="GET", tok=None, query=None, body=None):
    return {"pathParameters": {"proxy": route}, "httpMethod": method,
            "headers": {"Authorization": f"Bearer {tok or token()}", "Host": "api.example.com"},
            "requestContext": {"stage": "prod"}, "queryStringParameters": query,
            "body": json.dumps(body) if body is not None else None}


def paid_deposit(svc, order="gid://shopify/Order/7"):
    dep = svc.create_charge(order, "#1001", 1001, Kind.DEPOSIT, Decimal("500.00"))
    dep.status = Status.PAID
    svc.store.put(dep)
    return dep


def test_session_token_rejects_bad_signature_wrong_shop_and_expired():
    session_token.verify(token(), "cid", "secret", SHOP, now=NOW)
    for bad in (token(secret="otro"), token(dest="https://otra.myshopify.com"), token(exp=NOW - 100),
                token(aud="otra-app")):
        with pytest.raises(session_token.InvalidToken):
            session_token.verify(bad, "cid", "secret", SHOP, now=NOW)


def test_admin_requires_session_token():
    svc = make_service()
    ev = event("charges")
    ev["headers"] = {}
    assert admin.handler(ev, None, service=svc, settings=SETTINGS, now=NOW)["statusCode"] == 401


def test_app_home_is_served_without_token_and_has_client_id():
    resp = admin.handler({"pathParameters": {"proxy": "app"}, "httpMethod": "GET"}, None, settings=SETTINGS)
    assert resp["statusCode"] == 200 and 'content="cid"' in resp["body"]


def test_request_balance_charges_total_minus_deposit_and_is_idempotent():
    svc = make_service()
    paid_deposit(svc)
    resp = admin.handler(event("balance", "POST", body={"orderId": "gid://shopify/Order/7"}), None,
                         service=svc, settings=SETTINGS, now=NOW)
    charge = json.loads(resp["body"])["charge"]
    assert resp["statusCode"] == 200 and charge["kind"] == "BALANCE" and charge["amount"] == "500.00"
    assert charge["payUrl"] == f"https://api.example.com/prod/pay/{charge['id']}"
    assert any(call[0] == "pn" and call[2] == "5512345678" for call in svc.pey.calls)
    again = admin.handler(event("balance", "POST", body={"orderId": "7"}), None,
                          service=svc, settings=SETTINGS, now=NOW)
    assert json.loads(again["body"])["charge"]["id"] == charge["id"]


def test_balance_needs_paid_deposit():
    svc = make_service()
    with pytest.raises(BalanceError):
        svc.request_balance("gid://shopify/Order/7")
    resp = admin.handler(event("balance", "POST", body={"orderId": "7"}), None,
                         service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 409


def test_paid_balance_marks_order_paid():
    svc = make_service()
    paid_deposit(svc)
    bal = svc.request_balance("gid://shopify/Order/7")
    t = svc.handle_pey_event({"amount": "500.00", "metadata": {"chargeId": bal.charge_id}})
    assert t.charge.status == Status.PAID
    assert ("mark_paid", "gid://shopify/Order/7") in svc.shopify.calls


def test_order_route_lists_charges():
    svc = make_service()
    paid_deposit(svc)
    resp = admin.handler(event("order", query={"id": "gid://shopify/Order/7"}), None,
                         service=svc, settings=SETTINGS, now=NOW)
    assert [c["kind"] for c in json.loads(resp["body"])["charges"]] == ["DEPOSIT"]


def test_pay_page_html_and_json():
    svc = make_service()
    c = svc.create_charge("gid://shopify/Order/9", "#1009", 1009, Kind.FULL, Decimal("10.00"))
    page = pay.handler({"pathParameters": {"id": c.charge_id}}, None, service=svc)
    assert page["statusCode"] == 200 and c.charge_id in page["body"] and "{{" not in page["body"]
    data = json.loads(pay.handler({"pathParameters": {"id": c.charge_id},
                                   "queryStringParameters": {"format": "json"}}, None, service=svc)["body"])
    assert data["status"] == "PENDING" and data["qrString"] == "codi://fake"
    assert pay.handler({"pathParameters": {"id": "nope!"}}, None, service=svc)["statusCode"] == 404


CUSTOMER = "gid://shopify/Customer/55"


def test_customer_can_request_balance_for_own_order():
    svc = make_service()
    paid_deposit(svc)
    svc.shopify.customer_id = CUSTOMER
    resp = admin.handler(event("customer/balance", "POST", tok=token(sub=CUSTOMER), body={"orderId": "gid://shopify/Order/7"}),
                         None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["charge"]["kind"] == "BALANCE"
    resp = admin.handler(event("customer/order", tok=token(sub=CUSTOMER), query={"id": "gid://shopify/Order/7"}),
                         None, service=svc, settings=SETTINGS, now=NOW)
    assert {c["kind"] for c in json.loads(resp["body"])["charges"]} == {"DEPOSIT", "BALANCE"}


def test_customer_cannot_touch_someone_elses_order():
    svc = make_service()
    paid_deposit(svc)
    svc.shopify.customer_id = "gid://shopify/Customer/99"
    resp = admin.handler(event("customer/balance", "POST", tok=token(sub=CUSTOMER), body={"orderId": "gid://shopify/Order/7"}),
                         None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 403


def test_customer_token_cannot_use_merchant_routes():
    svc = make_service()
    resp = admin.handler(event("charges", tok=token(sub=CUSTOMER)), None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 403


def test_merchant_token_cannot_use_customer_routes():
    svc = make_service()
    resp = admin.handler(event("customer/order", query={"id": "7"}), None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 403


def test_session_token_accepts_millisecond_timestamps():
    session_token.verify(token(exp=(NOW + 60) * 1000, nbf=(NOW - 5) * 1000, iat=(NOW - 5) * 1000), "cid", "secret", SHOP, now=NOW)


def test_customer_account_token_without_sub_can_read_its_order():
    svc = make_service()
    paid_deposit(svc)
    tok = token(sub=None, iss=f"https://{SHOP}/checkouts")
    resp = admin.handler(event("customer/order", tok=tok, query={"id": "gid://shopify/Order/7"}), None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 200
    resp = admin.handler(event("charges", tok=tok), None, service=svc, settings=SETTINGS, now=NOW)
    assert resp["statusCode"] == 403
