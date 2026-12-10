"""Corre cada minuto (EventBridge): recupera pagos sin webhook y vence cobros."""
import logging

from shared.wiring import build_service

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context, service=None):
    svc = service or build_service()
    results = svc.sweep()
    for t in results:
        log.info("cobro %s → %s", t.charge.charge_id, t.charge.status.value)
    return {"updated": len(results)}
