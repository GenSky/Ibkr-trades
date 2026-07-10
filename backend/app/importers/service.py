"""Import orchestration: parse -> adapt -> persist (raw + normalized) ->
rebuild derived P&L state. Fully idempotent: duplicate files are rejected by
SHA-256; duplicate rows (overlapping reports) are detected by stable IBKR
identifiers and counted, not re-imported."""

from __future__ import annotations

import datetime as dt
import hashlib
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..engine.rebuild import rebuild_derived
from ..models import (
    Account,
    CashEvent,
    Execution,
    ImportFile,
    Instrument,
    RawRow,
    ReportedDaily,
)
from ..timeutil import pacific_date, parse_date, parse_datetime, to_pacific, to_utc
from . import canonical as canon
from .adapters import SECTION_ADAPTERS, AdapterContext
from .detect import parse_any, sanitize_filename, sha256_hex
from .fields import map_row


def _get_or_create_account(db: Session, account_id: str) -> Account:
    acct = db.scalar(select(Account).where(Account.account_id == account_id))
    if not acct:
        acct = Account(account_id=account_id)
        db.add(acct)
        db.flush()
    return acct


def _instrument_key(e) -> str:
    if e.conid:
        return f"conid:{e.conid}"
    parts = [
        e.account,
        e.asset_category,
        e.exchange or "",
        e.symbol,
        e.expiry_raw or "",
        str(e.strike or ""),
        e.put_call or "",
        e.currency,
        str(e.multiplier or ""),
    ]
    return "key:" + "|".join(str(p).upper() for p in parts)


def _get_or_create_instrument(db: Session, e: canon.CanonicalExecution, cache: dict) -> Instrument:
    key = _instrument_key(e)
    if key in cache:
        return cache[key]
    inst = db.scalar(select(Instrument).where(Instrument.instrument_key == key))
    if not inst:
        inst = Instrument(
            conid=e.conid,
            instrument_key=key,
            asset_category=e.asset_category,
            symbol=e.symbol,
            description=e.description,
            exchange=e.exchange,
            currency=e.currency,
            multiplier=e.multiplier,
            expiry=parse_date(e.expiry_raw),
            strike=e.strike,
            put_call=e.put_call,
            underlying_symbol=e.underlying,
            is_event_contract=e.is_event,
            event_venue=e.event_venue,
        )
        db.add(inst)
        db.flush()
    cache[key] = inst
    return inst


def _exec_dedupe_key(e: canon.CanonicalExecution) -> str:
    for prefix, val in (("exec", e.exec_id), ("trade", e.trade_id), ("txn", e.transaction_id)):
        if val:
            return f"{prefix}:{e.account}:{val}"
    basis = "|".join(
        str(x)
        for x in (e.account, e.conid or e.symbol, e.ts_raw, e.quantity, e.price, e.proceeds, e.side)
    )
    return "hash:" + hashlib.sha256(basis.encode()).hexdigest()[:32]


def _cash_dedupe_key(c: canon.CanonicalCash) -> str:
    if c.transaction_id:
        return f"txn:{c.account}:{c.transaction_id}"
    basis = "|".join(
        str(x) for x in (c.account, c.type, c.amount, c.report_date_raw, c.description)
    )
    return "cash:" + hashlib.sha256(basis.encode()).hexdigest()[:32]


def _timestamps(ts_raw: str | None, report_date_raw: str | None):
    """Parse a row's raw timestamp into (ts_utc, ts_pacific_iso, date_pacific).

    Falls back to the report date (midday, report timezone) when no execution
    timestamp exists. The Pacific date always comes from timezone conversion —
    never from truncating UTC.
    """
    settings = get_settings()
    aware = parse_datetime(ts_raw, settings.ibkr_report_timezone) or parse_datetime(
        report_date_raw, settings.ibkr_report_timezone
    )
    if aware is None:
        return None, None, None
    return to_utc(aware).replace(tzinfo=None), to_pacific(aware).isoformat(), pacific_date(aware)


