"""Modelo de cobro y máquina de estados, sin dependencias de AWS ni de red."""
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import List, Optional

CENT = Decimal("0.01")


RETENTION_DAYS = 90


class Kind(str, Enum):
    FULL = "FULL"          # pago total de la orden
    DEPOSIT = "DEPOSIT"    # anticipo al ordenar
    BALANCE = "BALANCE"    # resto después del anticipo


class Status(str, Enum):
    PENDING = "PENDING"
    PAID = "PAID"
    EXPIRED = "EXPIRED"
    ON_HOLD = "ON_HOLD"    # se pagó un monto distinto al esperado


class Action(str, Enum):
    MARK_ORDER_PAID = "MARK_ORDER_PAID"
    RECORD_DEPOSIT = "RECORD_DEPOSIT"
    HOLD_ORDER = "HOLD_ORDER"
    CANCEL_AND_RESTOCK = "CANCEL_AND_RESTOCK"
    TAG_DEPOSIT_EXPIRED_BALANCE = "TAG_BALANCE_EXPIRED"


@dataclass
class Charge:
    charge_id: str
    shop: str
    order_id: str          # gid://shopify/Order/...
    order_name: str
    kind: Kind
    amount: Decimal
    expires_at: int        # epoch en segundos
    status: Status = Status.PENDING
    pey_qr_id: Optional[str] = None
    pey_transaction_id: Optional[str] = None
    pey_link_id: Optional[str] = None
    pey_link_url: Optional[str] = None
    qr_string: Optional[str] = None
    paid_amount: Optional[Decimal] = None
    paid_at: Optional[int] = None
    shopify_synced: Optional[bool] = None   # False: el pago no se pudo registrar en Shopify; el sweeper reintenta
    sync_error: Optional[str] = None
    sync_attempts: Optional[int] = None
    sync_at: Optional[int] = None

    def to_item(self) -> dict:
        item = {k: v for k, v in asdict(self).items() if v is not None}
        item["kind"] = self.kind.value
        item["status"] = self.status.value
        item["amount"] = str(self.amount)
        if self.paid_amount is not None:
            item["paid_amount"] = str(self.paid_amount)
        # DynamoDB borra el registro 90 días después de que vence el cobro.
        item["ttl"] = int(self.expires_at) + RETENTION_DAYS * 86400
        return item

    @classmethod
    def from_item(cls, item: dict) -> "Charge":
        data = dict(item)
        data["kind"] = Kind(data["kind"])
        data["status"] = Status(data["status"])
        data["amount"] = Decimal(str(data["amount"]))
        if data.get("paid_amount") is not None:
            data["paid_amount"] = Decimal(str(data["paid_amount"]))
        for key in ("expires_at", "paid_at"):
            if data.get(key) is not None:
                data[key] = int(data[key])
        known = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in data.items() if k in known})


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def split_deposit(total: Decimal, percent: int) -> tuple:
    """Divide un total en (anticipo, resto). El anticipo se redondea al centavo."""
    if not 0 < percent < 100:
        raise ValueError("el porcentaje de anticipo debe estar entre 1 y 99")
    deposit = money(total * Decimal(percent) / Decimal(100))
    return deposit, money(total) - deposit


@dataclass
class Transition:
    charge: Charge
    actions: List[Action] = field(default_factory=list)
    changed: bool = True


def apply_payment(charge: Charge, paid: Decimal, paid_at: int) -> Transition:
    """Aplica un pago recibido de pey. Idempotente: un cobro ya resuelto no cambia."""
    if charge.status in (Status.PAID, Status.ON_HOLD):
        return Transition(charge, [], changed=False)
    charge.paid_amount = money(paid)
    charge.paid_at = paid_at
    if charge.paid_amount != money(charge.amount):
        charge.status = Status.ON_HOLD
        return Transition(charge, [Action.HOLD_ORDER])
    # Un pago que llega tarde sigue contando: el dinero ya está en la cuenta.
    charge.status = Status.PAID
    if charge.kind == Kind.DEPOSIT:
        return Transition(charge, [Action.RECORD_DEPOSIT])
    return Transition(charge, [Action.MARK_ORDER_PAID])


def apply_expiry(charge: Charge, now: int) -> Transition:
    """Vence un cobro pendiente cuya vigencia ya pasó."""
    if charge.status != Status.PENDING or now < charge.expires_at:
        return Transition(charge, [], changed=False)
    charge.status = Status.EXPIRED
    if charge.kind == Kind.BALANCE:
        # El cliente ya dejó un anticipo: no se cancela, se avisa al comercio.
        return Transition(charge, [Action.TAG_DEPOSIT_EXPIRED_BALANCE])
    return Transition(charge, [Action.CANCEL_AND_RESTOCK])
