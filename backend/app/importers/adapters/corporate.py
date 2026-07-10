"""Adapters for corporate actions and the OptionEAE (exercise/assign/expire)
informational section."""

from __future__ import annotations

from ..canonical import AdaptResult, CanonicalCash, dec
from ..fields import map_row
from .base import AdapterContext


def adapt_corporate_action_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    row, _ = map_row(raw)
    res = AdaptResult()
    account = row.get("account") or ctx.default_account()
    if not account:
        res.skip_reason = "missing account"
        return res
    amount = dec(row.get("proceeds")) or dec(row.get("amount"))
    if amount is None or amount == 0:
        res.skip_reason = (
            "corporate action without cash impact (position-only); recorded in raw rows"
        )
        res.warnings.append(
            f"Corporate action without cash amount for {row.get('symbol') or '?'} — review manually"
        )
        return res
    res.cash.append(
        CanonicalCash(
            account=str(account),
            amount=amount,
            type="corporate_action",
            currency=row.get("currency") or "USD",
            symbol=(row.get("symbol") or None),
            conid=str(row["conid"]) if row.get("conid") else None,
            description=row.get("description"),
            asset_category=(row.get("asset_category") or None),
            transaction_id=row.get("transaction_id") or row.get("action_id"),
            ts_raw=row.get("ts") or row.get("report_date"),
            report_date_raw=row.get("report_date"),
        )
    )
    return res


def adapt_option_eae_row(raw: dict, ctx: AdapterContext) -> AdaptResult:
    """OptionEAE rows describe exercises/assignments/expirations that are also
    booked as trades (transactionType BookTrade / notes A|Ex|Ep). They are kept
    as raw rows for audit but skipped from normalization to avoid double
    counting the linked trade rows."""
    row, _ = map_row(raw)
    res = AdaptResult()
    res.skip_reason = (
        f"informational OptionEAE row ({row.get('trade_type') or row.get('type') or 'E/A/E'}); "
        "economic effect captured via Trades"
    )
    return res


def adapt_informational_row(section: str):
    def _adapt(raw: dict, ctx: AdapterContext) -> AdaptResult:
        res = AdaptResult()
        res.skip_reason = f"informational section {section}; stored as raw row only"
        return res

    return _adapt
