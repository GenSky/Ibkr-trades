# Forecast / Event Contract Logic

ForecastX, Kalshi and similar binary event contracts cannot be journaled like
stocks: IBKR's `fifoPnlRealized` is often zero or economically wrong for them,
and a single "exit" can be booked as several generated rows across **both**
sides of the market. This engine treats each market as a **connected
transaction** and computes P&L from signed net cash.

## Identification (configurable)

A row is classified as an event contract when **any** rule matches
(`app/importers/adapters/base.py → EventContractRules`):

- Exchange ∈ {FORECASTX, FCASTX, FORECASTEX, KALSHI, EVENTX}
- Asset category ∈ {EVENT, EVT, EVTCON, FORECAST}
- Symbol prefix ∈ {`FX.`, `FCX.`, `KX`}
- Description matches patterns (FORECAST, KALSHI, HIGH/LOW TEMP, "WILL … BE/EXCEED/REACH", …)

Extend the rule sets for new venues — identification is data-driven.

## The market (group) key

Both sides of a binary pair belong to one market:
`underlyingSymbol` when present, else the symbol with a trailing side token
stripped (`.YES`/`.NO`/`-Y`/`-N`/`UP`/`DOWN`/`OVER`/`UNDER`). All executions
and settlements for one (account, market) form an **event group** shown as a
unit in the day drawer.

## Exposure model

Let the **primary side** be the first instrument traded in the group.

```
exposure = contracts held (primary) − contracts held (complement)
```

Buying the complementary side while holding the primary **reduces exposure** —
that is exactly the "paired close": e.g. holding 10 YES, an exit booked as
`SELL 6 YES + BUY 4 NO` changes exposure by −10 and flattens the position.

## Row clustering

Rows are clustered into one economic action when they share an IB Order ID /
Order Reference, or fall within 180 s of the previous row of the cluster.
A cluster is processed atomically:

- **Opens** (moves exposure away from zero): one lot **per row**, so multiple
  opening prices remain distinct for FIFO.
- **Closes** (moves exposure toward zero):

  ```
  realized = cluster net cash (all SELL rows + complementary BUY rows,
             each = proceeds + commission + fees, reported netCash preferred)
           + opening cost allocated FIFO to the exposure closed
  ```

  recognized on the Pacific date of the cluster's last row. Cash is allocated
  across consumed lots pro-rata with a remainder-safe rule.
- A cluster netting to **zero** exposure change is ambiguous → its rows are
  flagged **unresolved** and surfaced. Nothing is guessed.

## Settlements

- Only the **actual reported** settlement/cash amount is used — a payout is
  never inferred from the market's metadata or weather data ($0 / $0.50 / $1
  are all possible and only the report knows).
- A settlement against **open exposure** closes all remaining lots at the
  reported amount on the settlement's Pacific date
  (`realized = settlement cash + remaining opening cost`); a `$0` settlement
  realizes the full loss of the opening cost.
- A settlement on a **fully paired** position (no open exposure) is pure cash,
  realized on the settlement date.
- Settlements typically post **the day after** the final execution; they bucket
  to their own date (tested).

## Double-count protection

If the same settlement appears both as a Trades row (e.g. an expiry booked at
the settlement price) and as a Cash Transaction — same account, market,
Pacific date and amount — the cash row is marked
`duplicate_of_execution_id` and excluded from P&L and settlement-cash totals.

## Unresolved, never guessed

Marked unresolved (amber border on the calendar, warning in the drawer):

- settlement cash with no matching executions,
- clusters with zero net exposure change,
- anything the exposure model cannot attribute.

Unresolved groups force the day's reconciliation status to **unresolved**.

## Worked example (paired close, from the test fixtures)

```
Jun 15  BUY 10 FX.HIGHCHI.26JUN20.YES @0.40, fee 0.10   net cash −4.10   exposure +10
Jun 17  SELL 6 YES @0.62, fee 0.06                      net cash +3.66 ┐ one cluster,
Jun 17  BUY  4 NO  @0.38, fee 0.04                      net cash −1.56 ┘ exposure −10

realized (Jun 17) = (3.66 − 1.56) + (−4.10) = −2.00
```

The day drawer shows all three legs, the opening cost, closing cash, fees and
the exact calculation lines.
