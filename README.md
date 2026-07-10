# WeatherSniper Trade Journal

A **private, local-first** trade journal and P&L analytics tool for Interactive
Brokers. Import Activity Flex and Trade Confirmation Flex reports (XML or CSV),
get exact daily P&L on a dark trading-terminal calendar, and drill into every
execution, FIFO lot match, fee, event-contract settlement and reconciliation
check behind each day's number.

Handles stocks, equity/index options (partial fills, partial closes,
exercises, assignments, expirations, multi-leg orders), ForecastX forecast
contracts, Kalshi and other binary event contracts, commissions/fees, cash
settlements, Pacific-time vs. IBKR report-date differences, and duplicate
imports.

> **Journal only.** This application never places trades and never connects to
> any order-entry API. No analytics, no telemetry, no external calls (except
> the optional, explicitly-enabled IBKR Flex download).

## Quick start (Docker)

```bash
git clone <this repo>
cd Ibkr-trades
docker compose up --build
```

Open **http://localhost:5173**. The database starts seeded with clearly-labeled
**DEMO DATA** (synthetic statements — no real accounts). To start clean:

```bash
SEED_DEMO=false docker compose up --build
```

## Quick start (no Docker)

Requirements: Python 3.12+, Node 22+.

**Backend**

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/alembic upgrade head          # create/migrate the SQLite database
.venv/bin/python -m app.demo           # optional: seed synthetic DEMO data
.venv/bin/uvicorn app.main:app --reload --port 8000
```

**Frontend** (second terminal)

```bash
cd frontend
npm install
npm run dev                             # http://localhost:5173, proxies /api -> :8000
```

## Importing your statements

1. In IBKR Client Portal create Flex Queries (see
   [docs/IBKR_FLEX_SETUP.md](docs/IBKR_FLEX_SETUP.md) for the exact sections
   and fields to enable).
2. Download the report as XML (preferred) or CSV.
3. Open the **Imports** tab and upload the file. The diagnostics panel shows
   detected file type, Flex sections, row counts, recognized/unknown fields,
   duplicates, warnings and reconciliation differences.

Re-importing the same file, or overlapping date ranges, is safe: files are
deduplicated by SHA-256 and rows by stable IBKR identifiers (execID / tradeID /
transactionID).

## Running the tests

```bash
# Backend (pytest)
cd backend && .venv/bin/python -m pytest

# Lint + types
.venv/bin/ruff check app tests && .venv/bin/mypy app

# Frontend (vitest)
cd frontend && npm run test && npm run build

# End-to-end (Playwright; spins up backend + frontend itself)
cd e2e && npm install
npx playwright install chromium         # once (or set PLAYWRIGHT_CHROMIUM_PATH to an existing Chromium)
npx playwright test
```

## The three P&L views

| Toggle | Meaning |
|---|---|
| **Realized** | Profit from lots closed or settled on that Pacific calendar date (FIFO, commissions and fees allocated). |
| **Settlement** | Net cash actually posted on that date (settlements, dividends, fees…). |
| **MTM** | IBKR-reported daily mark-to-market performance including open positions (only when the report contains MTM/NAV sections). |

These are never mixed. See [docs/P_AND_L_METHODOLOGY.md](docs/P_AND_L_METHODOLOGY.md).

## Documentation

- [docs/IBKR_FLEX_SETUP.md](docs/IBKR_FLEX_SETUP.md) — creating Flex queries + optional automatic sync
- [docs/P_AND_L_METHODOLOGY.md](docs/P_AND_L_METHODOLOGY.md) — exact arithmetic, timezones, reconciliation
- [docs/FORECAST_CONTRACT_LOGIC.md](docs/FORECAST_CONTRACT_LOGIC.md) — event-contract connected transactions
- [docs/SECURITY.md](docs/SECURITY.md) — privacy model, XXE protection, secrets handling
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — REST API

## Privacy

- Imported data never leaves your machine.
- Account numbers are masked everywhere in the UI (`U***4321`).
- `private-samples/`, `uploads/`, `*.xml`, `*.csv`, `*.sqlite`, `.env` are
  gitignored (committed files under `backend/tests/fixtures/` are synthetic
  fixtures only).
- The optional IBKR Flex token lives only in the backend `.env`
  (see `.env.example`) and is never sent to the frontend or logged.