class ImportService:
    def __init__(self, db: Session):
        self.db = db

    def import_file(
        self, filename: str, content: bytes, source: str = "upload", is_demo: bool = False
    ) -> ImportFile:
        db = self.db
        filename = sanitize_filename(filename)
        digest = sha256_hex(content)

        existing = db.scalar(select(ImportFile).where(ImportFile.sha256 == digest))
        if existing:
            dup = ImportFile(
                filename=filename,
                sha256=f"dup:{digest[:57]}:{dt.datetime.now().strftime('%f')}",
                file_type=existing.file_type,
                source=source,
                status="duplicate",
                warnings=[
                    f"Identical file already imported as #{existing.id} ({existing.filename})"
                ],
                sections=[],
            )
            db.add(dup)
            db.commit()
            return dup

        try:
            parsed = parse_any(content)
        except ValueError as exc:
            failed = ImportFile(
                filename=filename,
                sha256=digest,
                file_type="unknown",
                source=source,
                status="failed",
                warnings=[str(exc)],
                sections=[],
            )
            db.add(failed)
            db.commit()
            return failed

        imp = ImportFile(
            filename=filename,
            sha256=digest,
            file_type=parsed.file_type,
            source=source,
            warnings=list(parsed.warnings),
            sections=[],
            is_demo=is_demo,
        )
        db.add(imp)
        db.flush()

        ctx = AdapterContext(file_type=parsed.file_type, statement_meta=parsed.statement_meta)
        warnings: list[str] = list(parsed.warnings)
        sections_diag: list[dict] = []
        totals = {"imported": 0, "skipped": 0, "duplicate": 0}
        inst_cache: dict = {}
        seen_exec_keys: set[str] = set(db.scalars(select(Execution.dedupe_key)).all())
        seen_cash_keys: set[str] = set(db.scalars(select(CashEvent.dedupe_key)).all())

        for section, rows in parsed.sections.items():
            adapter = SECTION_ADAPTERS.get(section)
            recognized: set[str] = set()
            unknown: set[str] = set()
            s_imported = s_skipped = s_dup = 0
            for idx, raw in enumerate(rows):
                _, unk = map_row(raw)
                unknown.update(unk)
                recognized.update(k for k in raw if k not in unk)

                raw_row = RawRow(
                    import_id=imp.id,
                    section=section,
                    row_index=idx,
                    raw=raw,
                    dedupe_key="",
                    status="imported",
                )
                db.add(raw_row)

                if adapter is None:
                    raw_row.status = "skipped"
                    raw_row.reason = f"no adapter for section {section}"
                    s_skipped += 1
                    continue

                result = adapter(raw, ctx)
                warnings.extend(result.warnings)

                if result.skip_reason and not (result.executions or result.cash or result.reported):
                    raw_row.status = "skipped"
                    raw_row.reason = result.skip_reason
                    s_skipped += 1
                    continue

                row_imported = False
                row_dup = False
                db.flush()

                for e in result.executions:
                    key = _exec_dedupe_key(e)
                    raw_row.dedupe_key = key
                    if key in seen_exec_keys:
                        row_dup = True
                        continue
                    seen_exec_keys.add(key)
                    acct = _get_or_create_account(db, e.account)
                    inst = _get_or_create_instrument(db, e, inst_cache)
                    ts_utc, ts_pac, date_pac = _timestamps(e.ts_raw, e.report_date_raw)
                    if date_pac is None:
                        raw_row.status = "skipped"
                        raw_row.reason = "unparseable timestamp"
                        warnings.append(f"{section}[{idx}]: unparseable timestamp {e.ts_raw!r}")
                        s_skipped += 1
                        row_imported = False
                        break
                    db.add(
                        Execution(
                            import_id=imp.id,
                            raw_row_id=raw_row.id,
                            account_id=acct.id,
                            instrument_id=inst.id,
                            trade_id=e.trade_id,
                            transaction_id=e.transaction_id,
                            exec_id=e.exec_id,
                            order_id=e.order_id,
                            order_reference=e.order_reference,
                            side=e.side,
                            open_close=e.open_close,
                            notes=e.notes,
                            kind=e.kind,
                            quantity=e.quantity,
                            price=e.price,
                            proceeds=e.proceeds,
                            commission=e.commission,
                            other_fees=e.other_fees,
                            net_cash=e.effective_net_cash(),
                            multiplier=e.multiplier,
                            ibkr_realized_pnl=e.ibkr_realized_pnl,
                            currency=e.currency,
                            ts_raw=e.ts_raw,
                            ts_utc=ts_utc,
                            ts_pacific=ts_pac,
                            date_pacific=date_pac,
                            report_date=parse_date(e.report_date_raw),
                            settle_date=parse_date(e.settle_date_raw),
                            dedupe_key=key,
                        )
                    )
                    row_imported = True

                for c in result.cash:
                    key = _cash_dedupe_key(c)
                    raw_row.dedupe_key = key
                    if key in seen_cash_keys:
                        row_dup = True
                        continue
                    seen_cash_keys.add(key)
                    acct = _get_or_create_account(db, c.account)
                    inst_id = None
                    if c.symbol:
                        pseudo = canon.CanonicalExecution(
                            account=c.account,
                            symbol=c.symbol,
                            asset_category=c.asset_category or "STK",
                            side="BUY",
                            quantity=Decimal(1),
                            price=Decimal(0),
                            proceeds=Decimal(0),
                            conid=c.conid,
                            description=c.description,
                            exchange=c.exchange,
                            currency=c.currency,
                            is_event=c.is_event,
                            event_venue=c.event_venue,
                        )
                        inst_id = _get_or_create_instrument(self.db, pseudo, inst_cache).id
                    ts_utc, ts_pac, date_pac = _timestamps(c.ts_raw, c.report_date_raw)
                    if date_pac is None:
                        raw_row.status = "skipped"
                        raw_row.reason = "unparseable timestamp"
                        s_skipped += 1
                        break
                    db.add(
                        CashEvent(
                            import_id=imp.id,
                            raw_row_id=raw_row.id,
                            account_id=acct.id,
                            instrument_id=inst_id,
                            type=c.type,
                            amount=c.amount,
                            currency=c.currency,
                            description=c.description,
                            transaction_id=c.transaction_id,
                            ts_raw=c.ts_raw,
                            ts_utc=ts_utc,
                            ts_pacific=ts_pac,
                            date_pacific=date_pac,
                            report_date=parse_date(c.report_date_raw),
                            settle_date=parse_date(c.settle_date_raw),
                            dedupe_key=key,
                        )
                    )
                    row_imported = True

                for r in result.reported:
                    acct = _get_or_create_account(db, r.account)
                    rdate = parse_date(r.report_date_raw)
                    if rdate is None:
                        continue
                    existing_rd = db.scalar(
                        select(ReportedDaily).where(
                            ReportedDaily.account_id == acct.id,
                            ReportedDaily.report_date == rdate,
                            ReportedDaily.source == r.source,
                        )
                    )
                    if existing_rd:
                        existing_rd.realized = r.realized
                        existing_rd.unrealized = r.unrealized
                        existing_rd.mtm_total = r.mtm_total
                        existing_rd.nav_start = r.nav_start
                        existing_rd.nav_end = r.nav_end
                        row_dup = True
                    else:
                        db.add(
                            ReportedDaily(
                                account_id=acct.id,
                                report_date=rdate,
                                source=r.source,
                                realized=r.realized,
                                unrealized=r.unrealized,
                                mtm_total=r.mtm_total,
                                nav_start=r.nav_start,
                                nav_end=r.nav_end,
                            )
                        )
                        row_imported = True

                if row_imported:
                    s_imported += 1
                elif row_dup:
                    raw_row.status = "duplicate"
                    raw_row.reason = "row already imported (stable IBKR identifier matched)"
                    s_dup += 1
                elif raw_row.status == "imported":
                    raw_row.status = "skipped"
                    raw_row.reason = raw_row.reason or result.skip_reason or "nothing to import"
                    s_skipped += 1

            sections_diag.append(
                {
                    "name": section,
                    "rows": len(rows),
                    "imported": s_imported,
                    "skipped": s_skipped,
                    "duplicates": s_dup,
                    "recognized_fields": sorted(recognized),
                    "unknown_fields": sorted(unknown),
                }
            )
            totals["imported"] += s_imported
            totals["skipped"] += s_skipped
            totals["duplicate"] += s_dup

        imp.rows_imported = totals["imported"]
        imp.rows_skipped = totals["skipped"]
        imp.rows_duplicate = totals["duplicate"]
        imp.sections = sections_diag
        imp.warnings = warnings
        imp.status = "imported"
        db.flush()

        # Rebuild all derived state (lots, matches, event groups, daily P&L,
        # reconciliation) from the full normalized ledger — order-independent.
        rebuild_derived(db)
        db.commit()
        return imp
