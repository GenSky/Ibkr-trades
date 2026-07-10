"""Seed the database with SYNTHETIC demo data.

Imports the synthetic fixture statements (clearly fake accounts, symbols and
amounts — no real brokerage data) and flags them so the UI shows a DEMO DATA
banner. Idempotent: re-running skips already-imported files.

Usage:  python -m app.demo
"""

from __future__ import annotations

import pathlib
import sys

from .db import Base, SessionLocal, engine
from .importers.service import ImportService

FIXTURES = pathlib.Path(__file__).resolve().parent.parent / "tests" / "fixtures"
DEMO_FILES = [
    "activity_stock.xml",
    "activity_options.xml",
    "activity_forecast.xml",
    "activity_stock.csv",
    "trade_confirmation.xml",
    "trade_confirmation.csv",
]


def seed() -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        service = ImportService(db)
        for name in DEMO_FILES:
            path = FIXTURES / name
            if not path.exists():
                print(f"skip {name}: fixture not found", file=sys.stderr)
                continue
            imp = service.import_file(
                f"DEMO_{name}", path.read_bytes(), source="demo_seed", is_demo=True
            )
            print(
                f"{name}: {imp.status} ({imp.rows_imported} rows, {imp.rows_duplicate} duplicates)"
            )
    finally:
        db.close()


if __name__ == "__main__":
    seed()
