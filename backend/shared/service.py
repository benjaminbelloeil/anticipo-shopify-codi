"""Orquestación: crear cobros, aplicar pagos y vencimientos, y actualizar Shopify."""
import time
import uuid
from decimal import Decimal
from typing import Iterable, List, Optional

from .charges import Action, Charge, Kind, Status, Transition, apply_expiry, apply_payment, money, split_deposit
import logging

from .pey_client import PeyClient, PeyError
from .shopify_client import TAG_BALANCE_EXPIRED, TAG_ON_HOLD, ShopifyClient
from .store import ChargeStore

CODI_GATEWAY_HINT = "codi"


def charge_id_of(obj: dict) -> Optional[str]:
    """pey devuelve nuestro metadata dentro de metadata.externalMetadata (o directo en metadata)."""
    meta = obj.get("metadata") or {}
    return (meta.get("externalMetadata") or {}).get("chargeId") or meta.get("chargeId")


def is_codi_order(order: dict) -> bool:
    names = order.get("payment_gateway_names") or []
    return any(CODI_GATEWAY_HINT in (n or "").lower() for n in names)


def deposit_rule(tags: set, deposit_tag: str, default_percent: int) -> Optional[tuple]:
    """Lee la regla de anticipo de las etiquetas de un producto.

    `anticipo`        -> porcentaje por defecto de la tienda
    `anticipo-30pct`  -> 30% del total
    `anticipo-500`    -> monto fijo de $500 MXN
    """
    best = None
    for tag in tags:
        t = tag.strip().lower()
        if t == deposit_tag:
            rule = ("pct", Decimal(default_percent))
        elif t.startswith(deposit_tag + "-"):
            value = t[len(deposit_tag) + 1:]
            try:
                rule = ("pct", Decimal(value[:-3])) if value.endswith("pct") else ("flat", Decimal(value))
            except ArithmeticError:
                continue
        else:
            continue
        best = best or rule
    return best


def plan_amounts(total: Decimal, line_tags: Iterable[set], deposit_tag: str, percent: int) -> List[tuple]:
    """Devuelve [(Kind, monto)] del primer cobro. Con anticipo, solo el DEPOSIT se cobra al ordenar.

    Si varias líneas piden anticipo, se usa la primera regla encontrada. Un monto fijo se
    suma por cada línea que lo pide. Si el anticipo cubre todo el total, se cobra completo.
    """
    total = money(total)
    flat, pct = Decimal(0), None
    for tags in line_tags:
        rule = deposit_rule(tags, deposit_tag, percent)
        if rule is None:
            continue
        if rule[0] == "flat":
            flat += rule[1]
        elif pct is None:
            pct = int(rule[1])
    if flat == 0 and pct is None:
        return [(Kind.FULL, total)]
    deposit = money(flat) if flat else split_deposit(total, pct)[0]
    if deposit <= 0 or deposit >= total:
        return [(Kind.FULL, total)]
    return [(Kind.DEPOSIT, deposit)]


def concept_for(order_name: str, kind: Kind) -> str:
    label = {Kind.FULL: "Pedido", Kind.DEPOSIT: "Anticipo", Kind.BALANCE: "Resto"}[kind]
    return f"{label} {order_name}"[:40]


def num_ref_for(order_number) -> str:
    digits = "".join(ch for ch in str(order_number) if ch.isdigit())[-7:]
    return digits or "0"


class BalanceError(Exception):
    """El resto no se puede cobrar (sin anticipo pagado, ya pagado, sin saldo)."""


