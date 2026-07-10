"""Canonical internal row models produced by schema adapters.

IBKR Flex output varies by query configuration; adapters translate whatever
field names arrive into these canonical shapes. Money is Decimal everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

ZERO = Decimal("0")


def dec(value, default: Decimal | None = None) -> Decimal | None:
    """Parse an IBKR numeric string exactly. Empty/missing -> default."""
    if value is None:
        return default
    s = str(value).strip().replace(",", "")
    if s in ("", "--", "N/A"):
        return default
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


@dataclass
class CanonicalExecution:
    account: str
    symbol: str
    asset_category: str
    side: str  # BUY | SELL
    quantity: Decimal  # signed: + buy, - sell
    price: Decimal
    proceeds: Decimal  # signed trade cash excl. fees (sell +, buy -)
    commission: Decimal = ZERO  # signed (cost is negative)
    other_fees: Decimal = ZERO  # signed
    net_cash: Decimal | None = None  # reported netCash when available
    multiplier: Decimal = Decimal("1")
    currency: str = "USD"

    conid: str | None = None
    description: str | None = None
    exchange: str | None = None
    expiry_raw: str | None = None
    strike: Decimal | None = None
    put_call: str | None = None
    underlying: str | None = None

    open_close: str | None = None
    notes: str | None = None
    kind: str = "trade"  # trade | expiration | assignment | exercise
    ibkr_realized_pnl: Decimal | None = None

    trade_id: str | None = None
    transaction_id: str | None = None
    exec_id: str | None = None
    order_id: str | None = None
    order_reference: str | None = None

    ts_raw: str | None = None
    report_date_raw: str | None = None
    settle_date_raw: str | None = None

    is_event: bool = False
    event_venue: str | None = None

    def effective_net_cash(self) -> Decimal:
        if self.net_cash is not None:
            return self.net_cash
        return self.proceeds + self.commission + self.other_fees


@dataclass
class CanonicalCash:
    account: str
    amount: Decimal  # signed cash posted
    type: str  # event_settlement | fee | dividend | deposit_withdrawal | interest | other
    currency: str = "USD"
    symbol: str | None = None
    conid: str | None = None
    description: str | None = None
    asset_category: str | None = None
    exchange: str | None = None
    transaction_id: str | None = None
    ts_raw: str | None = None
    report_date_raw: str | None = None
    settle_date_raw: str | None = None
    is_event: bool = False
    event_venue: str | None = None


@dataclass
class CanonicalReportedDaily:
    account: str
    report_date_raw: str
    source: str
    realized: Decimal | None = None
    unrealized: Decimal | None = None
    mtm_total: Decimal | None = None
    nav_start: Decimal | None = None
    nav_end: Decimal | None = None


@dataclass
class AdaptResult:
    """What an adapter produced for one raw row."""

    executions: list[CanonicalExecution] = field(default_factory=list)
    cash: list[CanonicalCash] = field(default_factory=list)
    reported: list[CanonicalReportedDaily] = field(default_factory=list)
    skip_reason: str | None = None
    warnings: list[str] = field(default_factory=list)
