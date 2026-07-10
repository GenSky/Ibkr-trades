"""Adapters for IBKR-reported summary sections (EquitySummary, ChangeInNAV,
MTM performance) used for the MTM view and reconciliation."""

from __future__ import annotations

from ..canonical import AdaptResult, CanonicalReportedDaily, dec
from ..fields import map_row
from .base import AdapterContext


def adapt_equity_summary_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _ = map_row(raw)
    res = AdaptResult()
    account = row.get("account") or ctx.default_account()
    report_date = row.get("report_date")
    if not account or not report_date:
        res.skip_reason = "missing account or reportDate"
        return res
    res.reported.append(
        CanonicalReportedDaily(
            account=str(account),
            report_date_raw=str(report_date),
            source="EquitySummary",
            nav_end=dec(row.get("mtm_total")) or dec(row.get("nav_end")),
        )
    )
    return res


def adapt_mtm_performance_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _ = map_row(raw)
    res = AdaptResult()
    account = row.get("account") or ctx.default_account()
    report_date = row.get("report_date")
    if not account or not report_date:
        res.skip_reason = "missing account or reportDate"
        return res
    level = (row.get("level_of_detail") or "").upper()
    if level and level not in ("TOTAL", "BASE_SUMMARY", "ACCOUNT"):
        res.skip_reason = f"non-total MTM row (levelOfDetail={row.get('level_of_detail')})"
        return res
    res.reported.append(
        CanonicalReportedDaily(
            account=str(account),
            report_date_raw=str(report_date),
            source="MTMPerformance",
            realized=dec(row.get("realized")),
            unrealized=dec(row.get("unrealized")),
            mtm_total=dec(row.get("mtm_total")),
        )
    )
    return res


def adapt_change_in_nav_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _ = map_row(raw)
    res = AdaptResult()
    account = row.get("account") or ctx.default_account()
    report_date = row.get("report_date") or row.get("to_date")
    if not account or not report_date:
        res.skip_reason = "missing account or date"
        return res
    nav_start = dec(row.get("nav_start"))
    nav_end = dec(row.get("nav_end"))
    mtm = dec(row.get("mtm_total"))
    if mtm is None and nav_start is not None and nav_end is not None:
        mtm = nav_end - nav_start
    res.reported.append(
        CanonicalReportedDaily(
            account=str(account),
            report_date_raw=str(report_date),
            source="ChangeInNAV",
            mtm_total=mtm,
            nav_start=nav_start,
            nav_end=nav_end,
        )
    )
    return res
