"""
Statistics Router: Deterministic 2x2 contingency table, PRR, ROR, 95% CI & quarter-over-quarter trend.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import get_current_user
from backend.app.db.models import DrugEventStat, User
from backend.app.db.session import get_db
from backend.app.schemas.schemas import DrugEventStatsDetail, QuarterStatPoint

router = APIRouter(prefix="/stats", tags=["Statistics"])


def _to_stat_point(row: DrugEventStat) -> QuarterStatPoint:
    return QuarterStatPoint(
        quarter=row.quarter,
        a_count=row.a_count,
        b_count=row.b_count,
        c_count=row.c_count,
        d_count=row.d_count,
        total_reports_n=row.total_reports_n,
        prr=row.prr,
        prr_ci_lower=row.prr_ci_lower,
        prr_ci_upper=row.prr_ci_upper,
        ror=row.ror,
        ror_ci_lower=row.ror_ci_lower,
        ror_ci_upper=row.ror_ci_upper,
        serious_count=row.serious_count,
        death_count=row.death_count,
        hospitalization_count=row.hospitalization_count,
        outcome_breakdown=json.loads(row.outcome_breakdown_json or "{}"),
        is_candidate_signal=row.is_candidate_signal,
    )


@router.get("/{drug}/{event}", response_model=DrugEventStatsDetail)
def get_drug_event_stats(
    drug: str,
    event: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> DrugEventStatsDetail:
    d_norm = drug.strip().lower()
    e_norm = event.strip()

    rows = db.scalars(
        select(DrugEventStat)
        .where(
            DrugEventStat.generic_drug_name == d_norm,
            DrugEventStat.meddra_pt.ilike(e_norm),
        )
        .order_by(DrugEventStat.quarter.asc())
    ).all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No statistics found for drug '{d_norm}' and event '{e_norm}'.",
        )

    cum_row = next((r for r in rows if r.quarter == "ALL"), rows[-1])
    trend_rows = [r for r in rows if r.quarter != "ALL"]

    return DrugEventStatsDetail(
        generic_drug_name=cum_row.generic_drug_name,
        meddra_pt=cum_row.meddra_pt,
        cumulative=_to_stat_point(cum_row),
        quarterly_trend=[_to_stat_point(r) for r in trend_rows],
    )
