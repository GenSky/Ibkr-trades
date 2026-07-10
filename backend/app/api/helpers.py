"""Serialization helpers: exact-decimal strings, account masking, filters."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from fastapi import Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Account, Execution, Instrument

ZERO = Decimal("0")


def s(x: Decimal | None) -> str | None:
    """Money to exact string (2+ dp trimmed to at most 8)."""
    if x is None:
        return None
    d = Decimal(x)
    q = d.quantize(Decimal("0.01")) if d == d.quantize(Decimal("0.01")) else d.normalize()
    return str(q)


def mask_account(account_id: str) -> str:
    if len(account_id) <= 4:
        return "*" * len(account_id)
    return f"{account_id[0]}***{account_id[-4:]}"


@dataclass
class Filters:
    account_id: int | None = None
    asset_category: str | None = None
    venue: str | None = None
    symbol: str | None = None

    @property
    def has_instrument_filter(self) -> bool:
        return bool(self.asset_category or self.venue or self.symbol)

    @property
    def is_empty(self) -> bool:
        return not (self.account_id or self.has_instrument_filter)

    def match_instrument(self, inst: Instrument | None) -> bool:
        if not self.has_instrument_filter:
            return True
        if inst is None:
            return False
        if self.asset_category:
            cat = "EVENT" if inst.is_event_contract else inst.asset_category
            if (
                cat.upper() != self.asset_category.upper()
                and inst.asset_category.upper() != self.asset_category.upper()
            ):
                return False
        if self.venue:
            v = inst.event_venue or inst.exchange or ""
            if v.upper() != self.venue.upper():
                return False
        if self.symbol:
            hay = f"{inst.symbol} {inst.description or ''} {inst.underlying_symbol or ''}".upper()
            if self.symbol.upper() not in hay:
                return False
        return True

    def match_execution(self, e: Execution) -> bool:
        if self.account_id and e.account_id != self.account_id:
            return False
        return self.match_instrument(e.instrument)


def filters_dep(
    account_id: int | None = Query(default=None),
    asset_category: str | None = Query(default=None),
    venue: str | None = Query(default=None),
    symbol: str | None = Query(default=None),
) -> Filters:
    return Filters(account_id=account_id, asset_category=asset_category, venue=venue, symbol=symbol)


def account_map(db: Session) -> dict[int, Account]:
    return {a.id: a for a in db.scalars(select(Account))}


def month_range(year: int, month: int) -> tuple[dt.date, dt.date]:
    start = dt.date(year, month, 1)
    end = dt.date(year + (month == 12), (month % 12) + 1, 1) - dt.timedelta(days=1)
    return start, end
