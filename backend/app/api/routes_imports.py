"""Import upload + diagnostics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..importers.service import ImportService
from ..models import ImportFile, ReconciliationResult

router = APIRouter()

MAX_UPLOAD_BYTES = 100 * 1024 * 1024


def _summary(imp: ImportFile) -> dict:
    return {
        "id": imp.id,
        "filename": imp.filename,
        "sha256": imp.sha256 if not imp.sha256.startswith("dup:") else imp.sha256.split(":")[1],
        "file_type": imp.file_type,
        "source": imp.source,
        "status": imp.status,
        "imported_at": imp.imported_at.isoformat() + "Z" if imp.imported_at else None,
        "rows_imported": imp.rows_imported,
        "rows_skipped": imp.rows_skipped,
        "rows_duplicate": imp.rows_duplicate,
        "warning_count": len(imp.warnings or []),
        "warnings": imp.warnings or [],
    }


@router.post("/imports", status_code=201)
def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file too large")
    if not content:
        raise HTTPException(400, "empty file")
    imp = ImportService(db).import_file(file.filename or "upload", content)
    return _summary(imp)


@router.get("/imports")
def list_imports(db: Session = Depends(get_db)):
    imports = db.scalars(select(ImportFile).order_by(ImportFile.id.desc())).all()
    return [_summary(i) for i in imports]


@router.get("/imports/{import_id}")
def import_detail(import_id: int, db: Session = Depends(get_db)):
    imp = db.get(ImportFile, import_id)
    if not imp:
        raise HTTPException(404, "import not found")
    recon = db.scalars(
        select(ReconciliationResult).where(ReconciliationResult.status != "reconciled")
    ).all()
    return {
        **_summary(imp),
        "sections": imp.sections or [],
        "reconciliation": [
            {
                "scope": r.scope,
                "key": r.key,
                "field": r.field,
                "ours": str(r.ours) if r.ours is not None else None,
                "reported": str(r.reported) if r.reported is not None else None,
                "difference": str(r.difference) if r.difference is not None else None,
                "status": r.status,
                "note": r.note,
            }
            for r in recon
        ],
    }
