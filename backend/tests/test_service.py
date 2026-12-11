from decimal import Decimal

from shared.charges import Kind, Status
from shared.service import is_codi_order, num_ref_for, plan_amounts

from fakes import Clock, make_service

ORDER = "gid://shopify/Order/42"


def paid_event(charge, amount=None, tx="tx-9"):
    return {"type": "codi.qr.payment_received", "amount": float(amount or charge.amount),
            "metadata": {"chargeId": charge.charge_id}, "transactionId": tx, "datePaid": 1_800_000_100}


def test_plan_full_vs_deposit():
    assert plan_amounts(Decimal("1000"), [set()], "anticipo", 50) == [(Kind.FULL, Decimal("1000.00"))]
    assert plan_amounts(Decimal("1000"), [{"anticipo"}], "anticipo", 30) == [(Kind.DEPOSIT, Decimal("300.00"))]


def test_codi_order_detection_and_num_ref():
    assert is_codi_order({"payment_gateway_names": ["CoDi (sin comisión)"]})
    assert not is_codi_order({"payment_gateway_names": ["shopify_payments"]})
    assert num_ref_for("#1001") == "1001"
    assert num_ref_for(123456789) == "3456789"


def test_create_charge_sends_qr_and_push_with_charge_metadata():
    svc = make_service()
    c = svc.create_charge(ORDER, "#1001", 1001, Kind.FULL, Decimal("199.9"), phone="5512345678")
    kinds = [call[0] for call in svc.pey.calls]
    assert kinds == ["qr", "pn"]
    assert all(call[-1]["chargeId"] == c.charge_id for call in svc.pey.calls)
    assert svc.store.get(c.charge_id).amount == Decimal("199.90")


def test_webhook_payment_marks_shopify_order_paid():
    svc = make_service()
    c = svc.create_charge(ORDER, "#1001", 1001, Kind.FULL, Decimal("100"))
    t = svc.handle_pey_event(paid_event(c))
    assert t.charge.status == Status.PAID
    assert svc.shopify.calls == [("mark_paid", ORDER)]
    assert svc.store.get(c.charge_id).pey_transaction_id == "tx-9"


def test_duplicate_event_does_not_touch_shopify_twice():
    svc = make_service()
    c = svc.create_charge(ORDER, "#1001", 1001, Kind.FULL, Decimal("100"))
    svc.handle_pey_event(paid_event(c))
    svc.handle_pey_event(paid_event(c))
    assert svc.shopify.calls == [("mark_paid", ORDER)]


def test_deposit_then_balance_flow():
    svc = make_service()
    dep = svc.create_charge(ORDER, "#1002", 1002, Kind.DEPOSIT, Decimal("500"))
    svc.handle_pey_event(paid_event(dep))
    assert svc.shopify.calls == [("record_deposit", ORDER, Decimal("500.00"))]
    bal = svc.create_balance_charge(svc.store.get(dep.charge_id), Decimal("1000"))
    assert bal.kind == Kind.BALANCE and bal.amount == Decimal("500.00")
    svc.handle_pey_event(paid_event(bal))
    assert svc.shopify.calls[-1] == ("mark_paid", ORDER)


def test_amount_mismatch_tags_order():
    svc = make_service()
    c = svc.create_charge(ORDER, "#1003", 1003, Kind.FULL, Decimal("100"))
    svc.handle_pey_event(paid_event(c, amount="1"))
    assert svc.shopify.calls == [("tags", ORDER, ("codi-monto-distinto",))]


def test_unknown_charge_is_ignored():
    svc = make_service()
    assert svc.handle_pey_event({"metadata": {"chargeId": "nope"}, "amount": 1}) is None
    assert svc.handle_pey_event({"amount": 1}) is None


def test_sweep_recovers_payment_when_webhook_was_lost():
    svc = make_service()
    c = svc.create_charge(ORDER, "#1004", 1004, Kind.FULL, Decimal("80"))
    svc.pey.transactions = [{"status": "PAID", "amount": 80, "datePaid": 1, "metadata": {"chargeId": c.charge_id}},
                            {"status": "PAID", "amount": 5, "metadata": {"chargeId": "other"}}]
    results = svc.sweep()
    assert [r.charge.status for r in results] == [Status.PAID]
    assert svc.shopify.calls == [("mark_paid", ORDER)]


def test_sweep_expires_and_restocks_unpaid_order():
    clock = Clock()
    svc = make_service(clock=clock)
    c = svc.create_charge(ORDER, "#1005", 1005, Kind.FULL, Decimal("80"))
    assert svc.sweep() == []          # todavía vigente
    clock.now += 1801
    results = svc.sweep()
    assert results[0].charge.status == Status.EXPIRED
    assert svc.shopify.calls == [("cancel", ORDER)]
    assert svc.sweep() == []          # ya no está pendiente


def test_flat_deposit_tag():
    assert plan_amounts(Decimal("2800"), [{"anticipo-500"}], "anticipo", 50) == [(Kind.DEPOSIT, Decimal("500.00"))]


