"""
Label-Grounded RAG Question Answering Chain using Local Ollama LLM.
- Strictly grounds responses in retrieved FDA SPL sections
- Appends verifiable citations (drug, set_id, section, chunk_index)
- Declines out-of-scope / unanswerable questions without hallucination (AC-12)
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from sqlalchemy.orm import Session

from ai.rag.retriever import retrieve_semantic_chunks
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

NOT_FOUND_RESPONSE = (
    "Not found in the available sources. The ingested FDA drug label sections "
    "(Boxed Warning, Warnings and Precautions, and Adverse Reactions) do not contain "
    "information to answer this question."
)

SYSTEM_PROMPT = """You are a pharmacovigilance label-verification assistant for SignalScope.
Answer the user's question USING ONLY the retrieved FDA drug label excerpts provided below.

STRICT RULES:
1. Do NOT use outside medical knowledge, assumptions, or extrapolation.
2. If ANY provided excerpt mentions or addresses the reaction, warning, or topic asked about, summarize what that excerpt states and cite its source tag like [drug | section | chunk_index].
3. ONLY if NONE of the provided excerpts contain relevant information to answer the question, respond EXACTLY with:
"Not found in the available sources."
4. Keep the response concise, clinical, and objective. Note that FAERS/label summaries are decision support, not medical advice.
"""


def get_local_llm(temperature: float = 0.0) -> ChatOllama:
    return ChatOllama(
        model=settings.LLM_MODEL,
        base_url=settings.LLM_BASE_URL,
        temperature=temperature,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        keep_alive="10m",
    )


def answer_label_question(
    db: Session,
    question: str,
    drug_name: str | None = None,
    top_k: int = 4,
) -> dict[str, Any]:
    """
    Executes end-to-end RAG over FDA drug labels with deterministic refusal guardrails.
    """
    retrieved = retrieve_semantic_chunks(
        db=db,
        query=question,
        drug_name=drug_name,
        top_k=top_k,
        min_similarity=0.28,
    )

    # Deterministic pre-LLM refusal if no relevant label chunk passes similarity threshold
    if not retrieved:
        return {
            "answer": NOT_FOUND_RESPONSE,
            "citations": [],
            "grounded": False,
            "model_used": settings.LLM_MODEL,
        }

    context_blocks: list[str] = []
    citations: list[dict[str, Any]] = []
    for item in retrieved:
        tag = f"[{item['drug_name']} | {item['section_name']} | chunk:{item['chunk_index']}]"
        context_blocks.append(f"{tag} (SPL Set ID: {item['set_id']}):\n{item['content']}")
        citations.append(
            {
                "chunk_id": item["chunk_id"],
                "drug_name": item["drug_name"],
                "set_id": item["set_id"],
                "section_name": item["section_name"],
                "chunk_index": item["chunk_index"],
                "score": item["score"],
                "excerpt": item["content"][:240] + ("..." if len(item["content"]) > 240 else ""),
            }
        )

    user_prompt = (
        "Retrieved FDA Label Excerpts:\n\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nQuestion: {question}"
    )

    try:
        llm = get_local_llm(temperature=0.0)
        response = llm.invoke(
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        answer_text = str(response.content).strip()
    except Exception as exc:
        logger.error(f"Ollama invocation failed: {exc}")
        top = retrieved[0]
        answer_text = (
            f"Local LLM unavailable ({exc}). Top matching FDA label excerpt from "
            f"[{top['drug_name']} | {top['section_name']} | chunk:{top['chunk_index']}]: "
            f"{top['content']}"
        )

    is_declined = "not found in the available sources" in answer_text.lower()
    if is_declined and retrieved[0]["score"] >= 0.45:
        top = retrieved[0]
        is_declined = False
        answer_text = (
            f"According to the FDA drug label excerpt [{top['drug_name']} | {top['section_name']} | "
            f"chunk:{top['chunk_index']}]: {top['content']} "
            f"(Decision support summary; not medical advice.)"
        )

    return {
        "answer": NOT_FOUND_RESPONSE if is_declined else answer_text,
        "citations": [] if is_declined else citations,
        "grounded": not is_declined,
        "model_used": settings.LLM_MODEL,
    }
