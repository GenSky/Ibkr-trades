"""FIFO lot matching for standard securities and options.

All arithmetic is Decimal. Pro-rata allocations are quantized to 8 dp with a
remainder-to-last-match rule so allocated pieces always sum exactly to the
whole — no penny drift.

The matcher is written against a MatchPolicy seam so LIFO / specific-lot can
be added later without touching call sites.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal

from ..models import Execution

ZERO = Decimal("0")
Q8 = Decimal("0.00000001")


def q8(x: Decimal) -> Decimal:
    return x.quantize(Q8, rounding=ROUND_HALF_EVEN)


@dataclass
class Lot:
    """An open position lot. quantity is signed (+ long, - short)."""

    open_execution: Execution
    quantity: Decimal
    remaining: Decimal
    price: Decimal
    cost_remaining: Decimal  # signed open cash (buy -, short-sell +) not yet matched
    commission_remaining: Decimal  # signed
    fees_remaining: Decimal  # signed
    db_lot_id: int | None = None

    def alloc(self, qty: Decimal) -> tuple[Decimal, Decimal, Decimal]:
        """Consume qty (positive) units; return (cost, commission, fees) allocated."""
        aq = abs(self.remaining)
        assert qty <= aq
        if qty == aq:
            out = (self.cost_remaining, self.commission_remaining, self.fees_remaining)
            self.cost_remaining = self.commission_remaining = self.fees_remaining = ZERO
        else:
            frac_cost = q8(self.cost_remaining * qty / aq)
            frac_comm = q8(self.commission_remaining * qty / aq)
            frac_fees = q8(self.fees_remaining * qty / aq)
            self.cost_remaining -= frac_cost
            self.commission_remaining -= frac_comm
            self.fees_remaining -= frac_fees
            out = (frac_cost, frac_comm, frac_fees)
        self.remaining -= qty if self.remaining > 0 else -qty
        return out


@dataclass
class MatchResult:
    lot: Lot
    close_execution: Execution | None
    quantity: Decimal  # positive
    open_cost_alloc: Decimal
    close_proceeds: Decimal
    open_commission_alloc: Decimal
    close_commission_alloc: Decimal
    other_fees: Decimal
    realized_pnl: Decimal
    kind: str
    calculation: list[str] = field(default_factory=list)


class MatchPolicy:
    """FIFO. Override pick() for LIFO / specific-lot later."""

    name = "FIFO"

    def pick(self, lots: list[Lot]) -> Lot:
        return lots[0]


class LotBook:
    """Signed-lot book for one (account, instrument)."""

    def __init__(self, policy: MatchPolicy | None = None):
        self.lots: list[Lot] = []
        self.policy = policy or MatchPolicy()

    @property
    def position(self) -> Decimal:
        return sum((lot.remaining for lot in self.lots), ZERO)

    def _open(
        self, exe: Execution, qty: Decimal, cash: Decimal, comm: Decimal, fees: Decimal
    ) -> Lot:
        lot = Lot(
            open_execution=exe,
            quantity=qty,
            remaining=qty,
            price=exe.price,
            cost_remaining=cash,
            commission_remaining=comm,
            fees_remaining=fees,
        )
        self.lots.append(lot)
        return lot

    def apply(self, exe: Execution) -> tuple[list[MatchResult], list[Lot]]:
        """Apply one execution; returns (matches, newly_opened_lots)."""
        qty = Decimal(exe.quantity)
        proceeds = Decimal(exe.proceeds)
        comm = Decimal(exe.commission or 0)
        fees = Decimal(exe.other_fees or 0)
        pos = self.position

        matches: list[MatchResult] = []
        opened: list[Lot] = []

        if pos == 0 or (qty > 0) == (pos > 0):
            opened.append(self._open(exe, qty, proceeds, comm, fees))
            return matches, opened

        # Closing (fully or partially), possibly flipping through zero.
        close_qty = min(abs(qty), abs(pos))
        open_qty = abs(qty) - close_qty

        # Allocate the closing execution's cash across matches (and any flip
        # remainder) pro-rata by quantity, remainder-safe.
        total_q = abs(qty)
        cash_pool, comm_pool, fees_pool = proceeds, comm, fees

        def take(share_qty: Decimal, is_last: bool) -> tuple[Decimal, Decimal, Decimal]:
            nonlocal cash_pool, comm_pool, fees_pool
            if is_last:
                out = (cash_pool, comm_pool, fees_pool)
                cash_pool = comm_pool = fees_pool = ZERO
                return out
            c = q8(proceeds * share_qty / total_q)
            m = q8(comm * share_qty / total_q)
            f = q8(fees * share_qty / total_q)
            cash_pool -= c
            comm_pool -= m
            fees_pool -= f
            return c, m, f

        remaining_to_close = close_qty
        while remaining_to_close > 0:
            live = [lot for lot in self.lots if lot.remaining != 0]
            lot = self.policy.pick(live)
            m_qty = min(remaining_to_close, abs(lot.remaining))
            is_last_piece = (m_qty == remaining_to_close) and open_qty == 0
            c_cash, c_comm, c_fees = take(m_qty, is_last_piece)
            o_cost, o_comm, o_fees = lot.alloc(m_qty)
            realized = c_cash + o_cost + c_comm + o_comm + c_fees + o_fees
            sym = exe.instrument.symbol if exe.instrument else ""
            calc = [
                f"close proceeds {c_cash}",
                f"+ open cost {o_cost}",
                f"+ open commission (allocated) {o_comm}",
                f"+ close commission (allocated) {c_comm}",
            ]
            if o_fees or c_fees:
                calc.append(f"+ other fees {o_fees + c_fees}")
            calc.append(f"= realized {realized} ({sym} x {m_qty}, {self.policy.name})")
            matches.append(
                MatchResult(
                    lot=lot,
                    close_execution=exe,
                    quantity=m_qty,
                    open_cost_alloc=o_cost,
                    close_proceeds=c_cash,
                    open_commission_alloc=o_comm,
                    close_commission_alloc=c_comm,
                    other_fees=o_fees + c_fees,
                    realized_pnl=realized,
                    kind=exe.kind if exe.kind != "trade" else "trade",
                    calculation=calc,
                )
            )
            remaining_to_close -= m_qty
            if lot.remaining == 0 and lot in self.lots:
                self.lots.remove(lot)

        if open_qty > 0:  # flip through zero: remainder opens an opposite lot
            flip_qty = open_qty if qty > 0 else -open_qty
            opened.append(self._open(exe, flip_qty, cash_pool, comm_pool, fees_pool))
            cash_pool = comm_pool = fees_pool = ZERO

        return matches, opened
