"""
Signal Assessments & Physician Approval Gate Router:
- POST /assessments/{signal_id}/draft -> Invokes Signal Assessment Agent (creates 'Pending Approval' draft)
- GET /assessments -> Lists assessments (optionally filtered by signal_id or status)
- POST /assessments/{id}/decision -> Physician-only approval/rejection gate (enforced via require_physician)
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agent.graph import run_signal_assessment_agent
from backend.app.core.security import get_current_user, require_physician
from backend.app.db.models import Approval, AuditLog, Signal, SignalAssessment, User
from backend.app.db.session import get_db
from backend.app.schemas.schemas import (
    ApprovalRecordResponse,
    AssessmentResponse,
    PhysicianDecisionRequest,
)

router = APIRouter(prefix="/assessments", tags=["Assessments & Approvals"])


def _serialize_assessment(a: SignalAssessment, sig: Signal) -> AssessmentResponse:
    approval_resp = None
    if a.approval is not None:
        approval_resp = ApprovalRecordResponse(
            id=a.approval.id,
            physician_username=a.approval.physician_username,
            decision=a.approval.decision,
            target_signal_status=a.approval.target_signal_status,
            physician_notes=a.approval.physician_notes,
            decided_at=a.approval.decided_at,
        )

    return AssessmentResponse(
        id=a.id,
        signal_id=a.signal_id,
        generic_drug_name=sig.generic_drug_name,
        meddra_pt=sig.meddra_pt,
        created_by=a.created_by,
        listedness_status=a.listedness_status,
        recommendation=a.recommendation,
        rationale=a.rationale,
        citations=json.loads(a.citations_json or "[]"),
        stats_snapshot=json.loads(a.stats_snapshot_json or "{}"),
        tool_trace=json.loads(a.tool_trace_json or "[]"),
        status=a.status,
        created_at=a.created_at,
        approval=approval_resp,
    )


@router.post("/{signal_id}/draft", response_model=AssessmentResponse, status_code=status.HTTP_201_CREATED)
def draft_signal_assessment(
    signal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssessmentResponse:
    # Serialize draft creation and physician decisions for this signal.
    signal = db.get(Signal, signal_id, with_for_update=True)
    if not signal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found.")

    if signal.status not in {"New", "Under Review"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot draft an assessment while signal status is '{signal.status}'.",
        )
    pending = db.scalar(
        select(SignalAssessment.id)
        .where(SignalAssessment.signal_id == signal.id, SignalAssessment.status == "Pending Approval")
        .limit(1)
    )
    if pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This signal already has a pending assessment to review.",
        )

    assessment = run_signal_assessment_agent(
        db=db,
        signal=signal,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return _serialize_assessment(assessment, signal)


@router.get("", response_model=list[AssessmentResponse])
def list_assessments(
    signal_id: int | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AssessmentResponse]:
    stmt = select(SignalAssessment, Signal).join(Signal, SignalAssessment.signal_id == Signal.id)
    if signal_id is not None:
        stmt = stmt.where(SignalAssessment.signal_id == signal_id)
    if status_filter:
        stmt = stmt.where(SignalAssessment.status == status_filter)

    rows = db.execute(stmt.order_by(SignalAssessment.created_at.desc())).all()
    return [_serialize_assessment(a, sig) for a, sig in rows]


@router.post("/{assessment_id}/decision", response_model=AssessmentResponse)
def decide_assessment(
    assessment_id: int,
    payload: PhysicianDecisionRequest,
    db: Session = Depends(get_db),
    physician: User = Depends(require_physician),
) -> AssessmentResponse:
    assessment = db.get(SignalAssessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")

    # Lock the signal first (same lock order as draft creation) and refresh
    # the assessment so concurrent decisions cannot use an obsolete status.
    signal = db.get(Signal, assessment.signal_id, with_for_update=True)
    if not signal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked signal not found.")
    db.refresh(assessment, with_for_update=True)

    if assessment.status != "Pending Approval":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Assessment is already finalized with status '{assessment.status}'.",
        )
    if signal.status != "Pending Approval":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Linked signal is not awaiting approval (status: '{signal.status}').",
        )

    # Enforce logical consistency between decision and target status
    if payload.decision == "Rejected" and payload.target_signal_status == "Escalated":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot set target_signal_status to 'Escalated' when rejecting an assessment.",
        )

    prev_status = signal.status
    assessment.status = payload.decision
    signal.status = payload.target_signal_status

    approval = Approval(
        assessment_id=assessment.id,
        signal_id=signal.id,
        physician_username=physician.username,
        decision=payload.decision,
        target_signal_status=payload.target_signal_status,
        physician_notes=payload.physician_notes.strip(),
    )
    db.add(approval)

    db.add(
        AuditLog(
            entity_type="signal",
            entity_id=str(signal.id),
            action=f"PHYSICIAN_{payload.decision.upper()}",
            actor_username=physician.username,
            actor_role=physician.role,
            details_json=json.dumps(
                {
                    "assessment_id": assessment.id,
                    "previous_status": prev_status,
                    "new_status": signal.status,
                    "decision": payload.decision,
                    "physician_notes": payload.physician_notes.strip(),
                }
            ),
        )
    )

    db.commit()
    db.refresh(assessment)
    return _serialize_assessment(assessment, signal)
