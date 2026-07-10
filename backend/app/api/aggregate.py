"""Shared per-day aggregation with filters, used by /calendar and /days."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    CashEvent,
    DailyPnl,
    Execution,
    LotMatch,
    ManualAdjustment,
)
from .helpers import ZERO, Filters


@dataclass
class DayAgg:
    realized: Decimal = ZERO
    gross: Decimal = ZERO
    settlement: Decimal = ZERO
    mtm: Decimal | None = None
    commissions: Decimal = ZERO
    other_fees: Decimal = ZERO
    executions: int = 0
    instruments: set = field(default_factory=set)
    adjustments: Decimal = ZERO
    unresolved: bool = False

    @property
    def has_activity(self) -> bool:
        return self.executions > 0 or self.realized != 0 or self.settlement != 0


def compute_days(db: Session, start: dt.date, end: dt.date, f: Filters) -> dict[dt.date, DayAgg]:
    days: dict[dt.date, DayAgg] = defaultdict(DayAgg)

    matches = db.scalars(
        select(LotMatch)
        .options(selectinload(LotMatch.instrument))
        .where(LotMatch.close_date_pacific >= start, LotMatch.close_date_pacific <= end)
    )
    for m in matches:
        if f.account_id and m.account_id != f.account_id:
            continue
        if not f.match_instrument(m.instrument):
            continue
        d = days[m.close_date_pacific]
        d.realized += Decimal(m.realized_pnl)
        d.gross += Decimal(m.close_proceeds) + Decimal(m.open_cost_alloc)

    execs = db.scalars(
        select(Execution)
        .options(selectinload(Execution.instrument))
        .where(Execution.date_pacific >= start, Execution.date_pacific <= end)
    )
    for e in execs:
        if not f.match_execution(e):
            continue
        d = days[e.date_pacific]
        d.executions += 1
        d.instruments.add(e.instrument_id)
        d.commissions += Decimal(e.commission or 0)
        d.other_fees += Decimal(e.other_fees or 0)
        if e.unresolved:
            d.unresolved = True

    cash = db.scalars(
        select(CashEvent)
        .options(selectinload(CashEvent.instrument))
        .where(CashEvent.date_pacific >= start, CashEvent.date_pacific <= end)
    )
    for ce in cash:
        if ce.duplicate_of_execution_id:
            continue
        if f.account_id and ce.account_id != f.account_id:
            continue
        if f.has_instrument_filter:
            if ce.instrument is None or not f.match_instrument(ce.instrument):
                continue
        days[ce.date_pacific].settlement += Decimal(ce.amount)

    # MTM is account-level: only meaningful without instrument-level filters.
    if not f.has_instrument_filter:
        mtm_by_day: dict[dt.date, Decimal] = defaultdict(lambda: ZERO)
        mtm_seen: set[dt.date] = set()
        for dp in db.scalars(
            select(DailyPnl).where(DailyPnl.date_pacific >= start, DailyPnl.date_pacific <= end)
        ):
            if f.account_id and dp.account_id != f.account_id:
                continue
            if dp.unresolved:
                days[dp.date_pacific].unresolved = True
            if dp.mtm_pnl is not None:
                mtm_by_day[dp.date_pacific] += Decimal(dp.mtm_pnl)
                mtm_seen.add(dp.date_pacific)
        for day in mtm_seen:
            days[day].mtm = mtm_by_day[day]
    else:
        for dp in db.scalars(
            select(DailyPnl).where(
                DailyPnl.date_pacific >= start, DailyPnl.date_pacific <= end, DailyPnl.unresolved
            )
        ):
            if f.account_id and dp.account_id != f.account_id:
                continue
            if dp.date_pacific in days:
                days[dp.date_pacific].unresolved = True

    # Manual adjustments are journal-wide (not account/instrument scoped).
    for adj in db.scalars(
        select(ManualAdjustment).where(ManualAdjustment.date >= start, ManualAdjustment.date <= end)
    ):
        days[adj.date].adjustments += Decimal(adj.amount)

    return dict(days)


def metric_value(agg: DayAgg, metric: str) -> Decimal | None:
    if metric == "realized":
        return agg.realized
    if metric == "settlement":
        return agg.settlement
    return agg.mtm


def summarize(days: dict[dt.date, DayAgg], metric: str, ytd: Decimal) -> dict:
    from .helpers import s

    active = {d: a for d, a in days.items() if a.has_activity or (metric == "mtm" and a.mtm)}
    vals: dict[dt.date, Decimal] = {}
    for d, a in active.items():
        v = metric_value(a, metric)
        if v is not None:
            vals[d] = v
    wins = {d: v for d, v in vals.items() if v > 0}
    losses = {d: v for d, v in vals.items() if v < 0}
    total = sum(vals.values(), ZERO)
    fees = sum((a.commissions + a.other_fees for a in days.values()), ZERO)
    win_rate = (
        (Decimal(len(wins)) / Decimal(len(vals)) * 100).quantize(Decimal("0.1")) if vals else None
    )
    sum_wins = sum(wins.values(), ZERO)
    sum_losses = sum(losses.values(), ZERO)
    profit_factor = (
        (sum_wins / abs(sum_losses)).quantize(Decimal("0.01")) if sum_losses != 0 else None
    )
    best = max(vals.items(), key=lambda kv: kv[1], default=None)
    worst = min(vals.items(), key=lambda kv: kv[1], default=None)
    return {
        "month_pnl": s(total),
        "ytd_pnl": s(ytd),
        "active_days": len(vals),
        "winning_days": len(wins),
        "losing_days": len(losses),
        "win_rate": str(win_rate) if win_rate is not None else None,
        "avg_win": s((sum_wins / len(wins)).quantize(Decimal("0.01"))) if wins else None,
        "avg_loss": s((sum_losses / len(losses)).quantize(Decimal("0.01"))) if losses else None,
        "profit_factor": str(profit_factor) if profit_factor is not None else None,
        "total_fees": s(fees),
        "best_day": {"date": best[0].isoformat(), "pnl": s(best[1])} if best else None,
        "worst_day": {"date": worst[0].isoformat(), "pnl": s(worst[1])} if worst else None,
    }
