"""Lambda create_charge. Pendiente de implementar."""
import json


def handler(event, context):
    return {"statusCode": 200, "body": json.dumps({"ok": True, "lambda": "create_charge"})}
