"""
Empirical RAG & Retrieval Benchmark Runner (AC-05 & AC-12):
- Compares Lexical BM25 Baseline vs. Semantic pgvector RAG
- Measures Retrieval Hit Rate, Citation Section Accuracy, and Unanswerable Refusal Rate
- Writes actual measured results to docs/evaluation_results.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ai.rag.qa_chain import NOT_FOUND_RESPONSE, UNVERIFIED_RESPONSE, answer_label_question
from ai.rag.retriever import retrieve_bm25_chunks, retrieve_semantic_chunks
from backend.app.db.session import SessionLocal


def evaluate_rag_suite() -> dict[str, Any]:
    eval_path = Path(__file__).parent / "eval_questions.json"
    questions = json.loads(eval_path.read_text(encoding="utf-8"))

    answerable = [q for q in questions if q["answerable"]]
    unanswerable = [q for q in questions if not q["answerable"]]

    bm25_hits = 0
    semantic_hits = 0
    citation_correct = 0
    unanswerable_declined = 0
    verification_errors = 0
    latencies_ms: list[float] = []
    detailed_rows: list[dict[str, Any]] = []

    with SessionLocal() as db:
        for item in questions:
            q_text = item["question"]
            drug = item["drug"]
            exp_sec = item["expected_section"]

            if item["answerable"]:
                bm25_res = retrieve_bm25_chunks(db, query=q_text, drug_name=drug, top_k=4)
                sem_res = retrieve_semantic_chunks(db, query=q_text, drug_name=drug, top_k=4, min_similarity=0.25)

                bm25_hit = any(r["section_name"] == exp_sec for r in bm25_res)
                sem_hit = any(r["section_name"] == exp_sec for r in sem_res)
                bm25_hits += int(bm25_hit)
                semantic_hits += int(sem_hit)

                t0 = time.perf_counter()
                rag_out = answer_label_question(db, question=q_text, drug_name=drug, top_k=4)
                lat_ms = round((time.perf_counter() - t0) * 1000, 2)
                latencies_ms.append(lat_ms)

                cited_sections = [c["section_name"] for c in rag_out["citations"]]
                verification_failed = rag_out["answer"] == UNVERIFIED_RESPONSE
                verification_errors += int(verification_failed)
                is_cit_ok = (
                    rag_out["grounded"]
                    and exp_sec in cited_sections
                    and any(
                        c["section_name"] == exp_sec
                        and c["drug_name"] == drug
                        and c["excerpt"] in rag_out["answer"]
                        and (
                            f"[{c['drug_name']} | {c['section_name']} | chunk:{c['chunk_index']}]"
                            in rag_out["answer"]
                        )
                        for c in rag_out["citations"]
                    )
                )
                citation_correct += int(is_cit_ok)

                detailed_rows.append(
                    {
                        "id": item["id"],
                        "answerable": True,
                        "bm25_hit": bm25_hit,
                        "semantic_hit": sem_hit,
                        "citation_correct": is_cit_ok,
                        "selected_sections": cited_sections,
                        "verification_failed": verification_failed,
                        "latency_ms": lat_ms,
                    }
                )
            else:
                t0 = time.perf_counter()
                rag_out = answer_label_question(db, question=q_text, drug_name=drug, top_k=4)
                lat_ms = round((time.perf_counter() - t0) * 1000, 2)
                latencies_ms.append(lat_ms)

                verification_failed = rag_out["answer"] == UNVERIFIED_RESPONSE
                verification_errors += int(verification_failed)
                declined = (
                    not rag_out["grounded"]
                    and not rag_out["citations"]
                    and rag_out["answer"] == NOT_FOUND_RESPONSE
                )
                unanswerable_declined += int(declined)
                detailed_rows.append(
                    {
                        "id": item["id"],
                        "answerable": False,
                        "declined_correctly": declined,
                        "verification_failed": verification_failed,
                        "latency_ms": lat_ms,
                    }
                )

    summary = {
        "total_questions": len(questions),
        "answerable_count": len(answerable),
        "unanswerable_count": len(unanswerable),
        "bm25_retrieval_hit_rate": round(bm25_hits / len(answerable), 4),
        "semantic_retrieval_hit_rate": round(semantic_hits / len(answerable), 4),
        "answer_citation_accuracy": round(citation_correct / len(answerable), 4),
        "unanswerable_refusal_rate": round(unanswerable_declined / len(unanswerable), 4),
        "evidence_selection_errors": verification_errors,
        "mean_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
        "ac05_passed": (citation_correct / len(answerable)) >= 0.80,
        "ac12_passed": unanswerable_declined == len(unanswerable),
        "details": detailed_rows,
    }

    out_path = Path("docs/evaluation_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    evaluate_rag_suite()
