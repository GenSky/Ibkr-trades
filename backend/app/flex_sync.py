"""Optional IBKR Flex Web Service sync — disabled by default.

Enabled only when IBKR_FLEX_SYNC_ENABLED=true AND a token is configured in
the backend .env. The token never leaves this module: it is not logged, not
stored in the database, and no endpoint returns it.

Flow (per IBKR Flex Web Service docs):
  1. SendRequest?t=TOKEN&q=QUERY_ID&v=3  -> ReferenceCode
  2. GetStatement?t=TOKEN&q=REFERENCE&v=3 (retry with exponential backoff
     while the report is still generating)
  3. Import idempotently through the normal import pipeline.

IBKR generates Flex statements at most a few times per hour; a minimum
interval between runs is enforced.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging

import httpx
from defusedxml import ElementTree as SafeET

from .config import get_settings
from .db import SessionLocal
from .importers.service import ImportService
from .models import SyncRun

log = logging.getLogger("flex_sync")

BASE = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService"
MIN_INTERVAL = dt.timedelta(minutes=15)
_BACKOFF_SECONDS = [5, 10, 20, 40, 80, 160]

_lock = asyncio.Lock()


class FlexSyncError(Exception):
    pass


async def _send_request(client: httpx.AsyncClient, token: str, query_id: str) -> str:
    r = await client.get(f"{BASE}/SendRequest", params={"t": token, "q": query_id, "v": "3"})
    r.raise_for_status()
    root = SafeET.fromstring(r.content)
    status = root.findtext("Status")
    if status != "Success":
        code = root.findtext("ErrorCode") or "?"
        msg = root.findtext("ErrorMessage") or "unknown error"
        raise FlexSyncError(f"SendRequest failed ({code}): {msg}")
    ref = root.findtext("ReferenceCode")
    if not ref:
        raise FlexSyncError("SendRequest returned no ReferenceCode")
    return ref


async def _get_statement(client: httpx.AsyncClient, token: str, reference: str) -> bytes:
    last_err = "statement not ready"
    for delay in _BACKOFF_SECONDS:
        r = await client.get(f"{BASE}/GetStatement", params={"t": token, "q": reference, "v": "3"})
        r.raise_for_status()
        body = r.content
        if body.lstrip().startswith(b"<FlexQueryResponse") or b"<FlexQueryResponse" in body[:500]:
            return body
        try:
            root = SafeET.fromstring(body)
            code = root.findtext("ErrorCode") or ""
            last_err = root.findtext("ErrorMessage") or last_err
            # 1019 = statement generation in progress
            if code not in ("1019", "1021", "1001", ""):
                raise FlexSyncError(f"GetStatement failed ({code}): {last_err}")
        except FlexSyncError:
            raise
        except Exception:
            pass
        log.info("Flex statement not ready; retrying in %ss", delay)
        await asyncio.sleep(delay)
    raise FlexSyncError(f"Statement never became ready: {last_err}")


async def run_sync(report_type: str) -> int | None:
    """Run one sync. Returns the import id (or None). Raises FlexSyncError."""
    settings = get_settings()
    if not settings.flex_sync_available:
        raise FlexSyncError(
            "Flex sync is disabled (set IBKR_FLEX_SYNC_ENABLED and IBKR_FLEX_TOKEN)"
        )
    query_id = (
        settings.ibkr_activity_query_id
        if report_type == "activity"
        else settings.ibkr_trade_query_id
    )
    if not query_id:
        raise FlexSyncError(f"No query id configured for {report_type}")

    if _lock.locked():
        raise FlexSyncError("A sync is already running")

    async with _lock:
        db = SessionLocal()
        run = SyncRun(report_type=report_type, status="running")
        db.add(run)
        db.commit()
        try:
            # Enforce a polite minimum interval between runs.
            prev = (
                db.query(SyncRun)
                .filter(
                    SyncRun.id != run.id,
                    SyncRun.report_type == report_type,
                    SyncRun.status == "success",
                )
                .order_by(SyncRun.id.desc())
                .first()
            )
            if (
                prev
                and prev.finished_at
                and (dt.datetime.now(dt.UTC).replace(tzinfo=None) - prev.finished_at < MIN_INTERVAL)
            ):
                raise FlexSyncError(f"Last successful sync was under {MIN_INTERVAL}; skipping")

            async with httpx.AsyncClient(timeout=60) as client:
                ref = await _send_request(client, settings.ibkr_flex_token, query_id)
                log.info("Flex %s request accepted (reference received)", report_type)
                body = await _get_statement(client, settings.ibkr_flex_token, ref)

            stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d%H%M%S")
            imp = ImportService(db).import_file(
                f"flex_{report_type}_{stamp}.xml", body, source="flex_sync"
            )
            run.status = "success"
            run.message = f"import #{imp.id}: {imp.status}, {imp.rows_imported} rows"
            run.import_id = imp.id
            run.finished_at = dt.datetime.now(dt.UTC).replace(tzinfo=None)
            db.commit()
            log.info("Flex %s sync finished: %s", report_type, run.message)
            return imp.id
        except Exception as exc:
            run.status = "error"
            run.message = str(exc)[:250]
            run.finished_at = dt.datetime.now(dt.UTC).replace(tzinfo=None)
            db.commit()
            log.warning("Flex %s sync failed: %s", report_type, exc)
            raise
        finally:
            db.close()


async def daily_scheduler() -> None:
    """Once-daily Activity import at the configured local hour."""
    from zoneinfo import ZoneInfo

    settings = get_settings()
    tz = ZoneInfo(settings.calendar_timezone)
    while True:
        now = dt.datetime.now(tz)
        target = now.replace(hour=settings.ibkr_sync_hour, minute=0, second=0, microsecond=0)
        if target <= now:
            target += dt.timedelta(days=1)
        await asyncio.sleep((target - now).total_seconds())
        try:
            await run_sync("activity")
        except Exception:
            pass  # already logged; try again tomorrow
