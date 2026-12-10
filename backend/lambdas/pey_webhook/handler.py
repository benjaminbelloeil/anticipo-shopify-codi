"""Webhook de pey: verifica la firma y aplica el pago al cobro y a la orden."""
import json
import logging

from shared import config
from shared.webhooks import InvalidSignature, verify_standard_webhook
from shared.wiring import build_service, raw_body, respond

log = logging.getLogger()
log.setLevel(logging.INFO)

PAYMENT_EVENTS = {"codi.qr.payment_received", "codi.pn.payment_received"}


def handler(event, context, service=None, settings=None):
    s = settings or config.load()
    body = raw_body(event)
    try:
        webhook_id = verify_standard_webhook(s.pey_webhook_secret, event.get("headers") or {}, body)
    except InvalidSignature as err:
        log.warning("webhook de pey rechazado: %s", err)
        return respond(401, {"error": "firma inválida"})

    payload = json.loads(body)
    if payload.get("type") not in PAYMENT_EVENTS:
        return respond(200, {"ignored": payload.get("type")})

    svc = service or build_service(s)
    if not svc.store.claim_event(f"pey:{webhook_id}"):
        return respond(200, {"duplicate": True})

    transition = svc.handle_pey_event(payload)
    if transition is None:
        log.warning("pago sin cobro conocido: %s", payload.get("transactionId"))
        return respond(200, {"unmatched": True})
    return respond(200, {"status": transition.charge.status.value})
