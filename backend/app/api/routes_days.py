"""Day detail endpoint: everything contributing to one Pacific calendar date."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..engine.reconcile import day_status
from ..models import (
    DailyPnl,
    EventGroup,
    Execution,
    LotMatch,
    ManualAdjustment,
    PositionLot,
    ReconciliationResult,
    Settlement,
)
from .aggregate import compute_days
from .helpers import ZERO, Filters, account_map, filters_dep, mask_account, s

router = APIRouter()


def _exec_json(e: Execution, accounts) -> dict:
    inst = e.instrument
    return {
        "id": e.id,
        "time_pacific": e.ts_pacific,
        "account": mask_account(accounts[e.account_id].account_id),
        "symbol": inst.symbol if inst else "?",
        "description": inst.description if inst else None,
        "asset_category": (
            "EVENT" if inst and inst.is_event_contract else (inst.asset_category if inst else "?")
        ),
        "venue": (inst.event_venue or inst.exchange) if inst else None,
        "side": e.side,
        "open_close": e.open_close,
        "kind": e.kind,
        "quantity": s(Decimal(e.quantity)),
        "price": s(Decimal(e.price)),
        "proceeds": s(Decimal(e.proceeds)),
        "commission": s(Decimal(e.commission or 0)),
        "fees": s(Decimal(e.other_fees or 0)),
        "net_cash": s(Decimal(e.net_cash)) if e.net_cash is not None else None,
        "multiplier": s(Decimal(e.multiplier or 1)),
        "order_id": e.order_id,
        "exec_id": e.exec_id,
        "ibkr_realized_pnl": s(Decimal(e.ibkr_realized_pnl))
        if e.ibkr_realized_pnl is not None
        else None,
        "event_group_id": e.event_group_id,
        "unresolved": e.unresolved,
    }


@router.get("/days/{date}")
def day_detail(date: str, f: Filters = Depends(filters_dep), db: Session = Depends(get_db)):
    try:
        day = dt.date.fromisoformat(date)
    except ValueError as exc:
        raise HTTPException(400, "invalid date") from exc

    accounts = account_map(db)
    agg = compute_days(db, day, day, f).get(day)

    execs = [
        e
        for e in db.scalars(
            select(Execution)
            .options(selectinload(Execution.instrument))
            .where(Execution.date_pacific == day)
            .order_by(Execution.ts_utc, Execution.id)
        )
        if f.match_execution(e)
    ]

    matches = [
        m
        for m in db.scalars(
            select(LotMatch)
            .options(
                selectinload(LotMatch.instrument),
                selectinload(LotMatch.lot).selectinload(PositionLot.open_execution),
            )
            .where(LotMatch.close_date_pacific == day)
        )
        if (not f.account_id or m.account_id == f.account_id) and f.match_instrument(m.instrument)
    ]

    lots_opened = [
        lot
        for lot in db.scalars(
            select(PositionLot)
            .options(selectinload(PositionLot.instrument))
            .where(PositionLot.open_date_pacific == day)
        )
        if (not f.account_id or lot.account_id == f.account_id)
        and f.match_instrument(lot.instrument)
    ]

    settlements = [
        st
        for st in db.scalars(
            select(Settlement)
            .options(selectinload(Settlement.instrument))
            .where(Settlement.date_pacific == day)
        )
        if (not f.account_id or st.account_id == f.account_id)
        and (not f.has_instrument_filter or f.match_instrument(st.instrument))
    ]

    # Event groups with any activity today (legs, matches or settlements).
    group_ids = {e.event_group_id for e in execs if e.event_group_id}
    group_ids |= {st.event_group_id for st in settlements if st.event_group_id}
    groups = (
        list(db.scalars(select(EventGroup).where(EventGroup.id.in_(group_ids))))
        if group_ids
        else []
    )
    group_legs: dict[int, list[Execution]] = defaultdict(list)
    if group_ids:
        for e in db.scalars(
            select(Execution)
            .options(selectinload(Execution.instrument))
            .where(Execution.event_group_id.in_(group_ids))
            .order_by(Execution.ts_utc, Execution.id)
        ):
            if e.event_group_id is not None:
                group_legs[e.event_group_id].append(e)

    # Breakdowns
    def breakdown(keyfn, describe=None):
        buckets: dict[str, dict] = defaultdict(
            lambda: {"realized": ZERO, "fees": ZERO, "executions": 0, "description": None}
        )
        for m in matches:
            k = keyfn(m.instrument)
            buckets[k]["realized"] += Decimal(m.realized_pnl)
        for e in execs:
            k = keyfn(e.instrument)
            buckets[k]["executions"] += 1
            buckets[k]["fees"] += Decimal(e.commission or 0) + Decimal(e.other_fees or 0)
            if describe and e.instrument:
                buckets[k]["description"] = describe(e.instrument)
        out = []
        for k, v in sorted(buckets.items()):
            row = {
                "key": k,
                "realized_pnl": s(v["realized"]),
                "fees": s(v["fees"]),
                "executions": v["executions"],
            }
            if describe:
                row["description"] = v["description"]
            out.append(row)
        return out

    recon_rows = [
        r
        for r in db.scalars(
            select(ReconciliationResult).where(
                ReconciliationResult.scope == "day", ReconciliationResult.key == date
            )
        )
        if not f.account_id or r.account_id == f.account_id
    ]
    daily_rows = [
        d
        for d in db.scalars(select(DailyPnl).where(DailyPnl.date_pacific == day))
        if not f.account_id or d.account_id == f.account_id
    ]
    unresolved_flag = any(d.unresolved for d in daily_rows) or (agg.unresolved if agg else False)

    adjustments = list(db.scalars(select(ManualAdjustment).where(ManualAdjustment.date == day)))
    adj_total = sum((Decimal(a.amount) for a in adjustments), ZERO)

    realized = agg.realized if agg else ZERO
    commissions = agg.commissions if agg else ZERO
    other_fees = agg.other_fees if agg else ZERO

    return {
        "date": date,
        "summary": {
            "realized_pnl": s(realized),
            "settlement_cash": s(agg.settlement if agg else ZERO),
            "mtm_pnl": s(agg.mtm) if agg and agg.mtm is not None else None,
            "gross_pnl": s(agg.gross if agg else ZERO),
            "commissions": s(commissions),
            "other_fees": s(other_fees),
            "net_pnl": s(realized),
            "adjustments": s(adj_total),
            "adjusted_net": s(realized + adj_total),
            "executions": agg.executions if agg else 0,
            "positions": len(agg.instruments) if agg else 0,
        },
        "by_asset_category": breakdown(
            lambda i: "EVENT" if i and i.is_event_contract else (i.asset_category if i else "?")
        ),
        "by_venue": breakdown(lambda i: (i.event_venue or i.exchange or "?") if i else "?"),
        "by_symbol": breakdown(lambda i: i.symbol if i else "?", describe=lambda i: i.description),
        "executions": [_exec_json(e, accounts) for e in execs],
        "lot_matches": [
            {
                "id": m.id,
                "symbol": m.instrument.symbol if m.instrument else "?",
                "quantity": s(Decimal(m.quantity)),
                "open_date": m.lot.open_date_pacific.isoformat() if m.lot else None,
                "open_price": s(Decimal(m.lot.open_price)) if m.lot else None,
                "close_date": m.close_date_pacific.isoformat(),
                "close_price": s(Decimal(m.close_execution.price)) if m.close_execution else None,
                "open_cost": s(Decimal(m.open_cost_alloc)),
                "close_proceeds": s(Decimal(m.close_proceeds)),
                "open_commission_alloc": s(Decimal(m.open_commission_alloc)),
                "close_commission": s(Decimal(m.close_commission_alloc)),
                "other_fees": s(Decimal(m.other_fees)),
                "realized_pnl": s(Decimal(m.realized_pnl)),
                "match_method": m.match_method,
                "kind": m.kind,
                "calculation": m.calculation or [],
            }
            for m in matches
        ],
        "open_lots": [
            {
                "symbol": lot.instrument.symbol if lot.instrument else "?",
                "opened": lot.open_date_pacific.isoformat(),
                "quantity": s(Decimal(lot.quantity)),
                "quantity_open": s(Decimal(lot.quantity_remaining)),
                "price": s(Decimal(lot.open_price)),
                "cost_open": s(Decimal(lot.open_cost)),
                "status": lot.status,
            }
            for lot in lots_opened
        ],
        "settlements": [
            {
                "id": st.id,
                "symbol": st.instrument.symbol if st.instrument else None,
                "description": st.description,
                "amount": s(Decimal(st.amount)),
                "kind": st.kind,
                "source_section": "CashTransactions" if st.cash_event_id else "Trades",
            }
            for st in settlements
        ],
        "event_groups": [
            {
                "id": g.id,
                "market": g.market_key,
                "venue": g.venue,
                "status": g.status,
                "legs": [_exec_json(e, accounts) for e in group_legs.get(g.id, [])],
                "opening_cost": s(Decimal(g.opening_cost)) if g.opening_cost is not None else None,
                "closing_cash": s(Decimal(g.closing_cash)) if g.closing_cash is not None else None,
                "settlement_amount": s(Decimal(g.settlement_amount))
                if g.settlement_amount is not None
                else None,
                "fees": s(Decimal(g.fees)) if g.fees is not None else None,
                "net_pnl": s(Decimal(g.net_pnl)) if g.net_pnl is not None else None,
                "calculation": g.calculation or [],
                "note": g.note,
            }
            for g in groups
        ],
        "adjustments": [
            {
                "id": a.id,
                "date": a.date.isoformat(),
                "amount": s(Decimal(a.amount)),
                "category": a.category,
                "explanation": a.explanation,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in adjustments
        ],
        "reconciliation": {
            "status": day_status(recon_rows, unresolved_flag),
            "checks": [
                {
                    "field": r.field,
                    "ours": s(Decimal(r.ours)) if r.ours is not None else None,
                    "reported": s(Decimal(r.reported)) if r.reported is not None else None,
                    "difference": s(Decimal(r.difference)) if r.difference is not None else None,
                    "status": r.status,
                    "note": r.note,
                }
                for r in recon_rows
            ],
        },
    }
