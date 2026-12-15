"""Webhooks obligatorios de privacidad de Shopify."""
import base64
import hashlib
import hmac
import json

from fakes import make_service
from test_handlers import ORDER, SETTINGS, shopify_event
from lambdas.compliance import handler as compliance
from lambdas.create_charge import handler as create_charge


def compliance_event(topic, payload, secret=b"shpss"):
    body = json.dumps(payload).encode()
    sig = base64.b64encode(hmac.new(secret, body, hashlib.sha256).digest()).decode()
    return {"body": body.decode(), "headers": {"X-Shopify-Hmac-Sha256": sig, "X-Shopify-Topic": topic}}


def service_with_charge():
    svc = make_service()
    create_charge.handler(shopify_event(ORDER), None, service=svc, settings=SETTINGS)
    assert len(svc.store.all_charges()) == 1
    return svc


def test_bad_signature_is_rejected():
    svc = service_with_charge()
    event = compliance_event("shop/redact", {"shop_domain": "demo.myshopify.com"}, secret=b"otro")
    resp = compliance.handler(event, None, service=svc, settings=SETTINGS)
    assert resp["statusCode"] == 401
    assert len(svc.store.all_charges()) == 1


def test_data_request_returns_200_without_touching_data():
    svc = service_with_charge()
    event = compliance_event("customers/data_request",
                             {"shop_domain": "demo.myshopify.com", "orders_requested": [42]})
    resp = compliance.handler(event, None, service=svc, settings=SETTINGS)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["personalData"] is False
    assert len(svc.store.all_charges()) == 1


def test_customer_redact_deletes_only_that_customers_orders():
    svc = service_with_charge()
    other = make_service()  # misma tienda, otro pedido que no se redacta
    resp = compliance.handler(compliance_event("customers/redact",
                                               {"shop_domain": "demo.myshopify.com", "orders_to_redact": [999]}),
                              None, service=svc, settings=SETTINGS)
    assert json.loads(resp["body"])["deleted"] == 0
    resp = compliance.handler(compliance_event("customers/redact",
                                               {"shop_domain": "demo.myshopify.com", "orders_to_redact": [42]}),
                              None, service=svc, settings=SETTINGS)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["deleted"] == 1
    assert svc.store.all_charges() == []
    assert other.store.all_charges() == []


def test_shop_redact_deletes_all_charges_of_the_shop():
    svc = service_with_charge()
    resp = compliance.handler(compliance_event("shop/redact", {"shop_domain": "demo.myshopify.com"}),
                              None, service=svc, settings=SETTINGS)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["deleted"] == 1
    assert svc.store.all_charges() == []
