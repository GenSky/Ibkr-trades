"""Adapters for trade-like sections: standard securities, equity/index options,
and forecast/event contracts (Trades, TradeConfirms, Orders)."""

from __future__ import annotations

from decimal import Decimal

from ..canonical import ZERO, AdaptResult, CanonicalExecution, dec
from ..fields import map_row
from .base import AdapterContext

_COMMISSION_PARTS = (
    "broker_execution_commission",
    "broker_clearing_commission",
    "third_party_execution_commission",
    "third_party_clearing_commission",
    "third_party_regulatory_commission",
    "other_commission",
)


def _kind_from_notes(notes: str | None, transaction_type: str | None) -> str:
    n = {c.strip().upper() for c in (notes or "").replace(",", ";").split(";") if c.strip()}
    tt = (transaction_type or "").upper()
    if "EP" in n or tt in ("BOOKEXPIRE",):
        return "expiration"
    if "A" in n:
        return "assignment"
    if "EX" in n:
        return "exercise"
    return "trade"


def adapt_trade_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _unknown = map_row(raw)
    res = AdaptResult()

    account = row.get("account") or ctx.default_account()
    symbol = (row.get("symbol") or "").strip()
    if not account or not symbol:
        res.skip_reason = "missing account or symbol"
        return res

    level = (row.get("level_of_detail") or "").upper()
    if level and level not in ("EXECUTION", "TRADE"):
        # ORDER/SYMBOL_SUMMARY rows duplicate the executions they aggregate.
        res.skip_reason = f"summary row (levelOfDetail={row.get('level_of_detail')})"
        return res

    qty = dec(row.get("quantity"))
    price = dec(row.get("price"), ZERO) or ZERO
    if qty is None or qty == 0:
        res.skip_reason = "zero/missing quantity"
        return res

    side = (row.get("side") or "").upper()
    if side not in ("BUY", "SELL"):
        side = "BUY" if qty > 0 else "SELL"
    # Signed quantity: + buy, - sell (IBKR usually already signs it; trust the side)
    qty = abs(qty) if side == "BUY" else -abs(qty)

    multiplier = dec(row.get("multiplier"))
    asset_category = (row.get("asset_category") or "STK").upper()
    if multiplier is None or multiplier == 0:
        if asset_category in ("OPT", "FOP"):
            res.warnings.append(
                f"{symbol}: option row missing multiplier; defaulting to 100 — verify against report"
            )
            multiplier = Decimal("100")
        else:
            multiplier = Decimal("1")

    proceeds = dec(row.get("proceeds"))
    if proceeds is None:
        trade_money = dec(row.get("trade_money"))
        if trade_money is not None:
            proceeds = -trade_money  # tradeMoney is signed like quantity*price*mult
        else:
            proceeds = -(qty * price * multiplier)

    commission = dec(row.get("commission"))
    if commission is None:
        parts = [dec(row.get(p)) for p in _COMMISSION_PARTS]
        present = [p for p in parts if p is not None]
        commission = sum(present, ZERO) if present else ZERO
    if commission > 0:
        commission = -commission  # normalize: costs are negative

    other_fees = dec(row.get("other_fees"), ZERO) or ZERO
    taxes = dec(row.get("taxes"), ZERO) or ZERO
    other_fees = other_fees + taxes
    if other_fees > 0:
        other_fees = -other_fees

    exchange = row.get("exchange") or row.get("listing_exchange")
    description = row.get("description")
    is_event = ctx.event_rules.matches(exchange, asset_category, symbol, description) or (
        ctx.event_rules.matches(row.get("listing_exchange"), None, None, None)
    )
    venue = ctx.event_rules.venue_for(exchange, symbol, description) if is_event else None

    exe = CanonicalExecution(
        account=str(account),
        symbol=symbol,
        asset_category=asset_category,
        side=side,
        quantity=qty,
        price=price,
        proceeds=proceeds,
        commission=commission,
        other_fees=other_fees,
        net_cash=dec(row.get("net_cash")),
        multiplier=multiplier,
        currency=row.get("currency") or "USD",
        conid=str(row["conid"]) if row.get("conid") else None,
        description=description,
        exchange=exchange,
        expiry_raw=row.get("expiry"),
        strike=dec(row.get("strike")),
        put_call=(row.get("put_call") or None),
        underlying=row.get("underlying"),
        open_close=row.get("open_close"),
        notes=row.get("notes"),
        kind=_kind_from_notes(row.get("notes"), row.get("transaction_type")),
        ibkr_realized_pnl=dec(row.get("ibkr_realized_pnl")),
        trade_id=row.get("trade_id"),
        transaction_id=row.get("transaction_id"),
        exec_id=row.get("exec_id"),
        order_id=row.get("order_id"),
        order_reference=row.get("order_reference") or None,
        ts_raw=row.get("ts") or row.get("order_time") or row.get("trade_date"),
        report_date_raw=row.get("report_date") or row.get("trade_date"),
        settle_date_raw=row.get("settle_date"),
        is_event=is_event,
        event_venue=venue,
    )
    res.executions.append(exe)
    return res
