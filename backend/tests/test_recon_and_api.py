"""Reconciliation failure + API surface tests."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import select

from app.models import DailyPnl, ReconciliationResult


def test_reconciliation_failure_marks_day_unresolved(db, import_fixture):
    import_fixture("activity_recon_fail.xml")
    rows = [
        r
        for r in db.scalars(select(ReconciliationResult))
        if r.field == "realized_pnl" and r.key == "2026-05-05"
    ]
    assert len(rows) == 1
    r = rows[0]
    assert r.status == "unresolved"
    assert Decimal(r.ours) == Decimal("48.00")
    assert Decimal(r.reported) == Decimal("60.00")
    daily = db.scalar(select(DailyPnl).where(DailyPnl.date_pacific == dt.date(2026, 5, 5)))
    assert daily.unresolved is True


def test_health_and_meta_masks_accounts(client, import_fixture):
    import_fixture("activity_stock.xml")
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert meta["accounts"][0]["masked"] == "U***4321"
    assert "U7654321" not in str(meta)
    assert "STK" in meta["asset_categories"]
    assert 2026 in meta["years"]


def test_calendar_endpoint(client, import_fixture):
    import_fixture("activity_stock.xml")
    cal = client.get("/api/calendar", params={"year": 2026, "month": 3}).json()
    days = {d["date"]: d for d in cal["days"]}
    assert days["2026-03-03"]["realized_pnl"] == "548.00"
    assert days["2026-03-03"]["mtm_pnl"] == "550.00"
    assert days["2026-03-06"]["settlement_cash"] == "25.00"
    s = cal["summary_realized"]
    assert s["month_pnl"] == "1897.40"  # 548 + 9 + 798.40 + 19 + 498 + 25
    assert s["winning_days"] >= 5
    assert s["best_day"]["pnl"] == "798.40"


def test_day_detail_shows_matches_and_calculation(client, import_fixture):
    import_fixture("activity_stock.xml")
    day = client.get("/api/days/2026-03-05").json()
    assert day["summary"]["realized_pnl"] == "798.40"
    assert len(day["executions"]) == 1
    m = day["lot_matches"][0]
    assert m["open_commission_alloc"] == "-0.80"
    assert any("realized" in line for line in m["calculation"])
    assert day["reconciliation"]["status"] == "reconciled"
    assert day["executions"][0]["account"] == "U***4321"


def test_day_detail_event_groups(client, import_fixture):
    import_fixture("activity_forecast.xml")
    day = client.get("/api/days/2026-06-17").json()
    assert day["summary"]["realized_pnl"] == "-2.00"
    groups = day["event_groups"]
    assert len(groups) == 1
    g = groups[0]
    assert g["market"] == "FX.HIGHCHI.26JUN20"
    assert g["status"] == "resolved"
    assert len(g["legs"]) == 3
    assert g["net_pnl"] == "-2.00"
    assert g["calculation"]


def test_adjustments_crud(client, db):
    r = client.post(
        "/api/adjustments",
        json={
            "date": "2026-03-05",
            "amount": "-5.00",
            "category": "fee_correction",
            "explanation": "phone order fee credit",
        },
    )
    assert r.status_code == 201
    adj_id = r.json()["id"]
    listed = client.get("/api/adjustments", params={"year": 2026, "month": 3}).json()
    assert len(listed) == 1
    # required-field validation
    bad = client.post(
        "/api/adjustments",
        json={"date": "2026-03-05", "amount": "x", "category": "a", "explanation": "b"},
    )
    assert bad.status_code == 422
    missing = client.post(
        "/api/adjustments",
        json={"date": "2026-03-05", "amount": "1", "category": " ", "explanation": "b"},
    )
    assert missing.status_code == 422
    assert client.delete(f"/api/adjustments/{adj_id}").status_code == 204


def test_adjustments_shown_in_day_but_never_mixed(client, import_fixture):
    import_fixture("activity_stock.xml")
    client.post(
        "/api/adjustments",
        json={
            "date": "2026-03-05",
            "amount": "-5.00",
            "category": "correction",
            "explanation": "test",
        },
    )
    day = client.get("/api/days/2026-03-05").json()
    assert day["summary"]["realized_pnl"] == "798.40"  # untouched
    assert day["summary"]["adjustments"] == "-5.00"
    assert day["summary"]["adjusted_net"] == "793.40"


def test_sync_disabled_by_default(client):
    status = client.get("/api/sync/status").json()
    assert status["enabled"] is False
    r = client.post("/api/sync/run", json={"report_type": "activity"})
    assert r.status_code == 409


def test_imports_diagnostics_endpoint(client, import_fixture):
    imp = import_fixture("activity_stock.xml")
    listed = client.get("/api/imports").json()
    assert listed[0]["id"] == imp.id
    detail = client.get(f"/api/imports/{imp.id}").json()
    sections = {s["name"]: s for s in detail["sections"]}
    assert sections["Trades"]["rows"] == 12
    assert sections["CashTransactions"]["rows"] == 2
