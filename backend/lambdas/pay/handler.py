"""GET /pay/{id}: página pública para pagar un cobro CoDi (QR); ?format=json para su estado."""
from shared.views import charge_json, html, template
from shared.wiring import build_service, respond


def handler(event, context, service=None):
    charge_id = ((event.get("pathParameters") or {}).get("id") or "").strip()
    wants_json = ((event.get("queryStringParameters") or {}).get("format") == "json")
    svc = service or build_service()
    charge = svc.store.get(charge_id) if charge_id.isalnum() else None
    if charge is None:
        return respond(404, {"error": "cobro no encontrado"}) if wants_json else html(404, "Cobro no encontrado")
    if wants_json:
        return respond(200, charge_json(charge))
    return html(200, template("pay.html", CHARGE_ID=charge.charge_id))
