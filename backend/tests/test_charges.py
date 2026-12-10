from decimal import Decimal

import pytest

from shared.charges import Action, Charge, Kind, Status, apply_expiry, apply_payment, split_deposit


def charge(kind=Kind.FULL, amount="500.00", expires_at=100):
    return Charge("c1", "s", "gid://shopify/Order/1", "#1001", kind, Decimal(amount), expires_at)


def test_split_deposit_rounds_to_cents_and_sums_to_total():
    deposit, balance = split_deposit(Decimal("333.33"), 50)
    assert deposit == Decimal("166.67")
    assert deposit + balance == Decimal("333.33")


@pytest.mark.parametrize("percent", [0, 100, 150])
def test_split_deposit_rejects_bad_percent(percent):
    with pytest.raises(ValueError):
        split_deposit(Decimal("100"), percent)


def test_full_payment_marks_order_paid():
    t = apply_payment(charge(), Decimal("500"), 50)
    assert t.charge.status == Status.PAID and t.actions == [Action.MARK_ORDER_PAID]


def test_deposit_payment_records_deposit():
    t = apply_payment(charge(Kind.DEPOSIT, "250.00"), Decimal("250.00"), 50)
    assert t.actions == [Action.RECORD_DEPOSIT]


def test_wrong_amount_puts_on_hold():
    t = apply_payment(charge(), Decimal("499.99"), 50)
    assert t.charge.status == Status.ON_HOLD and t.actions == [Action.HOLD_ORDER]


def test_payment_is_idempotent():
    c = charge()
    apply_payment(c, Decimal("500"), 50)
    again = apply_payment(c, Decimal("500"), 60)
    assert not again.changed and again.actions == []


def test_late_payment_after_expiry_time_still_counts():
    t = apply_payment(charge(expires_at=10), Decimal("500"), 50)
    assert t.charge.status == Status.PAID


def test_expiry_cancels_full_and_deposit_but_not_balance():
    assert apply_expiry(charge(), 100).actions == [Action.CANCEL_AND_RESTOCK]
    assert apply_expiry(charge(Kind.DEPOSIT), 100).actions == [Action.CANCEL_AND_RESTOCK]
    assert apply_expiry(charge(Kind.BALANCE), 100).actions == [Action.TAG_DEPOSIT_EXPIRED_BALANCE]


def test_not_expired_before_deadline():
    assert not apply_expiry(charge(expires_at=100), 99).changed


def test_item_round_trip():
    c = charge()
    apply_payment(c, Decimal("500"), 50)
    assert Charge.from_item(c.to_item()) == c


def test_charge_item_has_retention_ttl():
    from shared.charges import RETENTION_DAYS
    c = charge(expires_at=1_000)
    assert c.to_item()["ttl"] == 1_000 + RETENTION_DAYS * 86400
    assert "ttl" not in Charge.from_item(c.to_item()).__dict__
