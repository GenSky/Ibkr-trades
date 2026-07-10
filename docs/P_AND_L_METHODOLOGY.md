# P&L Methodology

All monetary math uses Python `Decimal` end to end — binary floating point is
rejected at the database layer (`Money` type stores exact decimal text).
Amounts cross the API as **strings**.

## Sign conventions

- Quantity: signed (+ buy/long, − sell/short).
- Proceeds: signed trade cash excluding fees (sell +, buy −).
- Commissions / fees: signed costs (negative).
- Net cash: `proceeds + commission + other fees` (or IBKR's reported
  `netCash` when present, which is cross-checked).

## Timezones and dates

The journal buckets activity by the **America/Los_Angeles calendar date of the
execution**. For every row we preserve:

| Field | Meaning |
|---|---|
| `ts_raw` | IBKR's literal timestamp string |
| `ts_utc` | parsed and converted to UTC |
| `ts_pacific` | ISO-8601 in America/Los_Angeles (with offset) |
| `date_pacific` | Pacific-local calendar date (**the bucketing date**) |
| `report_date` | IBKR's reportDate |
| `settle_date` | settlement date when provided |

Rules:

- A date is **never** derived by truncating a UTC timestamp; the aware
  timestamp is converted to Pacific first (`22:00 ET Mar 3` = `03:00 UTC
  Mar 4` = **Mar 3** Pacific).
- Report timestamps without an explicit offset are assumed to be in
  `IBKR_REPORT_TIMEZONE` (default `America/New_York` — the usual Flex
  configuration). Explicit offsets and trailing `EST`/`EDT`… abbreviations win.
- Date-only values are parsed as **midday** in the report timezone so DST
  transitions can't flip the local date.

## Realized P&L (FIFO)

Lots are matched FIFO per (account, instrument). The matcher is policy-driven
so LIFO / specific-lot can be added later (`MatchPolicy.pick`).

For each matched piece:

```
realized = close proceeds (allocated)
         + open cost (allocated)                # negative for longs
         + open commission (allocated pro-rata by quantity)
         + close commission (allocated pro-rata)
         + other fees (allocated)
```

Allocations are quantized to 8 dp with a **remainder-to-last-piece** rule so
the pieces always sum exactly to the whole — no penny drift (tested).

- **Partial closes** consume the oldest lot(s) first; the remaining lot keeps
  the unallocated remainder of its opening cost/commission.
- **Shorts** work with the same formula (open "cost" is positive proceeds).
- **Flips through zero** close the existing position and open an opposite lot
  with the leftover quantity and cash.

### Options

- The multiplier is **read from the report**; proceeds arrive already
  multiplied. A missing multiplier on an option row falls back to 100 **with a
  visible import warning** asking for verification — never silently.
- BTO/STC/STO/BTC are just signed quantities to the matcher.
- **Expiration** (`notes Ep` / BookExpire): a closing execution with zero
  proceeds; realized = the full (remaining) premium ± costs, `kind=expiration`.
- **Assignment / exercise** (`notes A` / `Ex`): the option leg closes at its
  booked price (usually 0), realizing the premium (`kind=assignment/exercise`);
  the delivered stock row opens a normal stock lot at the strike. The
  `OptionEAE` section is stored raw but not double-counted.
- **Multi-leg orders** stay separate legs for P&L; they are grouped in the UI
  by shared IB Order ID / Order Reference.

### Event contracts

See [FORECAST_CONTRACT_LOGIC.md](FORECAST_CONTRACT_LOGIC.md). IBKR's
`fifoPnlRealized` is **not used** for event rows.

## The three daily views (never mixed)

1. **Realized P&L** — sum of lot-match realized amounts whose close (or
   settlement) fell on that Pacific date.
2. **Settlement cash** — net cash events posted that date (event settlements,
   dividends, fees, interest, deposits…), excluding rows identified as
   duplicates of trade-side settlements.
3. **MTM P&L** — IBKR's own daily mark-to-market total (MTM Performance
   Summary, or Change in NAV) keyed by report date. Empty when the imported
   reports contain no such section; never approximated.

Manual adjustments are stored separately, shown separately, and only ever
appear in explicitly-labeled *adjusted* totals.

## Reconciliation

Per (account, day), tolerance **$0.01**:

| Check | Ours | Theirs |
|---|---|---|
| `realized_pnl` | FIFO realized (non-event instruments) | Σ `fifoPnlRealized` on closing executions, bucketed by **report date** |
| `execution_cash` | `proceeds + commission + fees` | reported `netCash` per execution |
| `nav_change` | reported MTM total | `endingValue − startingValue` |

Statuses:

- **reconciled** — within tolerance.
- **reconciled_timing** — daily values differ but the ±1-day window nets to
  within tolerance (Pacific-date vs. report-date bucketing, e.g. trades after
  21:00 PT).
- **unresolved** — a real difference (also set when any event group or row is
  unresolved). Unresolved days get a distinct border on the calendar. A day is
  never labeled reconciled while anything on it is unresolved.
- **missing_source** — the imported reports carry no comparable value (e.g.
  trade confirmations only).

Event-contract realized P&L is excluded from the `realized_pnl` comparison
because IBKR's field is unreliable there; those rows are instead validated
through the connected-transaction cash itself.
