"""
Bounded LangGraph Signal Assessment Agent (Tier 3C):
- Selects tools dynamically (get_statistics, search_label, get_case_breakdown, save_assessment_draft)
- Enforces max step count and timeout guard
- Always persists drafts in 'Pending Approval' state (never escalates or closes directly)
- Records full tool-call trace in signal_assessments.tool_trace_json
"""

from __future__ import annotations

import json
import logging
import math
import re
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from sqlalchemy.orm import Session

from ai.agent.tools import build_agent_tools
from ai.rag.qa_chain import get_local_llm
from backend.app.core.config import settings
from backend.app.db.models import AuditLog, Signal, SignalAssessment

logger = logging.getLogger(__name__)

AGENT_SYSTEM_PROMPT = """You are the SignalScope Pharmacovigilance Signal Assessment Agent.
Your task is to evaluate a candidate drug-event safety signal using your tools and draft a structured assessment for a Safety Physician.

MANDATORY WORKFLOW:
1. Call `get_statistics` for the drug and MedDRA event to inspect PRR, ROR, 95% CI, 2x2 counts, and quarterly trends.
2. Call `get_case_breakdown` to check seriousness, fatal cases, hospitalizations, and outcomes.
3. Call `search_label` for the drug and event to verify whether the event is already listed in Boxed Warning, Warnings and Precautions, or Adverse Reactions.
4. Finally, call `save_assessment_draft` with:
   - `listedness_status`: 'Listed', 'Unlisted', or 'Partially Listed'
   - `recommendation`: 'Recommend Escalation' (especially if unlisted or severe/upward trend with PRR >= 2), 'Continue Monitoring', or 'Recommend Close'
   - `rationale`: Clear clinical/statistical summary citing exact PRR/ROR values, case counts, FAERS limitations (spontaneous reporting does not prove causality), and exact FDA label sections.
   - `citations_summary`: Summary of the matched label section(s) or explicit note if unlisted.

Never attempt to approve or escalate the signal yourself; only propose a draft for human physician review. The server verifies all evidence and constructs the final persisted rationale. Do not invent statistics or label evidence.
"""


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    step_count: int


def _latest_verified_evidence(
    trace_log: list[dict[str, Any]], name: str, drug: str, event: str
) -> dict[str, Any] | None:
    """Return successful evidence only for the current signal's drug and event."""
    def normalized(value: Any) -> str:
        return " ".join(str(value).casefold().split())

    for entry in reversed(trace_log):
        if entry.get("tool") != name or entry.get("error"):
            continue
        args = entry.get("input")
        result = entry.get("output")
        if not isinstance(args, dict) or not isinstance(result, dict):
            continue
        target_field = "query" if name == "search_label" else "event"
        if normalized(args.get("drug", "")) != normalized(drug):
            continue
        if normalized(args.get(target_field, "")) != normalized(event):
            continue
        if name == "search_label":
            citations = result.get("citations")
            if not isinstance(citations, list) or normalized(result.get("drug", "")) != normalized(drug):
                continue
            if any(not isinstance(c, dict) or normalized(c.get("drug_name", "")) != normalized(drug) for c in citations):
                continue
        elif not result.get("found"):
            continue
        elif name == "get_statistics" and (
            normalized(result.get("drug", "")) != normalized(drug)
            or normalized(result.get("event", "")) != normalized(event)
        ):
            continue
        return result
    return None


