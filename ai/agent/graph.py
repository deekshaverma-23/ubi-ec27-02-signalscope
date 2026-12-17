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
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.agent.tools import build_agent_tools
from ai.rag.qa_chain import get_local_llm
from backend.app.core.config import settings
from backend.app.db.models import AuditLog, DrugEventStat, Signal, SignalAssessment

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

Never attempt to approve or escalate the signal yourself; only save a draft for human physician review.
"""


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    step_count: int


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
                    t_args = call["args"]
                    t_id = call["id"]
                    if t_name in tool_map:
                        try:
                            res = tool_map[t_name].invoke(t_args)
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

    # Guarantee all 3 evidence tools ran even if a small local model stopped early
    executed_tools = {step["tool"] for step in trace_log}
    if "get_statistics" not in executed_tools:
        tool_map["get_statistics"].invoke({"drug": signal.generic_drug_name, "event": signal.meddra_pt})
    if "get_case_breakdown" not in executed_tools:
        tool_map["get_case_breakdown"].invoke({"drug": signal.generic_drug_name, "event": signal.meddra_pt})
    if "search_label" not in executed_tools:
        tool_map["search_label"].invoke({"drug": signal.generic_drug_name, "query": signal.meddra_pt})

    # Extract gathered evidence from trace_log
    stats_data: dict[str, Any] = {}
    breakdown_data: dict[str, Any] = {}
    citations_data: list[dict[str, Any]] = []
    draft_step: dict[str, Any] | None = None

    for step in trace_log:
        if step["tool"] == "get_statistics" and isinstance(step.get("output"), dict):
            stats_data = step["output"]
        elif step["tool"] == "get_case_breakdown" and isinstance(step.get("output"), dict):
            breakdown_data = step["output"]
        elif step["tool"] == "search_label" and isinstance(step.get("output"), dict):
            citations_data = step["output"].get("citations", [])
        elif step["tool"] == "save_assessment_draft" and isinstance(step.get("input"), dict):
            draft_step = step["input"]

    # Determine listedness and recommendation deterministically if save_assessment_draft wasn't called by LLM
    exact_match = any(
        signal.meddra_pt.lower() in c.get("content", "").lower() for c in citations_data
    )
    if draft_step:
        listedness = draft_step["listedness_status"]
        recommendation = draft_step["recommendation"]
        rationale = draft_step["rationale"]
    else:
        listedness = "Listed" if exact_match else ("Partially Listed" if citations_data else "Unlisted")
        prr_val = stats_data.get("prr", signal.latest_prr)
        ror_val = stats_data.get("ror", signal.latest_ror)
        cases_val = stats_data.get("contingency_table", {}).get("a", signal.case_count)
        serious_val = breakdown_data.get("serious_count", 0)
        death_val = breakdown_data.get("death_count", 0)

        if listedness == "Unlisted" and prr_val >= 2.0 and cases_val >= 3:
            recommendation = "Recommend Escalation"
        elif death_val > 0 or (prr_val >= 5.0 and serious_val >= 5):
            recommendation = "Recommend Escalation"
        else:
            recommendation = "Continue Monitoring"

        citation_str = (
            ", ".join(f"{c['section_name']} (Set ID: {c['set_id']}, chunk {c['chunk_index']})" for c in citations_data[:2])
            if citations_data
            else "No matching warning or adverse reaction text found in ingested SPL label."
        )
        rationale = (
            f"Disproportionality analysis for {signal.generic_drug_name} and '{signal.meddra_pt}' shows "
            f"PRR = {prr_val} (95% CI: {stats_data.get('prr_95_ci')}) and ROR = {ror_val} across {cases_val} cases "
            f"({serious_val} serious, {death_val} fatal). Label verification status: {listedness}. "
            f"Evidence: {citation_str}. Note: FAERS spontaneous reports indicate statistical disproportionality "
            f"and require physician clinical review before regulatory escalation."
        )
        tool_map["save_assessment_draft"].invoke(
            {
                "listedness_status": listedness,
                "recommendation": recommendation,
                "rationale": rationale,
                "citations_summary": citation_str,
            }
        )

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