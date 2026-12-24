"""
Signal Assessment Agent Tools:
1. get_statistics(drug, event) -> Queries Gold drug_event_stats table
2. search_label(drug, query) -> Semantic retrieval over FDA SPL label sections
3. get_case_breakdown(drug, event) -> Seriousness, death, hospitalization & outcome counts
4. save_assessment_draft(...) -> Persists a 'Pending Approval' draft (never escalates/closes)
"""

from __future__ import annotations

import json
import time
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.rag.retriever import retrieve_semantic_chunks
from backend.app.db.models import AuditLog, DrugEventStat, Signal, SignalAssessment


def build_agent_tools(
    db: Session,
    signal: Signal,
    actor_username: str,
    trace_log: list[dict[str, Any]],
) -> list[Any]:
    """
    Binds request-scoped DB session, target signal, and audit trace collector to agent tools.
    """

    def _record_step(tool_name: str, tool_input: dict[str, Any], tool_output: Any, start_t: float, error: str | None = None) -> None:
        trace_log.append(
            {
                "step": len(trace_log) + 1,
                "tool": tool_name,
                "input": tool_input,
                "output": tool_output,
                "error": error,
                "latency_ms": round((time.perf_counter() - start_t) * 1000, 2),
            }
        )

    @tool
    def get_statistics(drug: str, event: str) -> str:
        """Fetch deterministic disproportionality statistics (a, b, c, d, PRR, ROR, 95% CI, and quarterly trend) from Gold."""
        t0 = time.perf_counter()
        d_norm = drug.strip().lower()
        e_norm = event.strip()
        try:
            rows = db.scalars(
                select(DrugEventStat)
                .where(
                    DrugEventStat.generic_drug_name == d_norm,
                    DrugEventStat.meddra_pt.ilike(e_norm),
                )
                .order_by(DrugEventStat.quarter.asc())
            ).all()

            if not rows:
                out = {"found": False, "message": f"No Gold statistics found for {d_norm} + {e_norm}."}
                _record_step("get_statistics", {"drug": d_norm, "event": e_norm}, out, t0)
                return json.dumps(out)

            cumulative = next((r for r in rows if r.quarter == "ALL"), rows[-1])
            quarterly_trend = [
                {"quarter": r.quarter, "cases": r.a_count, "prr": r.prr, "ror": r.ror}
                for r in rows
                if r.quarter != "ALL"
            ]
            out = {
                "found": True,
                "drug": cumulative.generic_drug_name,
                "event": cumulative.meddra_pt,
                "contingency_table": {
                    "a": cumulative.a_count,
                    "b": cumulative.b_count,
                    "c": cumulative.c_count,
                    "d": cumulative.d_count,
                    "total_reports_n": cumulative.total_reports_n,
                },
                "prr": cumulative.prr,
                "prr_95_ci": [cumulative.prr_ci_lower, cumulative.prr_ci_upper],
                "ror": cumulative.ror,
                "ror_95_ci": [cumulative.ror_ci_lower, cumulative.ror_ci_upper],
                "is_candidate_signal": cumulative.is_candidate_signal,
                "quarterly_trend": quarterly_trend,
            }
            _record_step("get_statistics", {"drug": d_norm, "event": e_norm}, out, t0)
            return json.dumps(out)
        except Exception as exc:
            err = f"get_statistics error: {exc}"
            _record_step("get_statistics", {"drug": d_norm, "event": e_norm}, None, t0, error=err)
            return json.dumps({"error": err})

    @tool
    def search_label(drug: str, query: str) -> str:
        """Search FDA SPL drug label sections (boxed_warning, warnings_and_precautions, adverse_reactions) for listedness evidence."""
        t0 = time.perf_counter()
        d_norm = drug.strip().lower()
        try:
            chunks = retrieve_semantic_chunks(
                db=db,
                query=query,
                drug_name=d_norm,
                top_k=4,
                min_similarity=0.20,
            )
            out = {
                "drug": d_norm,
                "query": query,
                "matches_count": len(chunks),
                "citations": [
                    {
                        "chunk_id": c["chunk_id"],
                        "drug_name": c["drug_name"],
                        "set_id": c["set_id"],
                        "section_name": c["section_name"],
                        "chunk_index": c["chunk_index"],
                        "score": c["score"],
                        "content": c["content"],
                    }
                    for c in chunks
                ],
            }
            _record_step("search_label", {"drug": d_norm, "query": query}, out, t0)
            return json.dumps(out)
        except Exception as exc:
            err = f"search_label error: {exc}"
            _record_step("search_label", {"drug": d_norm, "query": query}, None, t0, error=err)
            return json.dumps({"error": err})

    @tool
    def get_case_breakdown(drug: str, event: str) -> str:
        """Retrieve seriousness (serious, fatal, hospitalization) and reaction outcome counts for the drug-event pair."""
        t0 = time.perf_counter()
        d_norm = drug.strip().lower()
        e_norm = event.strip()
        try:
            stat = db.scalar(
                select(DrugEventStat).where(
                    DrugEventStat.generic_drug_name == d_norm,
                    DrugEventStat.meddra_pt.ilike(e_norm),
                    DrugEventStat.quarter == "ALL",
                )
            )
            if not stat:
                out = {"found": False, "message": "No case breakdown available."}
                _record_step("get_case_breakdown", {"drug": d_norm, "event": e_norm}, out, t0)
                return json.dumps(out)

            out = {
                "found": True,
                "total_pair_cases": stat.a_count,
                "serious_count": stat.serious_count,
                "death_count": stat.death_count,
                "hospitalization_count": stat.hospitalization_count,
                "outcomes": json.loads(stat.outcome_breakdown_json),
            }
            _record_step("get_case_breakdown", {"drug": d_norm, "event": e_norm}, out, t0)
            return json.dumps(out)
        except Exception as exc:
            err = f"get_case_breakdown error: {exc}"
            _record_step("get_case_breakdown", {"drug": d_norm, "event": e_norm}, None, t0, error=err)
            return json.dumps({"error": err})

    @tool
    def save_assessment_draft(
        listedness_status: str,
        recommendation: str,
        rationale: str,
        citations_summary: str,
    ) -> str:
        """
        Save the structured signal assessment as a 'Pending Approval' draft for physician review.
        listedness_status must be one of: 'Listed', 'Unlisted', 'Partially Listed'.
        recommendation must be one of: 'Recommend Escalation', 'Recommend Close', 'Continue Monitoring'.
        """
        t0 = time.perf_counter()
        valid_listedness = {"Listed", "Unlisted", "Partially Listed"}
        norm_listedness = listedness_status if listedness_status in valid_listedness else "Unlisted"

        valid_recs = {"Recommend Escalation", "Recommend Close", "Continue Monitoring"}
        norm_rec = recommendation if recommendation in valid_recs else "Continue Monitoring"

        # Gather deterministic stats snapshot & citations directly from prior tool steps for audit integrity
        stats_snapshot: dict[str, Any] = {}
        collected_citations: list[dict[str, Any]] = []
        for entry in trace_log:
            if entry["tool"] == "get_statistics" and isinstance(entry.get("output"), dict):
                stats_snapshot = entry["output"]
            elif entry["tool"] == "search_label" and isinstance(entry.get("output"), dict):
                collected_citations.extend(entry["output"].get("citations", []))

        draft_payload = {
            "signal_id": signal.id,
            "listedness_status": norm_listedness,
            "recommendation": norm_rec,
            "rationale": rationale,
            "citations_summary": citations_summary,
            "citations": collected_citations,
            "stats_snapshot": stats_snapshot,
        }
        _record_step(
            "save_assessment_draft",
            {
                "listedness_status": norm_listedness,
                "recommendation": norm_rec,
                "rationale": rationale[:200],
            },
            {"draft_prepared": True, "citations_attached": len(collected_citations)},
            t0,
        )
        return json.dumps(draft_payload)

    return [get_statistics, search_label, get_case_breakdown, save_assessment_draft]