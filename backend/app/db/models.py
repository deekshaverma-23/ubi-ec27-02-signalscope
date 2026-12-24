"""
PostgreSQL + pgvector ORM Models for SignalScope (UBI-EC27-02).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # 'analyst' | 'physician'
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("role IN ('analyst', 'physician')", name="ck_users_role"),
    )


class Drug(Base):
    __tablename__ = "drugs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generic_name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    brand_names: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    spl_set_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meddra_pt: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class DrugEventStat(Base):
    __tablename__ = "drug_event_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generic_drug_name: Mapped[str] = mapped_column(String(128), ForeignKey("drugs.generic_name"), nullable=False)
    meddra_pt: Mapped[str] = mapped_column(String(255), ForeignKey("events.meddra_pt"), nullable=False)
    quarter: Mapped[str] = mapped_column(String(16), nullable=False)  # e.g., '2024Q1' or 'ALL'

    a_count: Mapped[int] = mapped_column(Integer, nullable=False)
    b_count: Mapped[int] = mapped_column(Integer, nullable=False)
    c_count: Mapped[int] = mapped_column(Integer, nullable=False)
    d_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_reports_n: Mapped[int] = mapped_column(Integer, nullable=False)

    prr: Mapped[float] = mapped_column(Float, nullable=False)
    prr_ci_lower: Mapped[float] = mapped_column(Float, nullable=False)
    prr_ci_upper: Mapped[float] = mapped_column(Float, nullable=False)

    ror: Mapped[float] = mapped_column(Float, nullable=False)
    ror_ci_lower: Mapped[float] = mapped_column(Float, nullable=False)
    ror_ci_upper: Mapped[float] = mapped_column(Float, nullable=False)

    serious_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    death_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hospitalization_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    outcome_breakdown_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    is_candidate_signal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint("generic_drug_name", "meddra_pt", "quarter", name="uq_drug_event_quarter"),
        CheckConstraint("a_count >= 0 AND b_count >= 0 AND c_count >= 0 AND d_count >= 0", name="ck_non_negative_counts"),
        Index("ix_stats_drug_event", "generic_drug_name", "meddra_pt"),
        Index("ix_stats_quarter_prr", "quarter", "prr"),
    )


class Signal(Base):
    __tablename__ = "signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generic_drug_name: Mapped[str] = mapped_column(String(128), ForeignKey("drugs.generic_name"), nullable=False)
    meddra_pt: Mapped[str] = mapped_column(String(255), ForeignKey("events.meddra_pt"), nullable=False)
    latest_prr: Mapped[float] = mapped_column(Float, nullable=False)
    latest_ror: Mapped[float] = mapped_column(Float, nullable=False)
    case_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="New", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), onupdate=utcnow, nullable=False
    )

    assessments: Mapped[list[SignalAssessment]] = relationship("SignalAssessment", back_populates="signal")
    comments: Mapped[list[SignalComment]] = relationship("SignalComment", back_populates="signal")

    __table_args__ = (
        UniqueConstraint("generic_drug_name", "meddra_pt", name="uq_signal_drug_event"),
        CheckConstraint("status IN ('New', 'Under Review', 'Pending Approval', 'Escalated', 'Closed')", name="ck_signal_status"),
        Index("ix_signals_status_prr", "status", "latest_prr"),
    )


class SignalAssessment(Base):
    __tablename__ = "signal_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[int] = mapped_column(Integer, ForeignKey("signals.id"), nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    listedness_status: Mapped[str] = mapped_column(String(64), nullable=False)  # 'Listed' | 'Unlisted' | 'Partially Listed'
    recommendation: Mapped[str] = mapped_column(String(64), nullable=False)  # 'Recommend Escalation' | 'Recommend Close' | 'Continue Monitoring'
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    stats_snapshot_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    tool_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Pending Approval", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    signal: Mapped[Signal] = relationship("Signal", back_populates="assessments")
    approval: Mapped[Approval | None] = relationship("Approval", back_populates="assessment", uselist=False)

    __table_args__ = (
        CheckConstraint("status IN ('Draft', 'Pending Approval', 'Approved', 'Rejected')", name="ck_assessment_status"),
    )


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(Integer, ForeignKey("signal_assessments.id"), unique=True, nullable=False)
    signal_id: Mapped[int] = mapped_column(Integer, ForeignKey("signals.id"), nullable=False, index=True)
    physician_username: Mapped[str] = mapped_column(String(64), ForeignKey("users.username"), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # 'Approved' | 'Rejected'
    target_signal_status: Mapped[str] = mapped_column(String(32), nullable=False)  # 'Escalated' | 'Closed' | 'Under Review'
    physician_notes: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    assessment: Mapped[SignalAssessment] = relationship("SignalAssessment", back_populates="approval")

    __table_args__ = (
        CheckConstraint("decision IN ('Approved', 'Rejected')", name="ck_approval_decision"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_username: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False, index=True
    )


class LabelChunk(Base):
    __tablename__ = "label_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    drug_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    set_id: Mapped[str] = mapped_column(String(128), nullable=False)
    section_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)


class SignalComment(Base):
    """FR-G03: Analyst & Physician discussion thread per signal."""

    __tablename__ = "signal_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[int] = mapped_column(Integer, ForeignKey("signals.id"), nullable=False, index=True)
    author_username: Mapped[str] = mapped_column(String(64), nullable=False)
    author_role: Mapped[str] = mapped_column(String(32), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    signal: Mapped[Signal] = relationship("Signal", back_populates="comments")


class PipelineDqResult(Base):
    """Persisted Data Quality checks surfaced in the UI & Runbook."""

    __tablename__ = "pipeline_dq_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    check_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    check_name: Mapped[str] = mapped_column(String(128), nullable=False)
    layer: Mapped[str] = mapped_column(String(32), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    metric_value: Mapped[str] = mapped_column(String(128), nullable=False)
    threshold: Mapped[str] = mapped_column(String(128), nullable=False)
    checked_at: Mapped[str] = mapped_column(String(64), nullable=False)