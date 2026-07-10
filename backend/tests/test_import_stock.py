"""Activity Flex XML import: stocks, timezones, duplicates, reconciliation."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select

from app.models import (
    CashEvent,
    DailyPnl,
    Execution,
    LotMatch,
    RawRow,
    ReconciliationResult,
)


def realized_on(db, day):
    return sum(
        (
            Decimal(m.realized_pnl)
            for m in db.scalars(select(LotMatch))
            if m.close_date_pacific == day
        ),
        Decimal("0"),
    )


def test_stock_import_realized_by_pacific_day(db, import_fixture):
    imp = import_fixture("activity_stock.xml")
    assert imp.status == "imported"
    assert imp.file_type == "activity_flex_xml"
    assert imp.rows_imported > 0

    assert realized_on(db, dt.date(2026, 3, 3)) == Decimal("548.00")  # AAPL round trip
    assert realized_on(db, dt.date(2026, 3, 4)) == Decimal("9.00")  # NVDA overnight
    assert realized_on(db, dt.date(2026, 3, 5)) == Decimal("798.40")  # MSFT partial close
    assert realized_on(db, dt.date(2026, 3, 9)) == Decimal("19.00")  # AMD Sunday-open
    assert realized_on(db, dt.date(2026, 3, 10)) == Decimal("498.00")  # TSLA short cover
    assert realized_on(db, dt.date(2026, 3, 11)) == Decimal("25.00")  # ORCL overnight close


def test_overnight_buy_lands_on_pacific_date(db, import_fixture):
    import_fixture("activity_stock.xml")
    buy = db.scalar(select(Execution).where(Execution.exec_id == "E1007"))
    assert buy.date_pacific == dt.date(2026, 3, 3)  # 22:00 ET Mar 3 = Mar 3 Pacific
    assert buy.ts_utc.date() == dt.date(2026, 3, 4)  # while UTC is already Mar 4
    sunday = db.scalar(select(Execution).where(Execution.exec_id == "E1009"))
    assert sunday.date_pacific == dt.date(2026, 3, 8)  # Sunday evening stays Sunday


def test_settlement_cash_and_mtm_separate_from_realized(db, import_fixture):
    import_fixture("activity_stock.xml")
    daily = {d.date_pacific: d for d in db.scalars(select(DailyPnl))}
    div_day = daily[dt.date(2026, 3, 6)]
    assert Decimal(div_day.settlement_cash) == Decimal("25.00")  # dividend is cash, not trading P&L
    assert Decimal(div_day.realized_pnl) == Decimal("0")
    mtm_day = daily[dt.date(2026, 3, 3)]
    assert Decimal(mtm_day.mtm_pnl) == Decimal("550.00")
    assert Decimal(mtm_day.realized_pnl) == Decimal("548.00")


def test_reconciliation_statuses(db, import_fixture):
    import_fixture("activity_stock.xml")
    rows = list(
        db.scalars(select(ReconciliationResult).where(ReconciliationResult.field == "realized_pnl"))
    )
    by_day = {r.key: r for r in rows}
    assert by_day["2026-03-03"].status == "reconciled"
    assert by_day["2026-03-05"].status == "reconciled"
    # ORCL: ours on Mar 11 (Pacific), IBKR reports on Mar 12 -> timing difference
    assert by_day["2026-03-11"].status == "reconciled_timing"
    assert by_day["2026-03-12"].status == "reconciled_timing"
    nav = [r for r in db.scalars(select(ReconciliationResult)) if r.field == "nav_change"]
    assert nav and nav[0].status == "reconciled"


def test_duplicate_file_import_is_rejected(db, import_fixture):
    first = import_fixture("activity_stock.xml")
    execs_before = len(list(db.scalars(select(Execution))))
    second = import_fixture("activity_stock.xml")
    assert second.status == "duplicate"
    assert len(list(db.scalars(select(Execution)))) == execs_before
    assert first.id != second.id


def test_overlapping_report_dedupes_rows(db, import_fixture):
    import_fixture("activity_stock.xml")
    imp = import_fixture("activity_stock_overlap.xml")
    assert imp.status == "imported"
    assert imp.rows_duplicate == 2  # E1001/E1002 repeated
    assert imp.rows_imported == 2  # INTC pair is new
    # AAPL realized must not double
    assert realized_on(db, dt.date(2026, 3, 3)) == Decimal("548.00")
    assert realized_on(db, dt.date(2026, 3, 13)) == Decimal("98.00")  # INTC


def test_raw_rows_preserved_verbatim(db, import_fixture):
    import_fixture("activity_stock.xml")
    raw = list(db.scalars(select(RawRow).where(RawRow.section == "Trades")))
    assert raw
    assert raw[0].raw.get("ibExecID", "").startswith("E")
    assert "tradePrice" in raw[0].raw


def test_commissions_summed_per_day(db, import_fixture):
    import_fixture("activity_stock.xml")
    daily = {d.date_pacific: d for d in db.scalars(select(DailyPnl))}
    assert Decimal(daily[dt.date(2026, 3, 3)].commissions) == Decimal(
        "-1.50"
    )  # AAPL sell + NVDA buy
    fee_day = daily[dt.date(2026, 3, 31)]
    assert Decimal(fee_day.settlement_cash) == Decimal("-4.50")
    events = [c for c in db.scalars(select(CashEvent)) if c.type == "fee"]
    assert len(events) == 1
