"""Pure FIFO matcher tests with exact Decimal expectations."""

import datetime as dt
from decimal import Decimal

from app.engine.matching import LotBook


class FakeInstrument:
    symbol = "TEST"


class FakeExec:
    _seq = 0

    def __init__(self, qty, price, proceeds, commission="0", fees="0", kind="trade"):
        FakeExec._seq += 1
        self.id = FakeExec._seq
        self.quantity = Decimal(qty)
        self.price = Decimal(price)
        self.proceeds = Decimal(proceeds)
        self.commission = Decimal(commission)
        self.other_fees = Decimal(fees)
        self.kind = kind
        self.instrument = FakeInstrument()
        self.date_pacific = dt.date(2026, 1, 2)
        self.ts_utc = None


def test_round_trip_with_commissions():
    book = LotBook()
    book.apply(FakeExec("100", "190.00", "-19000.00", "-1.00"))
    matches, opened = book.apply(FakeExec("-100", "195.50", "19550.00", "-1.00"))
    assert not opened
    assert len(matches) == 1
    assert matches[0].realized_pnl == Decimal("548.00")
    assert book.position == 0


def test_partial_close_allocates_open_commission_pro_rata():
    book = LotBook()
    book.apply(FakeExec("200", "400.00", "-80000.00", "-2.00"))
    matches, _ = book.apply(FakeExec("-80", "410.00", "32800.00", "-0.80"))
    m = matches[0]
    assert m.open_cost_alloc == Decimal("-32000.00")
    assert m.open_commission_alloc == Decimal("-0.80")  # 80/200 of -2.00
    assert m.realized_pnl == Decimal("798.40")
    assert book.position == Decimal("120")


def test_short_then_cover():
    book = LotBook()
    book.apply(FakeExec("-50", "250.00", "12500.00", "-1.00"))
    matches, _ = book.apply(FakeExec("50", "240.00", "-12000.00", "-1.00"))
    assert matches[0].realized_pnl == Decimal("498.00")


def test_fifo_order_across_multiple_lots():
    book = LotBook()
    book.apply(FakeExec("10", "0.20", "-2.00", "-0.10"))
    book.apply(FakeExec("10", "0.30", "-3.00", "-0.10"))
    matches, _ = book.apply(FakeExec("-12", "0.50", "6.00", "-0.12"))
    assert len(matches) == 2
    assert matches[0].quantity == Decimal("10")
    assert matches[1].quantity == Decimal("2")
    total = sum(m.realized_pnl for m in matches)
    assert total == Decimal("3.16")
    assert book.position == Decimal("8")


def test_flip_through_zero_opens_opposite_lot():
    book = LotBook()
    book.apply(FakeExec("10", "100", "-1000.00", "0"))
    matches, opened = book.apply(FakeExec("-15", "110", "1650.00", "0"))
    assert len(matches) == 1
    assert matches[0].realized_pnl == Decimal("100.00")  # 10 closed: 1100 - 1000
    assert len(opened) == 1
    assert opened[0].quantity == Decimal("-5")
    assert opened[0].cost_remaining == Decimal("550.00")  # short proceeds remainder
    assert book.position == Decimal("-5")


def test_allocation_has_no_penny_drift():
    book = LotBook()
    book.apply(FakeExec("3", "10", "-30.00", "-1.00"))
    m1, _ = book.apply(FakeExec("-1", "11", "11.00", "-0.10"))
    m2, _ = book.apply(FakeExec("-1", "11", "11.00", "-0.10"))
    m3, _ = book.apply(FakeExec("-1", "11", "11.00", "-0.10"))
    open_comm = (
        m1[0].open_commission_alloc + m2[0].open_commission_alloc + m3[0].open_commission_alloc
    )
    assert open_comm == Decimal("-1.00")  # sums exactly, remainder to last
    total = m1[0].realized_pnl + m2[0].realized_pnl + m3[0].realized_pnl
    assert total == Decimal("1.70")  # 33 - 30 - 1.00 - 0.30
