"""Options: long/short closes, expiration, assignment, multi-leg."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select

from app.models import Execution, Instrument, LotMatch, PositionLot


def matches_on(db, day):
    return [m for m in db.scalars(select(LotMatch)) if m.close_date_pacific == day]


def test_long_call_closed(db, import_fixture):
    import_fixture("activity_options.xml")
    ms = matches_on(db, dt.date(2026, 4, 8))
    assert len(ms) == 1
    assert Decimal(ms[0].realized_pnl) == Decimal("247.20")
    assert ms[0].kind == "trade"


def test_short_put_closed(db, import_fixture):
    import_fixture("activity_options.xml")
    ms = matches_on(db, dt.date(2026, 4, 9))
    assert len(ms) == 1
    assert Decimal(ms[0].realized_pnl) == Decimal("298.60")


def test_expiration_and_assignment(db, import_fixture):
    import_fixture("activity_options.xml")
    ms = {m.kind: m for m in matches_on(db, dt.date(2026, 4, 17))}
    assert Decimal(ms["expiration"].realized_pnl) == Decimal("-100.70")
    assert Decimal(ms["assignment"].realized_pnl) == Decimal("499.30")
    # Assignment delivered stock: open lot of 100 SPY at 500, no realized P&L
    spy = db.scalar(select(Instrument).where(Instrument.symbol == "SPY"))
    lot = db.scalar(select(PositionLot).where(PositionLot.instrument_id == spy.id))
    assert Decimal(lot.quantity) == Decimal("100")
    assert Decimal(lot.open_cost) == Decimal("-50000.00")
    assert lot.status == "open"


def test_multiplier_read_from_report_not_hardcoded(db, import_fixture):
    import_fixture("activity_options.xml")
    opt = db.scalar(select(Instrument).where(Instrument.put_call == "C"))
    assert Decimal(opt.multiplier) == Decimal("100")
    execs = list(db.scalars(select(Execution)))
    stock = [e for e in execs if e.instrument.asset_category == "STK"]
    assert all(Decimal(e.multiplier) == 1 for e in stock)


def test_multi_leg_spread_legs_reported_separately(db, import_fixture):
    import_fixture("activity_options.xml")
    ms = matches_on(db, dt.date(2026, 4, 14))
    assert len(ms) == 2
    values = sorted(Decimal(m.realized_pnl) for m in ms)
    assert values == [Decimal("-61.30"), Decimal("118.70")]
    assert sum(values) == Decimal("57.40")
    legs = [e for e in db.scalars(select(Execution)) if e.order_reference == "SPREAD1"]
    assert len(legs) == 4  # grouped by order reference


def test_option_eae_section_kept_but_not_double_counted(db, import_fixture):
    imp = import_fixture("activity_options.xml")
    eae = next(s for s in imp.sections if s["name"] == "OptionEAE")
    assert eae["rows"] == 2
    assert eae["imported"] == 0  # informational; economics captured via Trades
    assert eae["skipped"] == 2
