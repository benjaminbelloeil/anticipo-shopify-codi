"""Acceso a DynamoDB. Una tabla: cobros, eventos procesados y búsqueda por orden."""
import time
from typing import Iterable, List, Optional

from .charges import Charge, Status

PENDING_INDEX = "pending-index"


class ChargeStore:
    def __init__(self, table):
        self._table = table

    @classmethod
    def from_name(cls, name: str) -> "ChargeStore":
        import boto3  # disponible en el runtime de Lambda
        return cls(boto3.resource("dynamodb").Table(name))

    def put(self, charge: Charge) -> None:
        item = charge.to_item()
        item.update(pk=f"CHARGE#{charge.charge_id}", sk="META",
                    order_pk=f"ORDER#{charge.shop}#{charge.order_id}")
        if charge.status == Status.PENDING:
            item["pending"] = "1"   # índice disperso: solo cobros pendientes
        if charge.shopify_synced is False:
            item["unsynced"] = "1"  # pagos que falta registrar en Shopify
        self._table.put_item(Item=item)

    def get(self, charge_id: str) -> Optional[Charge]:
        item = self._table.get_item(Key={"pk": f"CHARGE#{charge_id}", "sk": "META"}).get("Item")
        return Charge.from_item(item) if item else None

    def pending(self) -> List[Charge]:
        items, kwargs = [], {"IndexName": PENDING_INDEX,
                             "KeyConditionExpression": "pending = :p",
                             "ExpressionAttributeValues": {":p": "1"}}
        while True:
            page = self._table.query(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        return [Charge.from_item(i) for i in items]

    def unsynced(self) -> List[Charge]:
        items, kwargs = [], {"FilterExpression": "attribute_exists(unsynced)"}
        while True:
            page = self._table.scan(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        return [Charge.from_item(i) for i in items]

    def for_order(self, shop: str, order_id: str) -> List[Charge]:
        page = self._table.query(IndexName="order-index",
                                 KeyConditionExpression="order_pk = :o",
                                 ExpressionAttributeValues={":o": f"ORDER#{shop}#{order_id}"})
        return [Charge.from_item(i) for i in page.get("Items", [])]

    def recent(self, limit: int = 25) -> List[Charge]:
        """Cobros más recientes (scan acotado; suficiente para una tienda pequeña)."""
        items, kwargs = [], {"FilterExpression": "begins_with(pk, :p)",
                             "ExpressionAttributeValues": {":p": "CHARGE#"}}
        while True:
            page = self._table.scan(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page or len(items) >= 500:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        charges = [Charge.from_item(i) for i in items]
        return sorted(charges, key=lambda c: c.expires_at, reverse=True)[:limit]

    def all_charges(self) -> List[Charge]:
        """Todos los cobros de la tabla (para el borrado de datos de una tienda)."""
        items, kwargs = [], {"FilterExpression": "begins_with(pk, :p)",
                             "ExpressionAttributeValues": {":p": "CHARGE#"}}
        while True:
            page = self._table.scan(**kwargs)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        return [Charge.from_item(i) for i in items]

    def delete(self, charge_id: str) -> None:
        self._table.delete_item(Key={"pk": f"CHARGE#{charge_id}", "sk": "META"})

    def claim_event(self, event_id: str, ttl_days: int = 7) -> bool:
        """Registra un evento una sola vez. False si ya se había procesado."""
        from botocore.exceptions import ClientError
        try:
            self._table.put_item(
                Item={"pk": f"EVENT#{event_id}", "sk": "META", "ttl": int(time.time()) + ttl_days * 86400},
                ConditionExpression="attribute_not_exists(pk)",
            )
            return True
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def release_event(self, event_id: str) -> None:
        """Libera un evento reclamado cuyo procesamiento falló, para que el reintento corra."""
        self._table.delete_item(Key={"pk": f"EVENT#{event_id}", "sk": "META"})


class MemoryStore(ChargeStore):
    """Implementación en memoria para pruebas."""

    def __init__(self):
        self.charges = {}
        self.events = set()

    def put(self, charge: Charge) -> None:
        self.charges[charge.charge_id] = Charge.from_item(charge.to_item())

    def get(self, charge_id: str) -> Optional[Charge]:
        c = self.charges.get(charge_id)
        return Charge.from_item(c.to_item()) if c else None

    def pending(self) -> List[Charge]:
        return [self.get(k) for k, c in self.charges.items() if c.status == Status.PENDING]

    def unsynced(self) -> List[Charge]:
        return [self.get(k) for k, c in self.charges.items() if c.shopify_synced is False]

    def for_order(self, shop: str, order_id: str) -> List[Charge]:
        return [self.get(k) for k, c in self.charges.items() if c.shop == shop and c.order_id == order_id]

    def recent(self, limit: int = 25) -> List[Charge]:
        return sorted((self.get(k) for k in self.charges), key=lambda c: c.expires_at, reverse=True)[:limit]

    def all_charges(self) -> List[Charge]:
        return [self.get(k) for k in self.charges]

    def delete(self, charge_id: str) -> None:
        self.charges.pop(charge_id, None)

    def claim_event(self, event_id: str, ttl_days: int = 7) -> bool:
        if event_id in self.events:
            return False
        self.events.add(event_id)
        return True

    def release_event(self, event_id: str) -> None:
        self.events.discard(event_id)