def phone_digits(phone: Optional[str]) -> Optional[str]:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else None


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
            # La notificación push es opcional: si el teléfono no tiene CoDi, el cliente paga con el QR.
            try:
                pn = self.pey.create_push(charge.amount, phone, concept, self.expiration, ref, metadata)
                charge.pey_transaction_id = pn.get("transactionId")
            except PeyError as err:
                logging.getLogger().warning("push CoDi no enviado para %s, queda el QR: %s", order_name, err)
        self.store.put(charge)
        return charge

    def create_balance_charge(self, deposit: Charge, total: Decimal) -> Charge:
        balance = money(total) - deposit.amount
        return self.create_charge(deposit.order_id, deposit.order_name, deposit.order_name,
                                  Kind.BALANCE, balance)

    def request_balance(self, order_id: str) -> Charge:
        """Cobra el resto de una orden cuyo anticipo ya se pagó. Idempotente."""
        charges = self.store.for_order(self.shop, order_id)
        deposit = next((c for c in charges if c.kind == Kind.DEPOSIT and c.status == Status.PAID), None)
        if deposit is None:
            raise BalanceError("El anticipo de esta orden todavía no está pagado.")
        now = int(self.clock())
        for c in charges:
            if c.kind != Kind.BALANCE:
                continue
            if c.status == Status.PAID:
                raise BalanceError("El resto de esta orden ya está pagado.")
            if c.status == Status.PENDING and c.expires_at > now:
                return c  # ya hay un cobro vigente: no se duplica
        summary = self.shopify.order_summary(order_id)
        balance = money(summary["total"]) - deposit.amount
        if balance <= 0:
            raise BalanceError("Esta orden no tiene saldo pendiente.")
        return self.create_charge(order_id, deposit.order_name, deposit.order_name, Kind.BALANCE,
                                  balance, phone=phone_digits(summary.get("phone")))

    # ---- eventos de pey -------------------------------------------------
    def handle_pey_event(self, event: dict) -> Optional[Transition]:
        charge_id = charge_id_of(event)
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
                cid = charge_id_of(tx)
                if tx.get("status") == "PAID" and cid in wanted:
                    found[cid] = tx
            token = page.get("nextToken")
            if not token or len(found) == len(wanted):
                break
        return found

    # ---- efectos en Shopify ---------------------------------------------
    MAX_SYNC_ATTEMPTS = 10

    def _sync_payment(self, c: Charge, action: Action) -> None:
        """Registra en Shopify un cobro pagado. Si falla, lo marca para que el sweeper reintente."""
        try:
            if action == Action.MARK_ORDER_PAID:
                self.shopify.mark_paid(c.order_id)
            elif not self.shopify.record_deposit(c.order_id, c.amount):
                raise RuntimeError("Shopify no registró el anticipo")
            c.shopify_synced, c.sync_error = True, None
        except Exception as err:  # noqa: BLE001 - el pago ya ocurrió; no se pierde, se reintenta
            logging.getLogger().error("no se pudo registrar en Shopify el cobro %s: %s", c.charge_id, err)
            c.shopify_synced, c.sync_error = False, str(err)[:500]
        c.sync_attempts = (c.sync_attempts or 0) + 1
        c.sync_at = int(self.clock())
        self.store.put(c)

    def retry_unsynced(self) -> List[Charge]:
        """Reintenta registrar en Shopify los cobros pagados que fallaron, con espera creciente e idempotencia."""
        now, done = int(self.clock()), []
        for c in self.store.unsynced():
            attempts = c.sync_attempts or 0
            if attempts >= self.MAX_SYNC_ATTEMPTS:
                continue
            if now - (c.sync_at or 0) < 60 * 2 ** min(attempts - 1, 5):
                continue
            action = Action.RECORD_DEPOSIT if c.kind == Kind.DEPOSIT else Action.MARK_ORDER_PAID
            try:
                state = self.shopify.payment_state(c.order_id)
            except Exception:  # noqa: BLE001
                state = None
            already = state and (
                Decimal(str(state.get("received") or 0)) >= c.amount if action == Action.RECORD_DEPOSIT
                else state.get("status") == "PAID")
            if already:
                c.shopify_synced, c.sync_error, c.sync_at = True, None, now
                self.store.put(c)
            else:
                self._sync_payment(c, action)
            done.append(c)
        return done

    def _run(self, t: Transition) -> None:
        c = t.charge
        for action in t.actions:
            if action in (Action.MARK_ORDER_PAID, Action.RECORD_DEPOSIT):
                self._sync_payment(c, action)
            elif action == Action.HOLD_ORDER:
                self.shopify.add_tags(c.order_id, [TAG_ON_HOLD])
            elif action == Action.CANCEL_AND_RESTOCK:
                self.shopify.cancel_and_restock(c.order_id, f"Cobro CoDi {c.charge_id} venció sin pago")
            elif action == Action.TAG_DEPOSIT_EXPIRED_BALANCE:
                self.shopify.add_tags(c.order_id, [TAG_BALANCE_EXPIRED])
