"""Manual adjustments: stored separately, never touching imported records."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ManualAdjustment

router = APIRouter()


class AdjustmentIn(BaseModel):
    date: dt.date
    amount: str
    category: str
    explanation: str

    @field_validator("amount")
    @classmethod
    def _amount_decimal(cls, v: str) -> str:
        try:
            Decimal(v)
        except (InvalidOperation, TypeError) as exc:
            raise ValueError("amount must be a decimal string") from exc
        return v

    @field_validator("category", "explanation")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("required")
        return v.strip()


def _json(a: ManualAdjustment) -> dict:
    return {
        "id": a.id,
        "date": a.date.isoformat(),
        "amount": str(Decimal(a.amount)),
        "category": a.category,
        "explanation": a.explanation,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.post("/adjustments", status_code=201)
def create(body: AdjustmentIn, db: Session = Depends(get_db)):
    adj = ManualAdjustment(
        date=body.date,
        amount=Decimal(body.amount),
        category=body.category,
        explanation=body.explanation,
    )
    db.add(adj)
    db.commit()
    return _json(adj)


@router.get("/adjustments")
def list_adjustments(
    year: int | None = None, month: int | None = None, db: Session = Depends(get_db)
):
    q = select(ManualAdjustment).order_by(ManualAdjustment.date)
    rows = db.scalars(q).all()
    if year:
        rows = [a for a in rows if a.date.year == year and (not month or a.date.month == month)]
    return [_json(a) for a in rows]


@router.delete("/adjustments/{adj_id}", status_code=204)
def delete(adj_id: int, db: Session = Depends(get_db)):
    adj = db.get(ManualAdjustment, adj_id)
    if not adj:
        raise HTTPException(404, "adjustment not found")
    db.delete(adj)
    db.commit()
