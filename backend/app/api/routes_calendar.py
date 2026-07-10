"""Calendar and metadata endpoints."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Account, DailyPnl, ImportFile, Instrument
from .aggregate import compute_days, metric_value, summarize
from .helpers import ZERO, Filters, filters_dep, mask_account, month_range, s

router = APIRouter()


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    accounts = [
        {"id": a.id, "masked": mask_account(a.account_id)} for a in db.scalars(select(Account))
    ]
    cats = set()
    venues = set()
    for inst in db.scalars(select(Instrument)):
        cats.add("EVENT" if inst.is_event_contract else inst.asset_category)
        v = inst.event_venue or inst.exchange
        if v and v not in ("--", "-"):
            venues.add(v)
    years = sorted({d.year for (d,) in db.execute(select(DailyPnl.date_pacific).distinct())}) or [
        dt.date.today().year
    ]
    demo = bool(db.scalar(select(func.count()).select_from(ImportFile).where(ImportFile.is_demo)))
    return {
        "accounts": accounts,
        "asset_categories": sorted(cats),
        "venues": sorted(venues),
        "years": years,
        "demo_mode": demo,
    }


@router.get("/calendar")
def calendar(
    year: int,
    month: int,
    f: Filters = Depends(filters_dep),
    db: Session = Depends(get_db),
):
    if not (1 <= month <= 12) or not (1970 <= year <= 2100):
        raise HTTPException(400, "invalid year/month")
    start, end = month_range(year, month)
    days = compute_days(db, start, end, f)

    # YTD per metric: Jan 1 through the end of the selected month.
    ytd_days = compute_days(db, dt.date(year, 1, 1), end, f)

    out_days = []
    for day in sorted(days):
        a = days[day]
        out_days.append(
            {
                "date": day.isoformat(),
                "realized_pnl": s(a.realized),
                "settlement_cash": s(a.settlement),
                "mtm_pnl": s(a.mtm) if a.mtm is not None else None,
                "executions": a.executions,
                "positions": len(a.instruments),
                "fees": s(a.commissions + a.other_fees),
                "adjustments": s(a.adjustments),
                "unresolved": a.unresolved,
                "has_activity": a.has_activity,
            }
        )

    summaries = {}
    for metric in ("realized", "settlement", "mtm"):
        ytd_total = sum(
            (v for v in (metric_value(a, metric) for a in ytd_days.values()) if v is not None),
            ZERO,
        )
        summaries[f"summary_{metric}"] = summarize(days, metric, ytd_total)

    return {"year": year, "month": month, "days": out_days, **summaries}
