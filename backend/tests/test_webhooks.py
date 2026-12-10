import base64
import hashlib
import hmac

import pytest

from shared.webhooks import InvalidSignature, verify_shopify_hmac, verify_standard_webhook

SECRET = "whsec_" + base64.b64encode(b"super-secret-key-1234567890").decode()


def sign(msg_id, ts, body):
    key = base64.b64decode(SECRET[6:])
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": msg_id, "webhook-timestamp": str(ts), "webhook-signature": f"v1,{sig}"}


def test_valid_signature_returns_id():
    body = b'{"type":"codi.qr.payment_received"}'
    assert verify_standard_webhook(SECRET, sign("msg_1", 1000, body), body, now=1000) == "msg_1"


def test_accepts_any_of_several_signatures_and_mixed_case_headers():
    body = b"{}"
    h = sign("msg_2", 1000, body)
    headers = {"Webhook-Id": h["webhook-id"], "Webhook-Timestamp": h["webhook-timestamp"],
               "Webhook-Signature": "v1,bm9wZQ== " + h["webhook-signature"]}
    assert verify_standard_webhook(SECRET, headers, body, now=1000) == "msg_2"


def test_tampered_body_rejected():
    h = sign("msg_3", 1000, b'{"amount":1}')
    with pytest.raises(InvalidSignature):
        verify_standard_webhook(SECRET, h, b'{"amount":999}', now=1000)


def test_old_timestamp_rejected():
    body = b"{}"
    with pytest.raises(InvalidSignature):
        verify_standard_webhook(SECRET, sign("msg_4", 1000, body), body, now=1000 + 301)


def test_missing_headers_rejected():
    with pytest.raises(InvalidSignature):
        verify_standard_webhook(SECRET, {}, b"{}", now=1000)


def test_shopify_hmac():
    body = b'{"id":1}'
    good = base64.b64encode(hmac.new(b"shpss", body, hashlib.sha256).digest()).decode()
    verify_shopify_hmac("shpss", body, good)
    with pytest.raises(InvalidSignature):
        verify_shopify_hmac("shpss", body, "bad")
    with pytest.raises(InvalidSignature):
        verify_shopify_hmac("shpss", body, None)
