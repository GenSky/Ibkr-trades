"""Adapter for cash activity (CashTransactions / StatementOfFunds) including
event-contract settlements posted as cash."""

from __future__ import annotations

from ..canonical import AdaptResult, CanonicalCash, dec
from ..fields import map_row
from .base import AdapterContext

_TYPE_MAP = {
    "deposits/withdrawals": "deposit_withdrawal",
    "deposits & withdrawals": "deposit_withdrawal",
    "dividends": "dividend",
    "payment in lieu of dividends": "dividend",
    "withholding tax": "tax",
    "broker fees": "fee",
    "other fees": "fee",
    "commission adjustments": "fee",
    "broker interest paid": "interest",
    "broker interest received": "interest",
}


def _classify(type_raw: str, description: str | None, is_event: bool) -> str:
    t = (type_raw or "").strip().lower()
    d = (description or "").lower()
    if "settle" in t or "settle" in d:
        return "event_settlement" if is_event else "settlement"
    if is_event and ("payout" in d or "resolution" in d or t in ("other fees", "")):
        # Event-market cash with settlement-like wording
        if "payout" in d or "resolution" in d:
            return "event_settlement"
    return _TYPE_MAP.get(t, "other")


def adapt_cash_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _unknown = map_row(raw)
    res = AdaptResult()

    account = row.get("account") or ctx.default_account()
    amount = dec(row.get("amount"))
    if not account:
        res.skip_reason = "missing account"
        return res
    if amount is None:
        res.skip_reason = "missing amount"
        return res

    symbol = (row.get("symbol") or "").strip() or None
    description = row.get("description")
    asset_category = (row.get("asset_category") or "").upper() or None
    exchange = row.get("exchange") or row.get("listing_exchange")
    is_event = ctx.event_rules.matches(exchange, asset_category, symbol, description)
    kind = _classify(row.get("type") or "", description, is_event)

    res.cash.append(
        CanonicalCash(
            account=str(account),
            amount=amount,
            type=kind,
            currency=row.get("currency") or "USD",
            symbol=symbol,
            conid=str(row["conid"]) if row.get("conid") else None,
            description=description,
            asset_category=asset_category,
            exchange=exchange,
            transaction_id=row.get("transaction_id"),
            ts_raw=row.get("ts") or row.get("report_date"),
            report_date_raw=row.get("report_date"),
            settle_date_raw=row.get("settle_date"),
            is_event=is_event,
            event_venue=ctx.event_rules.venue_for(exchange, symbol, description)
            if is_event
            else None,
        )
    )
    return res
