# WeatherSniper Trade Journal — REST API Contract

Base URL: `/api`. All monetary amounts are **JSON strings containing exact
decimals** (e.g. `"-123.45"`), never floats. All dates are `YYYY-MM-DD` in the
calendar timezone (America/Los_Angeles). Account numbers are always masked
(`U***4567`) in every response.

## Health

`GET /api/health` → `{ "status": "ok", "app": "weathersniper-trade-journal" }`

## Imports

`POST /api/imports` — multipart form, field `file`. Accepts IBKR Activity Flex
XML/CSV and Trade Confirmation Flex XML/CSV.

Response `201` (or `200` when the file is a duplicate):

```json
{
  "id": 1,
  "filename": "activity.xml",
  "sha256": "…",
  "file_type": "activity_flex_xml",
  "status": "imported" | "duplicate" | "failed",
  "rows_imported": 42,
  "rows_skipped": 1,
  "rows_duplicate": 0,
  "warnings": ["…"]
}
```

`GET /api/imports` → list of import summaries (newest first):

```json
[{ "id": 1, "filename": "…", "file_type": "…", "status": "…",
   "imported_at": "2026-07-09T21:14:00Z", "rows_imported": 42,
   "rows_skipped": 0, "rows_duplicate": 0, "warning_count": 1 }]
```

`GET /api/imports/{id}` → full diagnostics:

```json
{
  "id": 1, "filename": "…", "sha256": "…", "file_type": "activity_flex_xml",
  "status": "imported", "imported_at": "…",
  "sections": [
    { "name": "Trades", "rows": 30, "imported": 30, "skipped": 0,
      "duplicates": 0,
      "recognized_fields": ["symbol", "tradePrice"],
      "unknown_fields": ["someNewField"] }
  ],
  "warnings": ["…"],
  "reconciliation": [
    { "scope": "day", "key": "2026-07-08", "status": "unresolved",
      "field": "realized_pnl", "ours": "10.00", "reported": "10.02",
      "difference": "-0.02", "note": "…" }
  ]
}
```

## Metadata / filters

`GET /api/meta` →

```json
{
  "accounts": [{ "id": 1, "masked": "U***4567" }],
  "asset_categories": ["STK", "OPT", "EVENT"],
  "venues": ["NASDAQ", "FORECASTX", "KALSHI"],
  "years": [2025, 2026],
  "demo_mode": true
}
```

`demo_mode` is true when the database was seeded with synthetic demo data; the
frontend must show a "DEMO DATA" banner.

## Calendar

`GET /api/calendar?year=2026&month=7` with optional filters
`account_id`, `asset_category`, `venue`, `symbol` (substring match).

```json
{
  "year": 2026, "month": 7,
  "days": [
    { "date": "2026-07-08",
      "realized_pnl": "125.50", "settlement_cash": "0.00", "mtm_pnl": "130.10",
      "executions": 6, "positions": 2, "fees": "3.25",
      "adjustments": "0.00", "unresolved": false, "has_activity": true }
  ],
  "summary": {
    "month_pnl": "1250.00", "ytd_pnl": "5300.00",
    "active_days": 12, "winning_days": 8, "losing_days": 4,
    "win_rate": "66.7", "avg_win": "220.10", "avg_loss": "-110.00",
    "profit_factor": "2.35", "total_fees": "45.10",
    "best_day": { "date": "2026-07-08", "pnl": "500.00" },
    "worst_day": { "date": "2026-07-02", "pnl": "-210.00" }
  }
}
```

`summary` numbers follow the metric selected client-side from the three
per-day metrics (all three are always returned per day; summary is computed
for each metric under keys `summary_realized`, `summary_settlement`,
`summary_mtm` — same shape as above).

## Day detail

`GET /api/days/{date}` (same optional filters) →

