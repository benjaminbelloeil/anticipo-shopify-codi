"""Orquestación: crear cobros, aplicar pagos y vencimientos, y actualizar Shopify."""
import time
import uuid
from decimal import Decimal
from typing import Iterable, List, Optional

from .charges import Action, Charge, Kind, Status, Transition, apply_expiry, apply_payment, money, split_deposit
from .pey_client import PeyClient
from .shopify_client import TAG_BALANCE_EXPIRED, TAG_ON_HOLD, ShopifyClient
from .store import ChargeStore

CODI_GATEWAY_HINT = "codi"


def is_codi_order(order: dict) -> bool:
    names = order.get("payment_gateway_names") or []
    return any(CODI_GATEWAY_HINT in (n or "").lower() for n in names)


def plan_amounts(total: Decimal, line_tags: Iterable[set], deposit_tag: str, percent: int) -> List[tuple]:
    """Devuelve [(Kind, monto)] del primer cobro. Con anticipo, solo el DEPOSIT se cobra al ordenar."""
    if any(deposit_tag in tags for tags in line_tags):
        deposit, _balance = split_deposit(total, percent)
        return [(Kind.DEPOSIT, deposit)]
    return [(Kind.FULL, money(total))]


def concept_for(order_name: str, kind: Kind) -> str:
    label = {Kind.FULL: "Pedido", Kind.DEPOSIT: "Anticipo", Kind.BALANCE: "Resto"}[kind]
    return f"{label} {order_name}"[:40]


def num_ref_for(order_number) -> str:
    digits = "".join(ch for ch in str(order_number) if ch.isdigit())[-7:]
    return digits or "0"


class Service:
    def __init__(self, store: ChargeStore, pey: PeyClient, shopify: ShopifyClient, shop: str,
                 expiration: int, clock=time.time):
        self.store, self.pey, self.shopify, self.shop = store, pey, shopify, shop
        self.expiration = expiration
        self.clock = clock

    # ---- creación -------------------------------------------------------
    def create_charge(self, order_id: str, order_name: str, order_number, kind: Kind,
                      amount: Decimal, phone: Optional[str] = None) -> Charge:
        now = int(self.clock())
        charge = Charge(charge_id=uuid.uuid4().hex, shop=self.shop, order_id=order_id,
                        order_name=order_name, kind=kind, amount=money(amount),
                        expires_at=now + self.expiration)
        metadata = {"chargeId": charge.charge_id, "shop": self.shop, "order": order_name}
        concept, ref = concept_for(order_name, kind), num_ref_for(order_number)
        qr = self.pey.create_qr(charge.amount, concept, self.expiration, ref, metadata)
        charge.pey_qr_id, charge.qr_string = qr.get("id"), qr.get("qrString")
        if phone:
            pn = self.pey.create_push(charge.amount, phone, concept, self.expiration, ref, metadata)
            charge.pey_transaction_id = pn.get("transactionId")
        self.store.put(charge)
        return charge

    def create_balance_charge(self, deposit: Charge, total: Decimal) -> Charge:
        balance = money(total) - deposit.amount
        return self.create_charge(deposit.order_id, deposit.order_name, deposit.order_name,
                                  Kind.BALANCE, balance)

    # ---- eventos de pey -------------------------------------------------
    def handle_pey_event(self, event: dict) -> Optional[Transition]:
        charge_id = (event.get("metadata") or {}).get("chargeId")
        if not charge_id:
            return None
        charge = self.store.get(charge_id)
        if charge is None:
            return None
        paid_at = int(event.get("datePaid") or self.clock())
        transition = apply_payment(charge, Decimal(str(event.get("amount", 0))), paid_at)
        if event.get("transactionId"):
            charge.pey_transaction_id = event["transactionId"]
        if transition.changed:
            self.store.put(charge)
            self._run(transition)
        return transition

    # ---- barrido periódico ----------------------------------------------
    def sweep(self) -> List[Transition]:
        """Revisa cobros pendientes: recupera pagos sin webhook y vence los expirados."""
        now = int(self.clock())
        pending = self.store.pending()
        paid = self._paid_in_pey({c.charge_id for c in pending}) if pending else {}
        results = []
        for charge in pending:
            if charge.charge_id in paid:
                tx = paid[charge.charge_id]
                t = apply_payment(charge, Decimal(str(tx.get("amount", 0))), int(tx.get("datePaid") or now))
            else:
                t = apply_expiry(charge, now)
            if t.changed:
                self.store.put(charge)
                self._run(t)
                results.append(t)
        return results

    def _paid_in_pey(self, wanted: set, max_pages: int = 5) -> dict:
        """Busca en las transacciones recientes de pey las que pertenecen a cobros pendientes."""
        found, token = {}, None
        for _ in range(max_pages):
            page = self.pey.list_transactions(token)
            for tx in page.get("items", []):
                cid = (tx.get("metadata") or {}).get("chargeId")
                if tx.get("status") == "PAID" and cid in wanted:
                    found[cid] = tx
            token = page.get("nextToken")
            if not token or len(found) == len(wanted):
                break
        return found

    # ---- efectos en Shopify ---------------------------------------------
    def _run(self, t: Transition) -> None:
        c = t.charge
        for action in t.actions:
            if action == Action.MARK_ORDER_PAID:
                self.shopify.mark_paid(c.order_id)
            elif action == Action.RECORD_DEPOSIT:
                self.shopify.record_deposit(c.order_id, c.amount)
            elif action == Action.HOLD_ORDER:
                self.shopify.add_tags(c.order_id, [TAG_ON_HOLD])
            elif action == Action.CANCEL_AND_RESTOCK:
                self.shopify.cancel_and_restock(c.order_id, f"Cobro CoDi {c.charge_id} venció sin pago")
            elif action == Action.TAG_DEPOSIT_EXPIRED_BALANCE:
                self.shopify.add_tags(c.order_id, [TAG_BALANCE_EXPIRED])