def test_flat_deposits_add_up_per_line_and_custom_percent():
    assert plan_amounts(Decimal("3000"), [{"anticipo-500"}, {"anticipo-500"}], "anticipo", 50) == \
        [(Kind.DEPOSIT, Decimal("1000.00"))]
    assert plan_amounts(Decimal("1000"), [{"Anticipo-30pct"}], "anticipo", 50) == [(Kind.DEPOSIT, Decimal("300.00"))]


def test_deposit_covering_whole_total_charges_full_and_bad_tags_ignored():
    assert plan_amounts(Decimal("400"), [{"anticipo-500"}], "anticipo", 50) == [(Kind.FULL, Decimal("400.00"))]
    assert plan_amounts(Decimal("400"), [{"anticipo-abc"}, {"anticipos"}], "anticipo", 50) == \
        [(Kind.FULL, Decimal("400.00"))]


def test_push_failure_keeps_charge_with_qr():
    from fakes import make_service
    from shared.charges import Kind
    from shared.pey_client import PeyError
    svc = make_service()

    def no_codi(*a, **k):
        raise PeyError(400, {"error": {"message": "El teléfono no está registrado en Banxico."}})
    svc.pey.create_push = no_codi
    charge = svc.create_charge("gid://shopify/Order/1", "#1003", 1003, Kind.FULL, Decimal("0.01"), phone="8126409231")
    assert charge.qr_string and charge.pey_transaction_id is None
    assert svc.store.get(charge.charge_id) is not None


def test_pey_event_with_charge_id_in_external_metadata_marks_paid():
    svc = make_service()
    charge = svc.create_charge("gid://shopify/Order/9", "#1004", 1004, Kind.FULL, Decimal("0.01"))
    event = {"type": "codi.qr.payment_received", "amount": 0.01, "datePaid": 1,
             "metadata": {"clabe": "x", "externalMetadata": {"chargeId": charge.charge_id}}}
    t = svc.handle_pey_event(event)
    assert t is not None and t.charge.status == Status.PAID


def test_sweeper_finds_payment_with_charge_id_in_external_metadata():
    svc = make_service()
    charge = svc.create_charge("gid://shopify/Order/9", "#1004", 1004, Kind.FULL, Decimal("0.01"))
    svc.pey.transactions = [{"status": "PAID", "amount": 0.01, "datePaid": 1,
                             "metadata": {"externalMetadata": {"chargeId": charge.charge_id}}}]
    assert charge.charge_id in svc._paid_in_pey({charge.charge_id})


def _paid_deposit(svc):
    charge = svc.create_charge("gid://shopify/Order/7", "#1007", 1007, Kind.DEPOSIT, Decimal("0.01"))
    return charge, {"type": "codi.qr.payment_received", "amount": 0.01, "datePaid": 1,
                    "metadata": {"chargeId": charge.charge_id}}


def test_failed_deposit_sync_is_flagged_and_retried_by_sweeper_once():
    from fakes import Clock
    clock = Clock()
    svc = make_service(clock=clock)
    svc.shopify.deposit_ok = False
    charge, event = _paid_deposit(svc)
    svc.handle_pey_event(event)
    stored = svc.store.get(charge.charge_id)
    assert stored.status == Status.PAID and stored.shopify_synced is False and stored.sync_attempts == 1
    assert [c.charge_id for c in svc.store.unsynced()] == [charge.charge_id]

    svc.shopify.deposit_ok = True
    clock.now += 3600
    svc.retry_unsynced()
    stored = svc.store.get(charge.charge_id)
    assert stored.shopify_synced is True and svc.store.unsynced() == []
    assert len([c for c in svc.shopify.calls if c[0] == "record_deposit"]) == 2


def test_retry_skips_recording_when_shopify_already_has_the_payment():
    from fakes import Clock
    clock = Clock()
    svc = make_service(clock=clock)
    svc.shopify.deposit_ok = False
    charge, event = _paid_deposit(svc)
    svc.handle_pey_event(event)
    svc.shopify.received = Decimal("0.01")   # alguien ya lo registró
    clock.now += 3600
    svc.retry_unsynced()
    assert svc.store.get(charge.charge_id).shopify_synced is True
    assert len([c for c in svc.shopify.calls if c[0] == "record_deposit"]) == 1


def test_retry_waits_for_backoff_and_stops_after_ten_attempts():
    from fakes import Clock
    clock = Clock()
    svc = make_service(clock=clock)
    svc.shopify.deposit_ok = False
    charge, event = _paid_deposit(svc)
    svc.handle_pey_event(event)
    svc.retry_unsynced()                      # sin esperar: no reintenta
    assert svc.store.get(charge.charge_id).sync_attempts == 1
    for _ in range(20):
        clock.now += 3600
        svc.retry_unsynced()
    assert svc.store.get(charge.charge_id).sync_attempts == 10
