# IBKR Flex Query Setup

The journal imports **Activity Flex** and **Trade Confirmation Flex** reports.
This page describes how to create them in IBKR Client Portal and (optionally)
how to enable automatic download.

## 1. Create an Activity Flex Query

Client Portal → **Performance & Reports → Flex Queries → Activity Flex Query → “+”**.

Recommended configuration:

- **Sections** (enable at least):
  - **Trades** → *Executions* level of detail. Select all available fields —
    at minimum: Account ID, Currency, Asset Class, Symbol, Description, Conid,
    Listing Exchange, Exchange, Multiplier, Strike, Expiry, Put/Call,
    Underlying Symbol, Trade ID, IB Exec ID, Transaction ID, IB Order ID,
    Order Reference, Date/Time, Trade Date, Settle Date Target, Transaction
    Type, Buy/Sell, Quantity, Trade Price, Proceeds, Taxes, IB Commission,
    Net Cash, Open/Close Indicator, Notes/Codes, FIFO P/L Realized, Report Date.
  - **Cash Transactions** (Type, Amount, Description, Symbol/Conid, Date/Time,
    Report Date, Transaction ID) — required for dividends, fees and
    **event-contract settlements**.
  - **Option Exercises, Assignments and Expirations** (informational; the
    trades themselves carry the economics).
  - **Corporate Actions** (if you have them).
  - **MTM Performance Summary in Base** and/or **Change in NAV** — enables the
    MTM calendar view and NAV reconciliation.
- **Delivery configuration**:
  - Format: **XML** (preferred; CSV also supported).
  - Date format `yyyyMMdd`, time format `HHmmss`, date/time separator `;`
    (defaults). Other common formats are auto-detected.
  - Period: *Last 30 days* (or what you need). Overlapping periods are safe —
    rows deduplicate by IB Exec ID / Trade ID / Transaction ID.
- Note the **Query ID** shown after saving.

## 2. Create a Trade Confirmation Flex Query (optional)

Same page → **Trade Confirmation Flex Query**. Enable the Trade Confirmation
section with all fields (Exec ID, Order ID, Trade ID, Date/Time, Buy/Sell,
Quantity, Price, Proceeds, Commission, Net Cash, Report Date…). Useful for
same-day imports before the Activity statement is available; rows merge and
dedupe with later Activity imports.

Note: trade confirmations carry **no realized-P&L or MTM sections**, so days
covered only by confirmations show reconciliation status *missing source data*
until the Activity statement is imported.

## 3. Manual import

Download the report from Client Portal and drop it on the **Imports** tab.
That's the entire required workflow — the token/web-service below is optional.

## 4. Optional: automatic Flex Web Service sync (disabled by default)

1. Client Portal → **Performance & Reports → Flex Web Service** → enable, and
   generate a **token** (choose a sensible expiry; treat it like a password).
2. Copy `.env.example` to `backend/.env` (or the project root for Docker) and set:

   ```ini
   IBKR_FLEX_SYNC_ENABLED=true
   IBKR_FLEX_TOKEN=<your token>
   IBKR_ACTIVITY_QUERY_ID=<activity query id>
   IBKR_TRADE_QUERY_ID=<trade confirmation query id>   # optional
   IBKR_SYNC_HOUR=6          # daily activity import at 06:00 America/Los_Angeles
   ```

3. Restart the backend. Behavior:
   - Once daily at `IBKR_SYNC_HOUR`, the backend calls `SendRequest`, parses
     the reference code, polls `GetStatement` with exponential backoff
     (5 s → 160 s), and imports the result idempotently.
   - Manual trigger: `POST /api/sync/run` with `{"report_type": "activity"}`
     or `{"report_type": "trade_confirmation"}`; status at `GET /api/sync/status`.
   - A minimum 15-minute interval between successful runs is enforced — Flex
     statements are not generated more often than that anyway.
   - Sync status is logged and stored **without** the token; the token is never
     exposed to the frontend, an API response, or the database.

The token and query IDs exist **only** in the backend environment. There is no
frontend configuration for them by design.