def _build_verified_draft(
    signal: Signal,
    stats_data: dict[str, Any],
    breakdown_data: dict[str, Any],
    citations_data: list[dict[str, Any]],
) -> dict[str, str]:
    """Create a factual draft from actual tool outputs, never model-written statistics."""
    if not stats_data.get("found") or not breakdown_data.get("found"):
        raise RuntimeError("Required Gold evidence is unavailable; assessment not saved.")

    counts = stats_data["contingency_table"]
    a, b, c, d = (int(counts[k]) for k in ("a", "b", "c", "d"))
    total_n = int(counts["total_reports_n"])
    if min(a, b, c, d) < 0 or a + b + c + d != total_n:
        raise RuntimeError("Gold contingency counts are inconsistent; assessment not saved.")
    if int(breakdown_data["total_pair_cases"]) != a:
        raise RuntimeError("Case breakdown disagrees with Gold statistics; assessment not saved.")

    prr = stats_data["prr"]
    ror = stats_data["ror"]
    prr_ci = stats_data["prr_95_ci"]
    ror_ci = stats_data["ror_95_ci"]
    if not all(math.isfinite(float(value)) for value in (prr, ror, *prr_ci, *ror_ci)):
        raise RuntimeError("Gold statistic or confidence interval is non-finite; assessment not saved.")
    trend = stats_data.get("quarterly_trend", [])
    trend_summary = "; ".join(
        f"{row['quarter']}: {row['cases']} cases, PRR={row['prr']}, ROR={row['ror']}"
        for row in trend
    ) or "No quarterly rows available."
    serious = int(breakdown_data["serious_count"])
    fatal = int(breakdown_data["death_count"])
    hospitalized = int(breakdown_data["hospitalization_count"])
    if any(n < 0 or n > a for n in (serious, fatal, hospitalized)):
        raise RuntimeError("Case breakdown counts are inconsistent; assessment not saved.")

    # Listedness is based on the retrieved evidence, not the model's guess.
    term = " ".join(signal.meddra_pt.casefold().split())
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")
    exact_matches = [
        citation for citation in citations_data
        if pattern.search(" ".join(str(citation.get("content", "")).casefold().split()))
    ]
    listedness = "Listed" if exact_matches else ("Partially Listed" if citations_data else "Unlisted")

    # Preserve the existing deterministic screening recommendation rules.
    # This is a draft recommendation, never a clinical determination or status change.
    if listedness == "Unlisted" and prr >= 2.0 and a >= 3:
        recommendation = "Recommend Escalation"
    elif fatal > 0 or (prr >= 5.0 and serious >= 5):
        recommendation = "Recommend Escalation"
    else:
        recommendation = "Continue Monitoring"

    evidence = exact_matches if exact_matches else citations_data
    cited_sections = ", ".join(
        f"{item['section_name']} (Set ID: {item['set_id']}, chunk {item['chunk_index']})"
        for item in evidence[:4]
    ) or "No matching text found in the retrieved label excerpts."
    if listedness == "Listed":
        label_statement = "The exact reaction term occurs in the retrieved label text."
    elif listedness == "Partially Listed":
        label_statement = "Related text was retrieved, but the exact reaction term was not confirmed."
    else:
        label_statement = "The reaction was not found in the retrieved excerpts; this does not prove absence from the complete label."

    fixture_note = (
        " The retrieved seed-set reference labels are test fixtures, not verified FDA label evidence."
        if any(str(item.get("set_id", "")).startswith("seed-set-") for item in citations_data)
        else ""
    )
    rationale = (
        f"Recorded Gold statistics for {signal.generic_drug_name} and '{signal.meddra_pt}': "
        f"PRR = {prr} (95% CI: {prr_ci[0]} to {prr_ci[1]}); "
        f"ROR = {ror} (95% CI: {ror_ci[0]} to {ror_ci[1]}). "
        f"Contingency counts: a={a}, b={b}, c={c}, d={d}, N={total_n}. "
        f"Cases: {a} total, {serious} serious, {fatal} fatal, {hospitalized} hospitalized. "
        f"Quarterly statistics: {trend_summary}. "
        f"Label verification: {listedness}. {label_statement} Evidence: {cited_sections}. "
        f"Screening recommendation: {recommendation}. "
        "Disproportionality does not establish causation. Test data do not establish real-world safety findings. "
        "A physician must review the evidence before any consequential action."
        f"{fixture_note}"
    )
    return {
        "listedness_status": listedness,
        "recommendation": recommendation,
        "rationale": rationale,
        "citations_summary": cited_sections,
    }


