"""CSV imports, trade confirmations, duplicates across formats."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select

from app.models import CashEvent, Execution, LotMatch


def realized_on(db, day):
    return sum(
        (
            Decimal(m.realized_pnl)
            for m in db.scalars(select(LotMatch))
            if m.close_date_pacific == day
        ),
        Decimal("0"),
    )


def test_activity_csv_import(db, import_fixture):
    imp = import_fixture("activity_stock.csv")
    assert imp.status == "imported"
    assert imp.file_type == "activity_flex_csv"
    assert realized_on(db, dt.date(2026, 5, 6)) == Decimal("178.00")  # KO round trip
    interest = [c for c in db.scalars(select(CashEvent)) if c.type == "interest"]
    assert len(interest) == 1 and Decimal(interest[0].amount) == Decimal("1.25")


def test_duplicate_csv_import(db, import_fixture):
    import_fixture("activity_stock.csv")
    execs_before = len(list(db.scalars(select(Execution))))
    second = import_fixture("activity_stock.csv")
    assert second.status == "duplicate"
    assert len(list(db.scalars(select(Execution)))) == execs_before
    assert realized_on(db, dt.date(2026, 5, 6)) == Decimal("178.00")  # unchanged


def test_trade_confirmation_xml_dedupes_against_activity(db, import_fixture):
    import_fixture("activity_stock.xml")
    imp = import_fixture("trade_confirmation.xml")
    assert imp.file_type == "trade_confirmation_xml"
    assert imp.rows_duplicate == 1  # E1002 already in activity
    assert imp.rows_imported == 2  # JPM pair
    assert realized_on(db, dt.date(2026, 3, 3)) == Decimal("548.00")  # not doubled
    assert realized_on(db, dt.date(2026, 3, 18)) == Decimal("198.00")  # JPM


def test_trade_confirmation_csv(db, import_fixture):
    import_fixture("trade_confirmation.xml")
    imp = import_fixture("trade_confirmation.csv")
    assert imp.file_type == "trade_confirmation_csv"
    assert imp.rows_duplicate == 1  # E6002 overlaps the TC XML
    assert realized_on(db, dt.date(2026, 3, 20)) == Decimal("48.00")  # WMT


def test_unknown_fields_surface_in_diagnostics(db, import_fixture):
    imp = import_fixture("activity_unknown_fields.xml")
    trades = next(s for s in imp.sections if s["name"] == "Trades")
    assert "quantumFlags" in trades["unknown_fields"]
    assert "mysteryMetric" in trades["unknown_fields"]
    assert "symbol" in trades["recognized_fields"]
    assert realized_on(db, dt.date(2026, 5, 12)) == Decimal("58.00")  # still imports fine
