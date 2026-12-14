from decimal import Decimal

from shared.service import Service
from shared.store import MemoryStore


class FakePey:
    def __init__(self):
        self.calls = []
        self.transactions = []

    def create_qr(self, amount, concept, expiration, num_ref, metadata):
        self.calls.append(("qr", amount, concept, metadata))
        return {"id": f"qr-{len(self.calls)}", "qrString": "codi://fake"}

    def create_push(self, amount, phone, concept, expiration, num_ref, metadata):
        self.calls.append(("pn", amount, phone, metadata))
        return {"transactionId": f"tx-{len(self.calls)}", "codiId": "1" * 20}

    def list_transactions(self, next_token=None):
        return {"items": self.transactions, "nextToken": None}


class FakeShopify:
    def __init__(self, tags=None):
        self.calls = []
        self.tags = tags or [set()]
        self.total = Decimal("1000.00")
        self.deposit_ok = True
        self.received = Decimal("0")
        self.status = "PENDING"
        self.customer_id = None

    def product_tags(self, order_id):
        return self.tags

    def order_summary(self, order_id):
        return {"name": "#1001", "total": self.total, "outstanding": self.total, "phone": "+52 55 1234 5678"}

    def mark_paid(self, order_id):
        self.calls.append(("mark_paid", order_id))
        self.status = "PAID"

    def order_customer_id(self, order_id):
        return self.customer_id

    def payment_state(self, order_id):
        return {"status": self.status, "received": self.received}

    def record_deposit(self, order_id, amount, currency="MXN"):
        self.calls.append(("record_deposit", order_id, amount))
        if not self.deposit_ok:
            return False
        self.received += Decimal(str(amount))
        return True

    def cancel_and_restock(self, order_id, note):
        self.calls.append(("cancel", order_id))

    def add_tags(self, order_id, tags):
        self.calls.append(("tags", order_id, tuple(tags)))


class Clock:
    def __init__(self, now=1_800_000_000):
        self.now = now

    def __call__(self):
        return self.now


def make_service(tags=None, clock=None):
    return Service(MemoryStore(), FakePey(), FakeShopify(tags), "demo.myshopify.com",
                   expiration=1800, clock=clock or Clock())
