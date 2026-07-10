"""Reconciliation of calculated values against IBKR-reported values.

Per (account, day):
  * realized_pnl        — our FIFO realized vs the sum of fifoPnlRealized on
                          non-event closing executions (event rows excluded:
                          IBKR's realized field is unreliable for them).
  * execution_cash      — our proceeds+commission+fees vs reported netCash.
  * mtm                 — MTMPerformance / ChangeInNAV totals populate the MTM
                          view; when both NAV endpoints exist their difference
                          is cross-checked.

Tolerance $0.01. A day whose realized differs but whose ±1-day window nets to
within tolerance is 'reconciled_timing' (report-date vs Pacific-date skew).
A day is never labeled reconciled while anything on it is unresolved.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    DailyPnl,
    Execution,
    LotMatch,
    ReconciliationResult,
    ReportedDaily,
)

TOLERANCE = Decimal("0.01")
ZERO = Decimal("0")


def reconcile_days(db: Session) -> None:
    matches = list(db.scalars(select(LotMatch)))
    executions = list(db.scalars(select(Execution).options(selectinload(Execution.instrument))))
    daily = {(d.account_id, d.date_pacific): d for d in db.scalars(select(DailyPnl))}
    reported_mtm: dict[tuple[int, dt.date], ReportedDaily] = {}
    for rd in db.scalars(select(ReportedDaily)):
        if rd.source in ("MTMPerformance", "ChangeInNAV"):
            key = (rd.account_id, rd.report_date)
            if key not in reported_mtm or rd.source == "MTMPerformance":
                reported_mtm[key] = rd

    ours_by_day: dict[tuple[int, dt.date], Decimal] = defaultdict(lambda: ZERO)
    ours_nonevent: dict[tuple[int, dt.date], Decimal] = defaultdict(lambda: ZERO)
    for m in matches:
        key = (m.account_id, m.close_date_pacific)
        ours_by_day[key] += Decimal(m.realized_pnl)
        inst = m.instrument
        if not (inst and inst.is_event_contract):
            ours_nonevent[key] += Decimal(m.realized_pnl)

    reported_by_day: dict[tuple[int, dt.date], Decimal] = defaultdict(lambda: ZERO)
    reported_seen: set[tuple[int, dt.date]] = set()
    for e in executions:
        if e.instrument and e.instrument.is_event_contract:
            continue
        if e.ibkr_realized_pnl is None:
            continue
        # IBKR buckets fifoPnlRealized by reportDate; Pacific-date bucketing can
        # legitimately differ by a day (the timing-difference case).
        key = (e.account_id, e.report_date or e.date_pacific)
        reported_by_day[key] += Decimal(e.ibkr_realized_pnl)
        reported_seen.add(key)

    all_days = set(daily) | set(ours_by_day) | reported_seen
    for key in sorted(all_days, key=lambda k: (k[0], k[1])):
        account_id, day = key
        results: list[ReconciliationResult] = []

        ours = ours_nonevent.get(key, ZERO)
        if key in reported_seen:
            reported = reported_by_day[key]
            diff = ours - reported
            if abs(diff) <= TOLERANCE:
                status = "reconciled"
                note = None
            else:
                # ±1-day window: report-date bucketing vs Pacific execution date
                w_ours = sum(
                    (
                        ours_nonevent.get((account_id, day + dt.timedelta(days=o)), ZERO)
                        for o in (-1, 0, 1)
                    ),
                    ZERO,
                )
                w_rep = sum(
                    (
                        reported_by_day.get((account_id, day + dt.timedelta(days=o)), ZERO)
                        for o in (-1, 0, 1)
                    ),
                    ZERO,
                )
                if abs(w_ours - w_rep) <= TOLERANCE:
                    status = "reconciled_timing"
                    note = "matches IBKR within ±1 day (report-date vs Pacific-date difference)"
                else:
                    status = "unresolved"
                    note = "calculated realized P&L differs from IBKR fifoPnlRealized"
            results.append(
                ReconciliationResult(
                    scope="day",
                    key=day.isoformat(),
                    account_id=account_id,
                    field="realized_pnl",
                    ours=ours,
                    reported=reported,
                    difference=diff,
                    status=status,
                    note=note,
                )
            )
        else:
            results.append(
                ReconciliationResult(
                    scope="day",
                    key=day.isoformat(),
                    account_id=account_id,
                    field="realized_pnl",
                    ours=ours,
                    reported=None,
                    difference=None,
                    status="missing_source",
                    note="IBKR realized P&L not present in imported reports",
                )
            )

        # execution cash cross-check: netCash vs proceeds+commission+fees
        cash_diff = ZERO
        have_netcash = False
        for e in executions:
            if (e.account_id, e.date_pacific) != key or e.net_cash is None:
                continue
            have_netcash = True
            computed = Decimal(e.proceeds) + Decimal(e.commission or 0) + Decimal(e.other_fees or 0)
            cash_diff += Decimal(e.net_cash) - computed
        if have_netcash:
            results.append(
                ReconciliationResult(
                    scope="day",
                    key=day.isoformat(),
                    account_id=account_id,
                    field="execution_cash",
                    ours=cash_diff,
                    reported=ZERO,
                    difference=cash_diff,
                    status="reconciled" if abs(cash_diff) <= TOLERANCE else "unresolved",
                    note=None
                    if abs(cash_diff) <= TOLERANCE
                    else "reported netCash disagrees with proceeds+commission+fees",
                )
            )

        rep = reported_mtm.get(key)
        drow = daily.get(key)
        if rep is not None and rep.mtm_total is not None:
            if drow is not None:
                drow.mtm_pnl = rep.mtm_total
            else:
                db.add(
                    DailyPnl(
                        account_id=account_id,
                        date_pacific=day,
                        realized_pnl=ZERO,
                        settlement_cash=ZERO,
                        mtm_pnl=rep.mtm_total,
                        gross_pnl=ZERO,
                        commissions=ZERO,
                        other_fees=ZERO,
                    )
                )
            if rep.nav_start is not None and rep.nav_end is not None:
                nav_delta = Decimal(rep.nav_end) - Decimal(rep.nav_start)
                diff = Decimal(rep.mtm_total) - nav_delta
                results.append(
                    ReconciliationResult(
                        scope="day",
                        key=day.isoformat(),
                        account_id=account_id,
                        field="nav_change",
                        ours=rd.mtm_total,
                        reported=nav_delta,
                        difference=diff,
                        status="reconciled" if abs(diff) <= TOLERANCE else "unresolved",
                        note=None
                        if abs(diff) <= TOLERANCE
                        else "MTM total disagrees with NAV change",
                    )
                )

        db.add_all(results)
        if drow is not None:
            if any(r.status == "unresolved" for r in results):
                drow.unresolved = True

    # MTM-only days (reported summaries on days without trades)
    for (account_id, day), rd in reported_mtm.items():
        if (account_id, day) not in all_days and rd.mtm_total is not None:
            db.add(
                DailyPnl(
                    account_id=account_id,
                    date_pacific=day,
                    realized_pnl=ZERO,
                    settlement_cash=ZERO,
                    mtm_pnl=rd.mtm_total,
                    gross_pnl=ZERO,
                    commissions=ZERO,
                    other_fees=ZERO,
                )
            )


def day_status(results: list[ReconciliationResult], unresolved_flag: bool) -> str:
    """Aggregate a day's check rows into one status. Never 'reconciled' when
    anything is unresolved."""
    if unresolved_flag or any(r.status == "unresolved" for r in results):
        return "unresolved"
    if not results or all(r.status == "missing_source" for r in results):
        return "missing_source"
    if any(r.status == "reconciled_timing" for r in results):
        return "reconciled_timing"
    return "reconciled"
