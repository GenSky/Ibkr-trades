"""Rebuild all derived P&L state from the normalized ledger.

Runs after every import. Derived tables (position_lots, lot_matches,
event_groups, settlements, daily_pnl, reconciliation_results) are recomputed
from executions + cash_events, so imports are order-independent and
re-imports are idempotent. Imported records themselves are never modified.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from ..models import (
    CashEvent,
    DailyPnl,
    EventGroup,
    Execution,
    Fee,
    LotMatch,
    PositionLot,
    ReconciliationResult,
    Settlement,
)
from .events import market_key, process_event_group
from .matching import ZERO, LotBook
from .reconcile import reconcile_days

SETTLEMENT_TYPES = {"event_settlement", "settlement"}


def rebuild_derived(db: Session) -> None:
    # Clear references into derived tables before dropping them (FKs are ON).
    db.execute(update(Execution).values(event_group_id=None, unresolved=False))
    db.execute(update(CashEvent).values(duplicate_of_execution_id=None))
    for table in (
        LotMatch,
        Settlement,
        PositionLot,
        Fee,
        EventGroup,
        DailyPnl,
        ReconciliationResult,
    ):
        db.execute(delete(table))
    db.flush()

    executions: list[Execution] = list(
        db.scalars(
            select(Execution)
            .options(selectinload(Execution.instrument), selectinload(Execution.account))
            .order_by(Execution.ts_utc, Execution.id)
        )
    )
    cash_events: list[CashEvent] = list(
        db.scalars(select(CashEvent).options(selectinload(CashEvent.instrument)))
    )
    for e in executions:
        e.unresolved = False
        e.event_group_id = None

    # ---- settlement double-count guard -------------------------------------
    # A settlement sometimes appears both as a Trades row (e.g. expiry booked
    # at settlement price) and as a Cash Transaction. Count it once.
    for ce in cash_events:
        ce.duplicate_of_execution_id = None
        if ce.type not in SETTLEMENT_TYPES or not ce.instrument_id:
            continue
        ce_mk = market_key(ce.instrument) if ce.instrument else None
        for e in executions:
            if (
                e.account_id == ce.account_id
                and e.instrument
                and e.instrument.is_event_contract
                and market_key(e.instrument) == ce_mk
                and e.kind in ("expiration", "trade")
                and e.date_pacific == ce.date_pacific
                and e.net_cash is not None
                and Decimal(e.net_cash) == Decimal(ce.amount)
                and Decimal(ce.amount) != 0
                and e.kind == "expiration"
            ):
                ce.duplicate_of_execution_id = e.id
                break

    # ---- split standard vs event-contract executions -----------------------
    std_execs = [e for e in executions if not (e.instrument and e.instrument.is_event_contract)]
    ev_execs = [e for e in executions if e.instrument and e.instrument.is_event_contract]

    fees_rows: list[Fee] = []
    for e in executions:
        if Decimal(e.commission or 0) != 0:
            fees_rows.append(
                Fee(
                    execution_id=e.id,
                    account_id=e.account_id,
                    date_pacific=e.date_pacific,
                    kind="commission",
                    amount=e.commission,
                    description=f"commission {e.instrument.symbol if e.instrument else ''}",
                )
            )
        if Decimal(e.other_fees or 0) != 0:
            fees_rows.append(
                Fee(
                    execution_id=e.id,
                    account_id=e.account_id,
                    date_pacific=e.date_pacific,
                    kind="transaction_fee",
                    amount=e.other_fees,
                    description=f"fees {e.instrument.symbol if e.instrument else ''}",
                )
            )
    db.add_all(fees_rows)

    # ---- standard FIFO ------------------------------------------------------
    books: dict[tuple[int, int], LotBook] = defaultdict(LotBook)
    lot_db: dict[int, PositionLot] = {}

    for e in std_execs:
        book = books[(e.account_id, e.instrument_id)]
        matches, opened = book.apply(e)
        for lot in opened:
            row = PositionLot(
                account_id=e.account_id,
                instrument_id=e.instrument_id,
                open_execution_id=e.id,
                open_date_pacific=e.date_pacific,
                open_ts_utc=e.ts_utc,
                quantity=lot.quantity,
                quantity_remaining=lot.remaining,
                open_price=lot.price,
                open_cost=lot.cost_remaining,
                open_commission=lot.commission_remaining,
                status="open",
            )
            db.add(row)
            db.flush()
            lot.db_lot_id = row.id
            lot_db[row.id] = row
        for m in matches:
            matched_row = lot_db.get(m.lot.db_lot_id or -1)
            if matched_row is not None:
                matched_row.quantity_remaining = m.lot.remaining
                if m.lot.remaining == 0:
                    matched_row.status = "closed"
            db.add(
                LotMatch(
                    lot_id=m.lot.db_lot_id,
                    close_execution_id=m.close_execution.id if m.close_execution else None,
                    account_id=e.account_id,
                    instrument_id=e.instrument_id,
                    quantity=m.quantity,
                    open_cost_alloc=m.open_cost_alloc,
                    close_proceeds=m.close_proceeds,
                    open_commission_alloc=m.open_commission_alloc,
                    close_commission_alloc=m.close_commission_alloc,
                    other_fees=m.other_fees,
                    realized_pnl=m.realized_pnl,
                    close_date_pacific=e.date_pacific,
                    kind=m.kind if e.kind == "trade" else e.kind,
                    match_method="FIFO",
                    calculation=m.calculation,
                )
            )

    # ---- event contracts -----------------------------------------------------
    ev_by_group: dict[tuple[int, str], list[Execution]] = defaultdict(list)
    for e in ev_execs:
        ev_by_group[(e.account_id, market_key(e.instrument))].append(e)

    ev_settlements: dict[tuple[int, str], list[CashEvent]] = defaultdict(list)
    orphan_settlements: list[CashEvent] = []
    for ce in cash_events:
        if ce.type not in SETTLEMENT_TYPES or ce.duplicate_of_execution_id:
            continue
        mk = market_key(ce.instrument) if ce.instrument else None
        if mk and (ce.account_id, mk) in ev_by_group:
            ev_settlements[(ce.account_id, mk)].append(ce)
        elif ce.instrument and ce.instrument.is_event_contract:
            orphan_settlements.append(ce)
        else:
            # Non-event settlement cash: recorded as a Settlement row below.
            orphan_settlements.append(ce)

    for (account_id, mk), rows in ev_by_group.items():
        result = process_event_group(account_id, mk, rows, ev_settlements.get((account_id, mk), []))
        group = EventGroup(
            account_id=account_id,
            market_key=mk,
            venue=result.venue,
            status="unresolved" if result.unresolved else "resolved",
            opening_cost=result.opening_cost,
            closing_cash=result.closing_cash,
            settlement_amount=result.settlement_amount,
            fees=result.fees,
            net_pnl=result.net_pnl,
            calculation=result.calculation_lines(),
            note="; ".join(result.notes) if result.notes else None,
        )
        db.add(group)
        db.flush()
        for e in rows:
            e.event_group_id = group.id

        ev_lot_db: dict[int, PositionLot] = {}
        for ev_lot in result.lots + [em.lot for em in result.matches if em.lot is not None]:
            if id(ev_lot) in ev_lot_db:
                continue
            ev_row = PositionLot(
                account_id=account_id,
                instrument_id=ev_lot.open_execution.instrument_id,
                open_execution_id=ev_lot.open_execution.id,
                open_date_pacific=ev_lot.open_execution.date_pacific,
                open_ts_utc=ev_lot.open_execution.ts_utc,
                quantity=ev_lot.quantity,
                quantity_remaining=ev_lot.remaining,
                open_price=ev_lot.open_execution.price,
                open_cost=ev_lot.cost_remaining,
                open_commission=ZERO,
                status="open" if ev_lot.remaining != 0 else "closed",
            )
            db.add(ev_row)
            db.flush()
            ev_lot_db[id(ev_lot)] = ev_row
        for em in result.matches:
            lot_row = ev_lot_db.get(id(em.lot)) if em.lot is not None else None
            inst_id = (
                em.lot.open_execution.instrument_id
                if em.lot is not None
                else (
                    em.close_cash_event.instrument_id
                    if em.close_cash_event
                    else rows[0].instrument_id
                )
            )
            db.add(
                LotMatch(
                    lot_id=lot_row.id if lot_row else None,
                    close_execution_id=em.close_execution.id if em.close_execution else None,
                    close_cash_event_id=em.close_cash_event.id if em.close_cash_event else None,
                    account_id=account_id,
                    instrument_id=inst_id or rows[0].instrument_id,
                    quantity=em.quantity,
                    open_cost_alloc=em.open_cost_alloc,
                    close_proceeds=em.close_cash,
                    open_commission_alloc=ZERO,
                    close_commission_alloc=ZERO,
                    other_fees=ZERO,
                    realized_pnl=em.realized_pnl,
                    close_date_pacific=em.close_date_pacific,
                    kind=em.kind,
                    match_method="FIFO",
                    calculation=em.calculation,
                )
            )
        for ce in result.settlement_cash_events:
            db.add(
                Settlement(
                    account_id=account_id,
                    instrument_id=ce.instrument_id,
                    cash_event_id=ce.id,
                    event_group_id=group.id,
                    amount=ce.amount,
                    date_pacific=ce.date_pacific,
                    kind=ce.type,
                    description=ce.description,
                )
            )

    for ce in orphan_settlements:
        unresolved_orphan = bool(ce.instrument and ce.instrument.is_event_contract)
        db.add(
            Settlement(
                account_id=ce.account_id,
                instrument_id=ce.instrument_id,
                cash_event_id=ce.id,
                amount=ce.amount,
                date_pacific=ce.date_pacific,
                kind=ce.type + ("_unmatched" if unresolved_orphan else ""),
                description=ce.description,
            )
        )
        if unresolved_orphan:
            db.add(
                ReconciliationResult(
                    scope="day",
                    key=ce.date_pacific.isoformat(),
                    account_id=ce.account_id,
                    field="event_settlement",
                    ours=None,
                    reported=ce.amount,
                    difference=None,
                    status="unresolved",
                    note=f"Event settlement {ce.amount} has no matching executions",
                )
            )

    db.flush()
    _compute_daily(db)
    reconcile_days(db)
    db.flush()


def _compute_daily(db: Session) -> None:
    matches = list(db.scalars(select(LotMatch)))
    executions = list(db.scalars(select(Execution).options(selectinload(Execution.instrument))))
    cash_events = list(db.scalars(select(CashEvent)))

    days: dict[tuple[int, dt.date], dict] = defaultdict(
        lambda: {
            "realized": ZERO,
            "gross": ZERO,
            "commissions": ZERO,
            "other_fees": ZERO,
            "settlement_cash": ZERO,
            "executions": 0,
            "instruments": set(),
            "unresolved": False,
        }
    )

    for m in matches:
        d = days[(m.account_id, m.close_date_pacific)]
        d["realized"] += Decimal(m.realized_pnl)
        d["gross"] += Decimal(m.close_proceeds) + Decimal(m.open_cost_alloc)

    for e in executions:
        d = days[(e.account_id, e.date_pacific)]
        d["executions"] += 1
        d["instruments"].add(e.instrument_id)
        d["commissions"] += Decimal(e.commission or 0)
        d["other_fees"] += Decimal(e.other_fees or 0)
        if e.unresolved:
            d["unresolved"] = True

    for ce in cash_events:
        if ce.duplicate_of_execution_id:
            continue
        d = days[(ce.account_id, ce.date_pacific)]
        d["settlement_cash"] += Decimal(ce.amount)

    # Days touched by an unresolved event group are flagged.
    unresolved_group_ids = set(
        db.scalars(select(EventGroup.id).where(EventGroup.status == "unresolved"))
    )
    for e in executions:
        if e.event_group_id in unresolved_group_ids:
            days[(e.account_id, e.date_pacific)]["unresolved"] = True

    for (account_id, day), d in days.items():
        db.add(
            DailyPnl(
                account_id=account_id,
                date_pacific=day,
                realized_pnl=d["realized"],
                settlement_cash=d["settlement_cash"],
                mtm_pnl=None,
                gross_pnl=d["gross"],
                commissions=d["commissions"],
                other_fees=d["other_fees"],
                executions_count=d["executions"],
                positions_count=len(d["instruments"]),
                unresolved=d["unresolved"],
            )
        )
    db.flush()
