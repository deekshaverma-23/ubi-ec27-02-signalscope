"""
Signals Router: Candidate Signal Overview, Filtering, Pagination & Analyst Comments (FR-G03).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.security import get_current_user
from backend.app.db.models import DrugEventStat, Signal, SignalComment, User
from backend.app.db.session import get_db
from backend.app.schemas.schemas import (
    CommentCreateRequest,
    CommentResponse,
    PaginatedSignalsResponse,
    SignalSummary,
)

router = APIRouter(prefix="/signals", tags=["Signals"])


@router.get("", response_model=PaginatedSignalsResponse)
def list_signals(
    drug: str | None = Query(default=None, description="Filter by generic drug name"),
    event: str | None = Query(default=None, description="Substring match on MedDRA preferred term"),
    quarter: str | None = Query(default=None, description="Optional quarter filter (e.g., 2024Q1 or ALL)"),
    serious_only: bool = Query(default=False, description="Only show pairs with serious cases > 0"),
    min_prr: float = Query(default=2.0, ge=0.0, description="Minimum PRR threshold"),
    min_cases: int = Query(default=3, ge=1, description="Minimum case count (a)"),
    status_filter: str | None = Query(default=None, alias="status", description="Filter by triage status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> PaginatedSignalsResponse:
    target_quarter = quarter.strip().upper() if quarter else "ALL"

    stmt = (
        select(Signal, DrugEventStat)
        .join(
            DrugEventStat,
            (Signal.generic_drug_name == DrugEventStat.generic_drug_name)
            & (Signal.meddra_pt == DrugEventStat.meddra_pt)
            & (DrugEventStat.quarter == target_quarter),
        )
        .where(
            DrugEventStat.prr >= min_prr,
            DrugEventStat.a_count >= min_cases,
        )
    )

    if drug:
        stmt = stmt.where(Signal.generic_drug_name == drug.strip().lower())
    if event:
        stmt = stmt.where(Signal.meddra_pt.ilike(f"%{event.strip()}%"))
    if serious_only:
        stmt = stmt.where(DrugEventStat.serious_count > 0)
    if status_filter:
        stmt = stmt.where(Signal.status == status_filter)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)

    rows = db.execute(
        stmt.order_by(DrugEventStat.prr.desc(), DrugEventStat.a_count.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        SignalSummary(
            id=sig.id,
            generic_drug_name=sig.generic_drug_name,
            meddra_pt=sig.meddra_pt,
            latest_prr=stat.prr,
            latest_ror=stat.ror,
            case_count=stat.a_count,
            serious_count=stat.serious_count,
            death_count=stat.death_count,
            status=sig.status,
            updated_at=sig.updated_at,
        )
        for sig, stat in rows
    ]

    return PaginatedSignalsResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{signal_id}", response_model=SignalSummary)
def get_signal(
    signal_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SignalSummary:
    row = db.execute(
        select(Signal, DrugEventStat)
        .join(
            DrugEventStat,
            (Signal.generic_drug_name == DrugEventStat.generic_drug_name)
            & (Signal.meddra_pt == DrugEventStat.meddra_pt)
            & (DrugEventStat.quarter == "ALL"),
        )
        .where(Signal.id == signal_id)
    ).first()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found.")

    sig, stat = row
    return SignalSummary(
        id=sig.id,
        generic_drug_name=sig.generic_drug_name,
        meddra_pt=sig.meddra_pt,
        latest_prr=stat.prr,
        latest_ror=stat.ror,
        case_count=stat.a_count,
        serious_count=stat.serious_count,
        death_count=stat.death_count,
        status=sig.status,
        updated_at=sig.updated_at,
    )


@router.get("/{signal_id}/comments", response_model=list[CommentResponse])
def list_signal_comments(
    signal_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CommentResponse]:
    comments = db.scalars(
        select(SignalComment)
        .where(SignalComment.signal_id == signal_id)
        .order_by(SignalComment.created_at.asc())
    ).all()
    return [
        CommentResponse(
            id=c.id,
            signal_id=c.signal_id,
            author_username=c.author_username,
            author_role=c.author_role,
            body=c.body,
            created_at=c.created_at,
        )
        for c in comments
    ]


@router.post("/{signal_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
def add_signal_comment(
    signal_id: int,
    payload: CommentCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CommentResponse:
    signal = db.get(Signal, signal_id)
    if not signal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found.")

    comment = SignalComment(
        signal_id=signal_id,
        author_username=current_user.username,
        author_role=current_user.role,
        body=payload.body.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CommentResponse(
        id=comment.id,
        signal_id=comment.signal_id,
        author_username=comment.author_username,
        author_role=comment.author_role,
        body=comment.body,
        created_at=comment.created_at,
    )