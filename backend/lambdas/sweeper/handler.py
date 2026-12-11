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
    retried = svc.retry_unsynced()
    for c in retried:
        log.info("reintento Shopify %s → %s", c.charge_id, "ok" if c.shopify_synced else c.sync_error)
    return {"updated": len(results), "resynced": len([c for c in retried if c.shopify_synced])}