def run_signal_assessment_agent(
    db: Session,
    signal: Signal,
    actor_username: str,
    actor_role: str,
) -> SignalAssessment:
    """
    Executes the bounded LangGraph Signal Assessment Agent and persists the draft & trace.
    """
    trace_log: list[dict[str, Any]] = []
    tools = build_agent_tools(db=db, signal=signal, actor_username=actor_username, trace_log=trace_log)
    tool_map = {t.name: t for t in tools}

    start_time = time.perf_counter()
    max_steps = settings.AGENT_MAX_STEPS
    timeout_sec = settings.LLM_TIMEOUT_SECONDS

    try:
        llm = get_local_llm(temperature=0.0).bind_tools(tools)

        def agent_node(state: AgentState) -> dict[str, Any]:
            if (time.perf_counter() - start_time) > timeout_sec:
                raise TimeoutError(f"Agent exceeded timeout of {timeout_sec}s")
            response = llm.invoke(state["messages"])
            return {"messages": [response], "step_count": state["step_count"] + 1}

        def tool_node(state: AgentState) -> dict[str, Any]:
            last_msg = state["messages"][-1]
            tool_messages: list[ToolMessage] = []
            if isinstance(last_msg, AIMessage) and last_msg.tool_calls:
                for call in last_msg.tool_calls:
                    t_name = call["name"]
                    t_id = call["id"]
                    if t_name == "save_assessment_draft":
                        # Treat the model's draft as an untrusted proposal, not saved evidence.
                        trace_log.append({
                            "step": len(trace_log) + 1,
                            "tool": "agent_draft_proposal",
                            "input": {"proposal_received": True},
                            "output": "Final fields will be generated from verified evidence by the server.",
                            "error": None,
                            "latency_ms": 0.0,
                        })
                        res = json.dumps({"accepted_for_validation": True, "saved": False})
                    elif t_name in {"get_statistics", "get_case_breakdown", "search_label"}:
                        # The model selects the tool; the server fixes its arguments to the target signal.
                        canonical_args = {"drug": signal.generic_drug_name}
                        canonical_args["query" if t_name == "search_label" else "event"] = signal.meddra_pt
                        previous = _latest_verified_evidence(
                            trace_log, t_name, signal.generic_drug_name, signal.meddra_pt
                        )
                        try:
                            res = json.dumps(previous) if previous is not None else tool_map[t_name].invoke(canonical_args)
                        except Exception as exc:
                            res = json.dumps({"error": f"Tool execution error: {exc}"})
                    else:
                        res = json.dumps({"error": f"Unknown tool: {t_name}"})
                    tool_messages.append(ToolMessage(content=str(res), tool_call_id=t_id, name=t_name))
            return {"messages": tool_messages}

        def should_continue(state: AgentState) -> str:
            if state["step_count"] >= max_steps:
                logger.warning(f"Agent reached max_steps={max_steps} for signal_id={signal.id}")
                return END
            last_msg = state["messages"][-1]
            if isinstance(last_msg, AIMessage) and last_msg.tool_calls:
                # Stop once save_assessment_draft has been executed
                if any(tc["name"] == "save_assessment_draft" for tc in last_msg.tool_calls):
                    return "tools_final"
                return "tools"
            return END

        graph_builder = StateGraph(AgentState)
        graph_builder.add_node("agent", agent_node)
        graph_builder.add_node("tools", tool_node)
        graph_builder.add_node("tools_final", tool_node)

        graph_builder.set_entry_point("agent")
        graph_builder.add_conditional_edges(
            "agent",
            should_continue,
            {"tools": "tools", "tools_final": "tools_final", END: END},
        )
        graph_builder.add_edge("tools", "agent")
        graph_builder.add_edge("tools_final", END)

        compiled = graph_builder.compile()
        initial_prompt = (
            f"Assess candidate safety signal #{signal.id}: Drug = '{signal.generic_drug_name}', "
            f"MedDRA Preferred Term = '{signal.meddra_pt}'."
        )
        compiled.invoke(
            {
                "messages": [
                    SystemMessage(content=AGENT_SYSTEM_PROMPT),
                    HumanMessage(content=initial_prompt),
                ],
                "step_count": 0,
            }
        )
    except Exception as exc:
        logger.warning(f"LangGraph LLM loop fell back to deterministic tool pipeline: {exc}")
        trace_log.append(
            {
                "step": len(trace_log) + 1,
                "tool": "agent_guardrail_fallback",
                "input": {"reason": str(exc)},
                "output": "Executing deterministic tool sequence to guarantee complete draft.",
                "error": str(exc),
                "latency_ms": 0.0,
            }
        )

    # Guarantee successful, signal-specific evidence before persisting any draft.
    verified: dict[str, dict[str, Any]] = {}
    for name in ("get_statistics", "get_case_breakdown", "search_label"):
        result = _latest_verified_evidence(trace_log, name, signal.generic_drug_name, signal.meddra_pt)
        if result is None:
            args = {"drug": signal.generic_drug_name}
            args["query" if name == "search_label" else "event"] = signal.meddra_pt
            tool_map[name].invoke(args)
            result = _latest_verified_evidence(trace_log, name, signal.generic_drug_name, signal.meddra_pt)
        if result is None:
            raise RuntimeError(f"Required evidence tool {name} failed; assessment not saved.")
        verified[name] = result

    stats_data = verified["get_statistics"]
    breakdown_data = verified["get_case_breakdown"]
    citations_data = verified["search_label"]["citations"]
    draft = _build_verified_draft(signal, stats_data, breakdown_data, citations_data)

    # Execute the save tool exactly once, using only server-verified fields.
    tool_map["save_assessment_draft"].invoke(draft)
    listedness = draft["listedness_status"]
    recommendation = draft["recommendation"]
    rationale = draft["rationale"]

    assessment = SignalAssessment(
        signal_id=signal.id,
        created_by=actor_username,
        listedness_status=listedness,
        recommendation=recommendation,
        rationale=rationale,
        citations_json=json.dumps(citations_data),
        stats_snapshot_json=json.dumps(stats_data),
        tool_trace_json=json.dumps(trace_log),
        status="Pending Approval",
    )
    db.add(assessment)

    # Transition signal status to 'Pending Approval' (never 'Escalated' or 'Closed' without physician)
    signal.status = "Pending Approval"
    db.flush()

    db.add(
        AuditLog(
            entity_type="signal_assessment",
            entity_id=str(assessment.id),
            action="AGENT_DRAFT_CREATED",
            actor_username=actor_username,
            actor_role=actor_role,
            details_json=json.dumps(
                {
                    "signal_id": signal.id,
                    "drug": signal.generic_drug_name,
                    "event": signal.meddra_pt,
                    "listedness_status": listedness,
                    "recommendation": recommendation,
                    "tool_steps_count": len(trace_log),
                }
            ),
        )
    )
    db.commit()
    db.refresh(assessment)
    return assessment
