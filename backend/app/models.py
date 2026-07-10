"""Normalized ledger schema.

Every imported row is preserved verbatim in raw_rows for auditing; the
normalized tables reference back to their raw source. All money columns use
the Money (exact decimal-as-text) type — never float.

Timestamps are preserved in several forms, per requirements:
  ts_raw          — the literal string IBKR provided
  ts_utc          — parsed and converted to UTC
  ts_pacific      — ISO-8601 string in America/Los_Angeles (with offset)
  date_pacific    — the Pacific-local calendar date (the journal's bucketing date)
  report_date     — IBKR's reportDate for the row
  settle_date     — settlement date when provided
A Pacific date is always derived by converting the aware timestamp to
America/Los_Angeles first — never by truncating UTC.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, Money


class ImportFile(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    file_type: Mapped[str] = mapped_column(
        String(64)
    )  # activity_flex_xml, trade_confirmation_csv, ...
    source: Mapped[str] = mapped_column(
        String(32), default="upload"
    )  # upload | flex_sync | demo_seed
    status: Mapped[str] = mapped_column(
        String(32), default="imported"
    )  # imported | duplicate | failed
    imported_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.UTC)
    )
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    rows_duplicate: Mapped[int] = mapped_column(Integer, default=0)
    sections: Mapped[list] = mapped_column(JSON, default=list)  # diagnostics per Flex section
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    raw_rows: Mapped[list[RawRow]] = relationship(back_populates="import_file")


class RawRow(Base):
    __tablename__ = "raw_rows"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"), index=True)
    section: Mapped[str] = mapped_column(String(64))
    row_index: Mapped[int] = mapped_column(Integer)
    raw: Mapped[dict] = mapped_column(JSON)  # original field names/values, untouched
    dedupe_key: Mapped[str] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(
        String(32), default="imported"
    )  # imported | skipped | duplicate
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    import_file: Mapped[ImportFile] = relationship(back_populates="raw_rows")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)

    @property
    def masked(self) -> str:
        a = self.account_id
        if len(a) <= 4:
            return "*" * len(a)
        return f"{a[0]}***{a[-4:]}"


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("instrument_key", name="uq_instrument_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conid: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    instrument_key: Mapped[str] = mapped_column(String(255), index=True)
    asset_category: Mapped[str] = mapped_column(String(16))  # STK, OPT, FOP, EVENT, CASH, ...
    symbol: Mapped[str] = mapped_column(String(128), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    exchange: Mapped[str | None] = mapped_column(String(32), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    multiplier = mapped_column(Money, default=None, nullable=True)
    expiry: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    strike = mapped_column(Money, nullable=True)
    put_call: Mapped[str | None] = mapped_column(String(4), nullable=True)
    underlying_symbol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_event_contract: Mapped[bool] = mapped_column(Boolean, default=False)
    event_venue: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )  # FORECASTX, KALSHI, EVENT


class Execution(Base):
    __tablename__ = "executions"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_execution_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"))
    raw_row_id: Mapped[int | None] = mapped_column(ForeignKey("raw_rows.id"), nullable=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)

    # IBKR identifiers (kept as strings; any may be missing)
    trade_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exec_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    order_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)

    side: Mapped[str] = mapped_column(String(8))  # BUY | SELL
    open_close: Mapped[str | None] = mapped_column(String(8), nullable=True)  # O, C, O;C ...
    notes: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )  # IBKR codes: A, Ep, Ex, ...
    kind: Mapped[str] = mapped_column(
        String(16), default="trade"
    )  # trade|expiration|assignment|exercise

    quantity = mapped_column(Money)  # signed: + buy, - sell
    price = mapped_column(Money)
    proceeds = mapped_column(Money)  # signed cash from trade excl. fees (sell +, buy -)
    commission = mapped_column(Money)  # signed (negative = cost)
    other_fees = mapped_column(Money)  # signed
    net_cash = mapped_column(Money)  # proceeds + commission + other_fees (or reported netCash)
    multiplier = mapped_column(Money)
    ibkr_realized_pnl = mapped_column(Money, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")

    ts_raw: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ts_utc: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    ts_pacific: Mapped[str | None] = mapped_column(String(40), nullable=True)
    date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)
    report_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    settle_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    dedupe_key: Mapped[str] = mapped_column(String(160))
    event_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("event_groups.id"), nullable=True, index=True
    )
    unresolved: Mapped[bool] = mapped_column(Boolean, default=False)

    instrument: Mapped[Instrument] = relationship()
    account: Mapped[Account] = relationship()


class CashEvent(Base):
    __tablename__ = "cash_events"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_cash_event_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id"))
    raw_row_id: Mapped[int | None] = mapped_column(ForeignKey("raw_rows.id"), nullable=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"), nullable=True)

    type: Mapped[str] = mapped_column(String(48))  # event_settlement, fee, dividend, deposit, other
    amount = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    ts_raw: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ts_utc: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    ts_pacific: Mapped[str | None] = mapped_column(String(40), nullable=True)
    date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)
    report_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    settle_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    dedupe_key: Mapped[str] = mapped_column(String(160))
    # True when this cash row duplicates a settlement already represented in Trades —
    # counted once, never twice.
    duplicate_of_execution_id: Mapped[int | None] = mapped_column(
        ForeignKey("executions.id"), nullable=True
    )

    instrument: Mapped[Instrument | None] = relationship()
    account: Mapped[Account] = relationship()


class Fee(Base):
    __tablename__ = "fees"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int | None] = mapped_column(ForeignKey("executions.id"), nullable=True)
    cash_event_id: Mapped[int | None] = mapped_column(ForeignKey("cash_events.id"), nullable=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(32))  # commission | transaction_fee | other
    amount = mapped_column(Money)  # signed, negative = cost
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)


class PositionLot(Base):
    __tablename__ = "position_lots"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    open_execution_id: Mapped[int] = mapped_column(ForeignKey("executions.id"))

    open_date_pacific: Mapped[dt.date] = mapped_column(Date)
    open_ts_utc: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    quantity = mapped_column(Money)  # signed: + long lot, - short lot
    quantity_remaining = mapped_column(Money)
    open_price = mapped_column(Money)
    open_cost = mapped_column(Money)  # signed cash at open excl. commission (buy -, short sell +)
    open_commission = mapped_column(Money)  # signed
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | closed

    instrument: Mapped[Instrument] = relationship()
    open_execution: Mapped[Execution] = relationship()


class LotMatch(Base):
    __tablename__ = "lot_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Nullable: an event-contract settlement can realize cash with no open lot
    # (e.g. payout of a fully paired position).
    lot_id: Mapped[int | None] = mapped_column(
        ForeignKey("position_lots.id"), nullable=True, index=True
    )
    close_execution_id: Mapped[int | None] = mapped_column(
        ForeignKey("executions.id"), nullable=True
    )
    close_cash_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("cash_events.id"), nullable=True
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)

    quantity = mapped_column(Money)  # positive quantity matched
    open_cost_alloc = mapped_column(Money)
    close_proceeds = mapped_column(Money)
    open_commission_alloc = mapped_column(Money)
    close_commission_alloc = mapped_column(Money)
    other_fees = mapped_column(Money)
    realized_pnl = mapped_column(Money)
    close_date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(
        String(16), default="trade"
    )  # trade|expiration|assignment|exercise|settlement
    match_method: Mapped[str] = mapped_column(String(16), default="FIFO")
    calculation: Mapped[list] = mapped_column(JSON, default=list)  # human-readable arithmetic lines

    lot: Mapped[PositionLot | None] = relationship()
    close_execution: Mapped[Execution | None] = relationship()
    instrument: Mapped[Instrument] = relationship()


class EventGroup(Base):
    """A connected event-contract transaction: all legs + settlement treated as one economic unit."""

    __tablename__ = "event_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    market_key: Mapped[str] = mapped_column(String(255))
    venue: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="resolved")  # resolved | unresolved
    opening_cost = mapped_column(Money, default=None, nullable=True)
    closing_cash = mapped_column(Money, default=None, nullable=True)
    settlement_amount = mapped_column(Money, default=None, nullable=True)
    fees = mapped_column(Money, default=None, nullable=True)
    net_pnl = mapped_column(Money, default=None, nullable=True)
    calculation: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Settlement(Base):
    __tablename__ = "settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"), nullable=True)
    cash_event_id: Mapped[int | None] = mapped_column(ForeignKey("cash_events.id"), nullable=True)
    execution_id: Mapped[int | None] = mapped_column(ForeignKey("executions.id"), nullable=True)
    event_group_id: Mapped[int | None] = mapped_column(ForeignKey("event_groups.id"), nullable=True)
    amount = mapped_column(Money)
    date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(32), default="event_settlement")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    instrument: Mapped[Instrument | None] = relationship()


class ReportedDaily(Base):
    """IBKR-reported per-day summary values (MTM performance / NAV change) used for
    the MTM view and reconciliation."""

    __tablename__ = "reported_daily"
    __table_args__ = (
        UniqueConstraint("account_id", "report_date", "source", name="uq_reported_daily"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    report_date: Mapped[dt.date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(48))  # EquitySummary | MTMPerformance | ChangeInNAV
    realized = mapped_column(Money, nullable=True)
    unrealized = mapped_column(Money, nullable=True)
    mtm_total = mapped_column(Money, nullable=True)
    nav_start = mapped_column(Money, nullable=True)
    nav_end = mapped_column(Money, nullable=True)


class DailyPnl(Base):
    __tablename__ = "daily_pnl"
    __table_args__ = (UniqueConstraint("account_id", "date_pacific", name="uq_daily_pnl"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    date_pacific: Mapped[dt.date] = mapped_column(Date, index=True)

    realized_pnl = mapped_column(Money, default=None)
    settlement_cash = mapped_column(Money, default=None)
    mtm_pnl = mapped_column(Money, nullable=True)  # only when IBKR summary data exists
    gross_pnl = mapped_column(Money, default=None)
    commissions = mapped_column(Money, default=None)
    other_fees = mapped_column(Money, default=None)
    executions_count: Mapped[int] = mapped_column(Integer, default=0)
    positions_count: Mapped[int] = mapped_column(Integer, default=0)
    unresolved: Mapped[bool] = mapped_column(Boolean, default=False)
    computed_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.UTC)
    )


class ReconciliationResult(Base):
    __tablename__ = "reconciliation_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))  # day | import
    key: Mapped[str] = mapped_column(String(64), index=True)  # date string or import id
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    field: Mapped[str] = mapped_column(String(48))
    ours = mapped_column(Money, nullable=True)
    reported = mapped_column(Money, nullable=True)
    difference = mapped_column(Money, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32)
    )  # reconciled | reconciled_timing | unresolved | missing_source
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.UTC)
    )


class ManualAdjustment(Base):
    __tablename__ = "manual_adjustments"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, index=True)
    amount = mapped_column(Money)
    category: Mapped[str] = mapped_column(String(48))
    explanation: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.UTC)
    )


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_type: Mapped[str] = mapped_column(String(32))  # activity | trade_confirmation
    started_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.UTC)
    )
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")  # running | success | error
    message: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )  # never contains the token
    import_id: Mapped[int | None] = mapped_column(ForeignKey("imports.id"), nullable=True)
