"""Forecast / event contracts: connected transactions, settlements, no guessing."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select

from app.models import DailyPnl, EventGroup, Execution, LotMatch, Settlement


def realized_on(db, day):
    return sum(
        (
            Decimal(m.realized_pnl)
            for m in db.scalars(select(LotMatch))
            if m.close_date_pacific == day
        ),
        Decimal("0"),
    )


def group_by_market(db):
    return {g.market_key: g for g in db.scalars(select(EventGroup))}


def test_normal_buy_sell(db, import_fixture):
    import_fixture("activity_forecast.xml")
    assert realized_on(db, dt.date(2026, 6, 12)) == Decimal("4.60")
    g = group_by_market(db)["FX.HIGHATL.26JUN15"]
    assert g.status == "resolved"
    assert Decimal(g.net_pnl) == Decimal("4.60")


def test_paired_close_is_one_connected_transaction(db, import_fixture):
    import_fixture("activity_forecast.xml")
    # SELL 6 YES + BUY 4 NO with one opening lot of 10 YES: net -2.00
    assert realized_on(db, dt.date(2026, 6, 17)) == Decimal("-2.00")
    g = group_by_market(db)["FX.HIGHCHI.26JUN20"]
    assert g.status == "resolved"
    assert Decimal(g.net_pnl) == Decimal("-2.00")
    assert Decimal(g.opening_cost) == Decimal("-4.10")
    assert Decimal(g.closing_cash) == Decimal("2.10")
    legs = [e for e in db.scalars(select(Execution)) if e.event_group_id == g.id]
    assert len(legs) == 3  # open + paired SELL/BUY, all linked
    # IBKR's zero realized field must not be used
    assert all(Decimal(e.ibkr_realized_pnl) == 0 for e in legs)


def test_winning_settlement_full_value_day_after(db, import_fixture):
    import_fixture("activity_forecast.xml")
    g = group_by_market(db)["FX.LOWSEA.26JUN25"]
    assert Decimal(g.settlement_amount) == Decimal("15.00")
    assert Decimal(g.net_pnl) == Decimal("8.10")
    ms = [
        m
        for m in db.scalars(select(LotMatch))
        if m.kind == "settlement" and m.close_date_pacific == dt.date(2026, 6, 26)
    ]
    assert sum(Decimal(m.realized_pnl) for m in ms) == Decimal("8.10") + Decimal("-3.60")


def test_losing_settlement_at_zero(db, import_fixture):
    import_fixture("activity_forecast.xml")
    g = group_by_market(db)["FX.RAINLA.26JUN25"]
    assert Decimal(g.settlement_amount) == Decimal("0")
    assert Decimal(g.net_pnl) == Decimal("-3.60")
    assert g.status == "resolved"


def test_partial_close_multiple_opening_prices(db, import_fixture):
    import_fixture("activity_forecast.xml")
    assert realized_on(db, dt.date(2026, 6, 30)) == Decimal("3.16")
    g = group_by_market(db)["FX.SNOWDEN.26JUL01"]
    # 8 contracts remain open at combined cost -2.48; not realized
    assert "open exposure remaining 8" in " ".join(g.calculation)


def test_kalshi_settlement(db, import_fixture):
    import_fixture("activity_forecast.xml")
    g = group_by_market(db)["KXHIGHNY-26JUL08-B75"]
    assert g.venue == "KALSHI"
    assert Decimal(g.net_pnl) == Decimal("1.95")
    ms = [m for m in db.scalars(select(LotMatch)) if m.close_date_pacific == dt.date(2026, 7, 9)]
    assert sum(Decimal(m.realized_pnl) for m in ms) == Decimal("1.95")


def test_settlement_not_double_counted(db, import_fixture):
    import_fixture("activity_forecast.xml")
    settlements = list(db.scalars(select(Settlement)))
    # exactly the three cash settlements, once each
    assert len([s for s in settlements if s.kind == "event_settlement"]) == 3
    daily = {d.date_pacific: d for d in db.scalars(select(DailyPnl))}
    d = daily[dt.date(2026, 6, 26)]
    assert Decimal(d.settlement_cash) == Decimal("15.00")  # cash view
    assert Decimal(d.realized_pnl) == Decimal("4.50")  # 8.10 - 3.60 realized view


def test_all_groups_resolved_and_fees_captured(db, import_fixture):
    import_fixture("activity_forecast.xml")
    groups = group_by_market(db)
    assert all(g.status == "resolved" for g in groups.values())
    g = groups["FX.HIGHCHI.26JUN20"]
    assert Decimal(g.fees) == Decimal("-0.20")  # -0.10 -0.06 -0.04 on each generated row
    assert any("calculation" for _ in [g.calculation]) and g.calculation
