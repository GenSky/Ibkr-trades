"""Event-contract (ForecastX / Kalshi / binary) connected-transaction engine.

Event contracts can't be matched per-row: closing one side may be booked as
multiple SELL rows plus a BUY of the complementary side, and the economic
result is the signed net cash of the whole connected transaction. IBKR's
fifoPnlRealized is unreliable for these rows and is never used here.

Model:
  * Rows for one account and one *market* (both sides of a binary pair) form
    an EventGroup.
  * "Exposure" is signed toward the primary side (the first instrument seen):
    +1 for each primary contract held, -1 for each complementary contract
    held. Buying the complement while holding the primary reduces exposure —
    that's the paired close.
  * Rows are clustered by shared orderID / orderReference or timestamp
    proximity (<=180s). A cluster that reduces exposure realizes:
        cluster net cash + allocated opening cost of the exposure closed.
  * Settlements use the actual reported cash amount, on the settlement's
    Pacific date — payouts are never inferred from market metadata.
  * Anything ambiguous is marked unresolved and surfaced — never guessed.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..models import CashEvent, Execution, Instrument
from .matching import ZERO, q8

_SIDE_SUFFIX = re.compile(r"[.\-_/](YES|NO|Y|N|UP|DOWN|OVER|UNDER)$", re.IGNORECASE)
CLUSTER_WINDOW_SECONDS = 180


def market_key(inst: Instrument) -> str:
    if inst.underlying_symbol:
        return inst.underlying_symbol.upper()
    return _SIDE_SUFFIX.sub("", (inst.symbol or "").upper())


@dataclass
class EvLot:
    open_execution: Execution
    quantity: Decimal  # signed exposure
    remaining: Decimal
    cost_remaining: Decimal  # signed net cash of the opening row(s)
    fees: Decimal  # informational (already inside cost_remaining via net cash)

    def alloc(self, qty: Decimal) -> Decimal:
        aq = abs(self.remaining)
        if qty >= aq:
            out = self.cost_remaining
            self.cost_remaining = ZERO
            self.remaining = ZERO
            return out
        piece = q8(self.cost_remaining * qty / aq)
        self.cost_remaining -= piece
        self.remaining -= qty if self.remaining > 0 else -qty
        return piece


@dataclass
class EvMatch:
    """A realized piece of an event group (cluster close or settlement)."""

    lot: EvLot | None
    close_execution: Execution | None
    close_cash_event: CashEvent | None
    quantity: Decimal
    open_cost_alloc: Decimal
    close_cash: Decimal
    realized_pnl: Decimal
    close_date_pacific: dt.date
    kind: str  # trade | settlement
    calculation: list[str] = field(default_factory=list)


@dataclass
class EvGroupResult:
    account_db_id: int
    market: str
    venue: str | None
    executions: list[Execution]
    lots: list[EvLot] = field(default_factory=list)
    matches: list[EvMatch] = field(default_factory=list)
    settlement_cash_events: list[CashEvent] = field(default_factory=list)
    unresolved: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def opening_cost(self) -> Decimal:
        return sum((Decimal(m.open_cost_alloc) for m in self.matches), ZERO) + sum(
            (lot.cost_remaining for lot in self.lots if lot.remaining != 0), ZERO
        )

    @property
    def closing_cash(self) -> Decimal:
        return sum((m.close_cash for m in self.matches if m.kind == "trade"), ZERO)

    @property
    def settlement_amount(self) -> Decimal:
        return sum((m.close_cash for m in self.matches if m.kind == "settlement"), ZERO)

    @property
    def fees(self) -> Decimal:
        return sum(
            (Decimal(e.commission or 0) + Decimal(e.other_fees or 0) for e in self.executions), ZERO
        )

    @property
    def net_pnl(self) -> Decimal:
        return sum((m.realized_pnl for m in self.matches), ZERO)

    def calculation_lines(self) -> list[str]:
        lines = [f"market {self.market}"]
        open_total = ZERO
        for m in self.matches:
            open_total += m.open_cost_alloc
        lines.append(f"opening cost (matched) {open_total}")
        if self.closing_cash:
            lines.append(f"+ closing rows net cash {self.closing_cash}")
        if self.settlement_amount:
            lines.append(f"+ settlement cash {self.settlement_amount}")
        lines.append(f"= net P&L {self.net_pnl}  (fees of {self.fees} already inside net cash)")
        rem = [lot for lot in self.lots if lot.remaining != 0]
        if rem:
            qty = sum((lot.remaining for lot in rem), ZERO)
            cost = sum((lot.cost_remaining for lot in rem), ZERO)
            lines.append(f"open exposure remaining {qty} (cost {cost}) — not yet realized")
        return lines


def _net_cash(e: Execution) -> Decimal:
    if e.net_cash is not None:
        return Decimal(e.net_cash)
    return Decimal(e.proceeds) + Decimal(e.commission or 0) + Decimal(e.other_fees or 0)


def _cluster(rows: list[Execution]) -> list[list[Execution]]:
    clusters: list[list[Execution]] = []
    for row in rows:
        placed = False
        if clusters:
            last = clusters[-1]
            same_order = row.order_id and any(
                row.order_id == r.order_id for r in last if r.order_id
            )
            same_ref = row.order_reference and any(
                row.order_reference == r.order_reference for r in last if r.order_reference
            )
            close_in_time = False
            if row.ts_utc and last[-1].ts_utc:
                close_in_time = (
                    abs((row.ts_utc - last[-1].ts_utc).total_seconds()) <= CLUSTER_WINDOW_SECONDS
                )
            if same_order or same_ref or close_in_time:
                last.append(row)
                placed = True
        if not placed:
            clusters.append([row])
    return clusters


def process_event_group(
    account_db_id: int,
    market: str,
    executions: list[Execution],
    settlements: list[CashEvent],
) -> EvGroupResult:
    executions = sorted(executions, key=lambda e: (e.ts_utc or e.date_pacific, e.id))
    primary_inst_id = executions[0].instrument_id if executions else None
    venue = None
    for e in executions:
        if e.instrument and e.instrument.event_venue:
            venue = e.instrument.event_venue
            break

    group = EvGroupResult(
        account_db_id=account_db_id, market=market, venue=venue, executions=executions
    )
    lots = group.lots

    def position() -> Decimal:
        return sum((lot.remaining for lot in lots), ZERO)

    def exposure_delta(e: Execution) -> Decimal:
        q = Decimal(e.quantity)
        return q if e.instrument_id == primary_inst_id else -q

    for cluster in _cluster(executions):
        delta = sum((exposure_delta(e) for e in cluster), ZERO)
        cash = sum((_net_cash(e) for e in cluster), ZERO)
        pos = position()

        if delta == 0:
            if len(cluster) == 1:
                continue  # zero-qty row, nothing to do
            group.unresolved = True
            for e in cluster:
                e.unresolved = True
            group.notes.append(
                f"cluster of {len(cluster)} rows nets to zero exposure change (cash {cash}); needs review"
            )
            continue

        if pos == 0 or (delta > 0) == (pos > 0):
            # Opening: one lot per row so multiple opening prices stay distinct.
            for e in cluster:
                d = exposure_delta(e)
                if d == 0:
                    continue
                lots.append(
                    EvLot(
                        open_execution=e,
                        quantity=d,
                        remaining=d,
                        cost_remaining=_net_cash(e),
                        fees=Decimal(e.commission or 0) + Decimal(e.other_fees or 0),
                    )
                )
            continue

        # Closing cluster (paired SELL + complementary BUY handled naturally:
        # both reduce exposure and their cash is summed).
        close_qty = min(abs(delta), abs(pos))
        flip_qty = abs(delta) - close_qty
        cash_pool = cash
        if flip_qty > 0:
            flip_cash = q8(cash * flip_qty / abs(delta))
            cash_pool = cash - flip_cash
            flip_signed = flip_qty if delta > 0 else -flip_qty
            lots_after = EvLot(
                open_execution=cluster[-1],
                quantity=flip_signed,
                remaining=flip_signed,
                cost_remaining=flip_cash,
                fees=ZERO,
            )
            group.notes.append(
                f"cluster reversed through zero by {flip_qty}; remainder opened as a new lot"
            )
        else:
            lots_after = None

        close_date = max(e.date_pacific for e in cluster)
        last_exec = cluster[-1]
        remaining_to_close = close_qty
        pool = cash_pool
        while remaining_to_close > 0 and lots:
            lot = next((lot for lot in lots if lot.remaining != 0), None)
            if lot is None:
                break
            m_qty = min(remaining_to_close, abs(lot.remaining))
            is_last = m_qty == remaining_to_close
            piece_cash = pool if is_last else q8(cash_pool * m_qty / close_qty)
            pool -= piece_cash
            open_alloc = lot.alloc(m_qty)
            realized = piece_cash + open_alloc
            group.matches.append(
                EvMatch(
                    lot=lot,
                    close_execution=last_exec,
                    close_cash_event=None,
                    quantity=m_qty,
                    open_cost_alloc=open_alloc,
                    close_cash=piece_cash,
                    realized_pnl=realized,
                    close_date_pacific=close_date,
                    kind="trade",
                    calculation=[
                        f"connected closing rows net cash (allocated) {piece_cash}",
                        f"+ opening cost (allocated) {open_alloc}",
                        f"= realized {realized}  ({market} x {m_qty}, connected transaction of "
                        f"{len(cluster)} row(s))",
                    ],
                )
            )
            remaining_to_close -= m_qty
            if lot.remaining == 0:
                lots.remove(lot)
        if lots_after is not None:
            lots.append(lots_after)

    # Settlements: actual reported cash only.
    for ce in sorted(settlements, key=lambda c: (c.date_pacific, c.id)):
        group.settlement_cash_events.append(ce)
        amount = Decimal(ce.amount)
        pos = position()
        if pos != 0:
            # Settlement closes ALL remaining exposure at the reported amount.
            total_qty = abs(pos)
            pool = amount
            live = [lot for lot in lots if lot.remaining != 0]
            for i, lot in enumerate(live):
                m_qty = abs(lot.remaining)
                is_last = i == len(live) - 1
                piece = pool if is_last else q8(amount * m_qty / total_qty)
                pool -= piece
                open_alloc = lot.alloc(m_qty)
                realized = piece + open_alloc
                group.matches.append(
                    EvMatch(
                        lot=lot,
                        close_execution=None,
                        close_cash_event=ce,
                        quantity=m_qty,
                        open_cost_alloc=open_alloc,
                        close_cash=piece,
                        realized_pnl=realized,
                        close_date_pacific=ce.date_pacific,
                        kind="settlement",
                        calculation=[
                            f"reported settlement cash (allocated) {piece}",
                            f"+ opening cost (allocated) {open_alloc}",
                            f"= realized {realized}  ({market} x {m_qty}, settled)",
                        ],
                    )
                )
            lots[:] = [lot for lot in lots if lot.remaining != 0]
        elif group.matches or group.executions:
            # Payout on a fully paired/closed position: pure cash, realized on
            # the settlement date.
            group.matches.append(
                EvMatch(
                    lot=None,
                    close_execution=None,
                    close_cash_event=ce,
                    quantity=ZERO,
                    open_cost_alloc=ZERO,
                    close_cash=amount,
                    realized_pnl=amount,
                    close_date_pacific=ce.date_pacific,
                    kind="settlement",
                    calculation=[
                        f"reported settlement cash {amount} on fully paired position",
                        f"= realized {amount}",
                    ],
                )
            )
        else:
            group.unresolved = True
            group.notes.append(
                f"settlement of {amount} on {ce.date_pacific} has no matching executions; needs review"
            )

    if any(lot.remaining != 0 for lot in lots):
        # Open exposure is fine (position still open) — only note it.
        pass
    return group
