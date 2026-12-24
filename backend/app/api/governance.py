"""
Governance & Observability Router: Persisted Pipeline DQ Checks & Immutable Audit Log.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import get_current_user
from backend.app.db.models import AuditLog, PipelineDqResult, User
from backend.app.db.session import get_db
from backend.app.schemas.schemas import AuditLogResponse, DataQualityCheckResponse

router = APIRouter(tags=["Data Quality & Audit"])


@router.get("/dq-results", response_model=list[DataQualityCheckResponse])
def get_dq_results(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DataQualityCheckResponse]:
    rows = db.scalars(select(PipelineDqResult).order_by(PipelineDqResult.check_id.asc())).all()
    return [
        DataQualityCheckResponse(
            check_id=r.check_id,
            check_name=r.check_name,
            layer=r.layer,
            passed=r.passed,
            metric_value=r.metric_value,
            threshold=r.threshold,
            checked_at=r.checked_at,
        )
        for r in rows
    ]


@router.get("/audit-log", response_model=list[AuditLogResponse])
def get_audit_log(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AuditLogResponse]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [
        AuditLogResponse(
            id=r.id,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            action=r.action,
            actor_username=r.actor_username,
            actor_role=r.actor_role,
            details=json.loads(r.details_json or "{}"),
            created_at=r.created_at,
        )
        for r in rows
    ]
