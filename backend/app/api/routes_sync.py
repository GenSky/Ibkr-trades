"""Flex sync endpoints. Credentials stay backend-side; responses never include
the token or query ids."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..flex_sync import run_sync
from ..models import SyncRun

router = APIRouter()


class SyncRunIn(BaseModel):
    report_type: str = "activity"


@router.get("/sync/status")
def status(db: Session = Depends(get_db)):
    settings = get_settings()
    runs = db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(20)).all()
    last = runs[0] if runs else None
    return {
        "enabled": settings.flex_sync_available,
        "last_run": last.started_at.isoformat() if last else None,
        "last_status": last.status if last else None,
        "history": [
            {
                "id": r.id,
                "report_type": r.report_type,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                "status": r.status,
                "message": r.message,
                "import_id": r.import_id,
            }
            for r in runs
        ],
    }


@router.post("/sync/run", status_code=202)
async def trigger(body: SyncRunIn):
    settings = get_settings()
    if not settings.flex_sync_available:
        raise HTTPException(409, "Flex sync is disabled; configure the backend .env to enable it")
    if body.report_type not in ("activity", "trade_confirmation"):
        raise HTTPException(400, "report_type must be 'activity' or 'trade_confirmation'")

    async def _run():
        try:
            await run_sync(body.report_type)
        except Exception:
            pass  # status recorded in sync_runs

    asyncio.get_running_loop().create_task(_run())
    return {"started": True}