```json
{
  "date": "2026-07-08",
  "summary": {
    "realized_pnl": "125.50", "settlement_cash": "0.00", "mtm_pnl": "130.10",
    "gross_pnl": "130.00", "commissions": "-3.00", "other_fees": "-1.50",
    "net_pnl": "125.50", "adjustments": "0.00", "adjusted_net": "125.50",
    "executions": 6, "positions": 2
  },
  "by_asset_category": [{ "key": "STK", "realized_pnl": "…", "fees": "…", "executions": 3 }],
  "by_venue":         [{ "key": "NASDAQ", "realized_pnl": "…", "fees": "…", "executions": 3 }],
  "by_symbol":        [{ "key": "AAPL", "description": "APPLE INC", "realized_pnl": "…", "fees": "…", "executions": 3 }],
  "executions": [
    { "id": 7, "time_pacific": "2026-07-08T06:31:00-07:00", "account": "U***4567",
      "symbol": "AAPL", "description": "APPLE INC", "asset_category": "STK",
      "venue": "NASDAQ", "side": "BUY", "open_close": "O",
      "quantity": "100", "price": "190.10", "proceeds": "-19010.00",
      "commission": "-1.00", "fees": "0.00", "net_cash": "-19011.00",
      "multiplier": "1", "order_id": "o1", "exec_id": "e1",
      "ibkr_realized_pnl": "0", "event_group_id": null, "unresolved": false }
  ],
  "lot_matches": [
    { "id": 3, "symbol": "AAPL", "quantity": "100",
      "open_date": "2026-07-01", "open_price": "185.00",
      "close_date": "2026-07-08", "close_price": "190.10",
      "open_cost": "-18500.00", "close_proceeds": "19010.00",
      "open_commission_alloc": "-1.00", "close_commission": "-1.00",
      "other_fees": "0.00", "realized_pnl": "508.00", "match_method": "FIFO",
      "kind": "trade" | "expiration" | "assignment" | "exercise" | "settlement",
      "calculation": ["close proceeds 19010.00", "- open cost 18500.00", "…"] }
  ],
  "open_lots": [{ "symbol": "AAPL", "opened": "2026-07-08", "quantity_open": "50", "price": "190.10", "cost_open": "-9505.00" }],
  "settlements": [
    { "id": 1, "symbol": "FX.HIGHNY", "description": "…", "amount": "50.00",
      "kind": "event_settlement", "source_section": "CashTransactions" }
  ],
  "event_groups": [
    { "id": 2, "market": "FX.HIGHNY 75F", "venue": "FORECASTX",
      "status": "resolved" | "unresolved",
      "legs": [ /* execution objects as above */ ],
      "settlement_amount": "50.00", "opening_cost": "-30.00",
      "closing_cash": "0.00", "fees": "-0.20", "net_pnl": "19.80",
      "calculation": ["opening cost -30.00", "+ settlement 50.00", "- fees 0.20", "= 19.80"] }
  ],
  "adjustments": [{ "id": 1, "date": "2026-07-08", "amount": "-5.00", "category": "correction", "explanation": "…", "created_at": "…" }],
  "reconciliation": {
    "status": "reconciled" | "reconciled_timing" | "unresolved" | "missing_source",
    "checks": [{ "field": "realized_pnl", "ours": "125.50", "reported": "125.50", "difference": "0.00", "status": "reconciled", "note": null }]
  }
}
```

## Manual adjustments

- `POST /api/adjustments` body `{ "date": "2026-07-08", "amount": "-5.00", "category": "fee_correction", "explanation": "…" }` → `201` adjustment object. All four fields required.
- `GET /api/adjustments?year=&month=` → list
- `DELETE /api/adjustments/{id}` → `204`

## Flex sync (optional, backend-only credentials)

- `GET /api/sync/status` → `{ "enabled": false, "last_run": null, "last_status": null, "history": [] }`
- `POST /api/sync/run` body `{ "report_type": "activity" | "trade_confirmation" }` → `202 { "started": true }` or `409` when disabled/already running.

Errors: JSON `{ "detail": "message" }` with appropriate HTTP status.
