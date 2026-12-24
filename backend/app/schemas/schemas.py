"""
Pydantic Request & Response Schemas for SignalScope REST API.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Auth ---
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    full_name: str
    role: str


class UserProfile(BaseModel):
    id: int
    username: str
    full_name: str
    role: str


# --- Signals & Stats ---
class SignalSummary(BaseModel):
    id: int
    generic_drug_name: str
    meddra_pt: str
    latest_prr: float
    latest_ror: float
    case_count: int
    serious_count: int = 0
    death_count: int = 0
    status: str
    updated_at: datetime


class PaginatedSignalsResponse(BaseModel):
    items: list[SignalSummary]
    total: int
    page: int
    page_size: int


class QuarterStatPoint(BaseModel):
    quarter: str
    a_count: int
    b_count: int
    c_count: int
    d_count: int
    total_reports_n: int
    prr: float
    prr_ci_lower: float
    prr_ci_upper: float
    ror: float
    ror_ci_lower: float
    ror_ci_upper: float
    serious_count: int
    death_count: int
    hospitalization_count: int
    outcome_breakdown: dict[str, int]
    is_candidate_signal: bool


class DrugEventStatsDetail(BaseModel):
    generic_drug_name: str
    meddra_pt: str
    cumulative: QuarterStatPoint
    quarterly_trend: list[QuarterStatPoint]


# --- Comments (FR-G03) ---
class CommentCreateRequest(BaseModel):
    body: str = Field(..., min_length=2, max_length=2000)


class CommentResponse(BaseModel):
    id: int
    signal_id: int
    author_username: str
    author_role: str
    body: str
    created_at: datetime


# --- RAG Chat ---
class ChatRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    drug_name: str | None = Field(default=None, description="Optional generic drug filter")
    top_k: int = Field(default=4, ge=1, le=10)


class LabelCitation(BaseModel):
    chunk_id: int
    drug_name: str
    set_id: str
    section_name: str
    chunk_index: int
    score: float
    excerpt: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[LabelCitation]
    grounded: bool
    model_used: str


# --- Assessments & Physician Decision ---
class ApprovalRecordResponse(BaseModel):
    id: int
    physician_username: str
    decision: str
    target_signal_status: str
    physician_notes: str
    decided_at: datetime


class AssessmentResponse(BaseModel):
    id: int
    signal_id: int
    generic_drug_name: str
    meddra_pt: str
    created_by: str
    listedness_status: str
    recommendation: str
    rationale: str
    citations: list[dict[str, Any]]
    stats_snapshot: dict[str, Any]
    tool_trace: list[dict[str, Any]]
    status: str
    created_at: datetime
    approval: ApprovalRecordResponse | None = None


class PhysicianDecisionRequest(BaseModel):
    decision: Literal["Approved", "Rejected"]
    target_signal_status: Literal["Escalated", "Closed", "Under Review"]
    physician_notes: str = Field(..., min_length=5, max_length=2000)


# --- Data Quality & Audit Log ---
class DataQualityCheckResponse(BaseModel):
    check_id: str
    check_name: str
    layer: str
    passed: bool
    metric_value: str
    threshold: str
    checked_at: str


class AuditLogResponse(BaseModel):
    id: int
    entity_type: str
    entity_id: str
    action: str
    actor_username: str
    actor_role: str
    details: dict[str, Any]
    created_at: datetime
