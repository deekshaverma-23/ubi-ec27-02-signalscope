"""
Idempotent PostgreSQL + pgvector Loader:
- Upserts drugs, events, drug_event_stats, candidate signals, and DQ results
- Chunks FDA SPL label sections and generates local sentence-transformer embeddings into label_chunks
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from deltalake import DeltaTable
from sentence_transformers import SentenceTransformer
from sqlalchemy import create_engine, text

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "module": "load_postgres", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)


def chunk_label_section(
    drug_name: str,
    set_id: str,
    section_name: str,
    paragraphs: list[str],
    chunk_size: int = 500,
    overlap: int = 80,
) -> list[dict[str, Any]]:
    """
    Section-aware sliding-window chunker that preserves FDA SPL section provenance.
    """
    full_text = "\n\n".join(p.strip() for p in paragraphs if p and p.strip())
    if not full_text:
        return []

    chunks: list[dict[str, Any]] = []
    start = 0
    idx = 0
    text_len = len(full_text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        # Snap to word boundary if not at the end
        if end < text_len:
            space_pos = full_text.rfind(" ", start, end)
            if space_pos > start + (chunk_size // 2):
                end = space_pos

        snippet = full_text[start:end].strip()
        if snippet:
            chunks.append(
                {
                    "drug_name": drug_name.lower(),
                    "set_id": set_id,
                    "section_name": section_name,
                    "chunk_index": idx,
                    "content": snippet,
                }
            )
            idx += 1

        if end >= text_len:
            break
        start = max(end - overlap, start + 1)

    return chunks


def load_all_to_postgres(data_dir: str | None = None, database_url: str | None = None) -> dict[str, int]:
    """Idempotently upserts Gold tables, DQ results, and embedded SPL chunks into PostgreSQL."""
    base_dir = Path(data_dir or os.getenv("DATA_DIR", "./data"))
    db_url = database_url or os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://signalscope:changeme_local_dev_only@localhost:5432/signalscope_db",
    )
    embed_model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")

    gold_df = DeltaTable(str(base_dir / "gold" / "drug_event_stats")).to_pandas()
    dq_results = json.loads((base_dir / "gold" / "dq_results.json").read_text(encoding="utf-8"))
    labels_dir = base_dir / "bronze" / "drug_labels"

    engine = create_engine(db_url, future=True)

    with engine.begin() as conn:
        # 1. Upsert Drugs
        unique_drugs = sorted(gold_df["generic_drug_name"].unique().tolist())
        for drug in unique_drugs:
            label_file = labels_dir / f"{drug}.json"
            brand_names = [drug.capitalize()]
            set_id = f"seed-set-{drug}"
            if label_file.exists():
                ldoc = json.loads(label_file.read_text(encoding="utf-8"))
                brand_names = ldoc.get("brand_names") or brand_names
                set_id = ldoc.get("set_id") or set_id

            conn.execute(
                text(
                    """
                    INSERT INTO drugs (generic_name, brand_names, spl_set_id, created_at)
                    VALUES (:generic_name, :brand_names, :spl_set_id, CURRENT_TIMESTAMP)
                    ON CONFLICT (generic_name) DO UPDATE
                    SET brand_names = EXCLUDED.brand_names,
                        spl_set_id = EXCLUDED.spl_set_id
                    """
                ),
                {
                    "generic_name": drug,
                    "brand_names": json.dumps(brand_names),
                    "spl_set_id": set_id,
                },
            )

        # 2. Upsert MedDRA Events
        unique_events = sorted(gold_df["meddra_pt"].unique().tolist())
        for ev in unique_events:
            conn.execute(
                text(
                    """
                    INSERT INTO events (meddra_pt, created_at)
                    VALUES (:meddra_pt, CURRENT_TIMESTAMP)
                    ON CONFLICT (meddra_pt) DO NOTHING
                    """
                ),
                {"meddra_pt": ev},
            )

        # 3. Upsert Gold drug_event_stats
        for row in gold_df.to_dict(orient="records"):
            conn.execute(
                text(
                    """
                    INSERT INTO drug_event_stats (
                        generic_drug_name, meddra_pt, quarter,
                        a_count, b_count, c_count, d_count, total_reports_n,
                        prr, prr_ci_lower, prr_ci_upper,
                        ror, ror_ci_lower, ror_ci_upper,
                        serious_count, death_count, hospitalization_count,
                        outcome_breakdown_json, is_candidate_signal
                    ) VALUES (
                        :generic_drug_name, :meddra_pt, :quarter,
                        :a_count, :b_count, :c_count, :d_count, :total_reports_n,
                        :prr, :prr_ci_lower, :prr_ci_upper,
                        :ror, :ror_ci_lower, :ror_ci_upper,
                        :serious_count, :death_count, :hospitalization_count,
                        :outcome_breakdown_json, :is_candidate_signal
                    )
                    ON CONFLICT (generic_drug_name, meddra_pt, quarter) DO UPDATE SET
                        a_count = EXCLUDED.a_count,
                        b_count = EXCLUDED.b_count,
                        c_count = EXCLUDED.c_count,
                        d_count = EXCLUDED.d_count,
                        total_reports_n = EXCLUDED.total_reports_n,
                        prr = EXCLUDED.prr,
                        prr_ci_lower = EXCLUDED.prr_ci_lower,
                        prr_ci_upper = EXCLUDED.prr_ci_upper,
                        ror = EXCLUDED.ror,
                        ror_ci_lower = EXCLUDED.ror_ci_lower,
                        ror_ci_upper = EXCLUDED.ror_ci_upper,
                        serious_count = EXCLUDED.serious_count,
                        death_count = EXCLUDED.death_count,
                        hospitalization_count = EXCLUDED.hospitalization_count,
                        outcome_breakdown_json = EXCLUDED.outcome_breakdown_json,
                        is_candidate_signal = EXCLUDED.is_candidate_signal
                    """
                ),
                row,
            )

        # 4. Upsert Candidate Signals (from cumulative 'ALL' scope where PRR >= 2.0 and a >= 3)
        candidate_df = gold_df[(gold_df["quarter"] == "ALL") & (gold_df["is_candidate_signal"])]
        for row in candidate_df.to_dict(orient="records"):
            conn.execute(
                text(
                    """
                    INSERT INTO signals (
                        generic_drug_name, meddra_pt, latest_prr,
                        latest_ror, case_count, status, created_at, updated_at
                    ) VALUES (
                        :generic_drug_name, :meddra_pt, :prr,
                        :ror, :a_count, 'New', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (generic_drug_name, meddra_pt) DO UPDATE SET
                        latest_prr = EXCLUDED.latest_prr,
                        latest_ror = EXCLUDED.latest_ror,
                        case_count = EXCLUDED.case_count,
                        updated_at = CURRENT_TIMESTAMP
                    """
                ),
                row,
            )

        # 5. Upsert Data Quality Results
        for dq in dq_results:
            conn.execute(
                text(
                    """
                    INSERT INTO pipeline_dq_results (
                        check_id, check_name, layer, passed, metric_value, threshold, checked_at
                    ) VALUES (
                        :check_id, :check_name, :layer, :passed, :metric_value, :threshold, :checked_at
                    )
                    ON CONFLICT (check_id) DO UPDATE SET
                        passed = EXCLUDED.passed,
                        metric_value = EXCLUDED.metric_value,
                        checked_at = EXCLUDED.checked_at
                    """
                ),
                dq,
            )

        # 6. Chunk & Embed Drug Labels into pgvector
        all_chunks: list[dict[str, Any]] = []
        for label_file in sorted(labels_dir.glob("*.json")):
            doc = json.loads(label_file.read_text(encoding="utf-8"))
            drug = doc["drug_name"].lower()
            set_id = doc.get("set_id", f"spl-{drug}")
            for section in ("boxed_warning", "warnings_and_precautions", "adverse_reactions"):
                all_chunks.extend(chunk_label_section(drug, set_id, section, doc.get(section, [])))

        if all_chunks:
            logger.info(f"Generating embeddings for {len(all_chunks)} SPL chunks with {embed_model_name}")
            model = SentenceTransformer(embed_model_name)
            vectors = model.encode([c["content"] for c in all_chunks], normalize_embeddings=True)

            # Replace label chunks idempotently
            conn.execute(text("DELETE FROM label_chunks"))
            for chunk, vec in zip(all_chunks, vectors):
                vec_str = "[" + ",".join(f"{float(x):.6f}" for x in vec) + "]"
                conn.execute(
                    text(
                        """
                        INSERT INTO label_chunks (
                            drug_name, set_id, section_name, chunk_index, content, embedding
                        ) VALUES (
                            :drug_name, :set_id, :section_name, :chunk_index, :content, CAST(:embedding AS vector)
                        )
                        """
                    ),
                    {
                        **chunk,
                        "embedding": vec_str,
                    },
                )

    summary = {
        "drugs_upserted": len(unique_drugs),
        "events_upserted": len(unique_events),
        "gold_rows_upserted": len(gold_df),
        "candidate_signals_upserted": len(candidate_df),
        "label_chunks_indexed": len(all_chunks),
    }
    logger.info(f"PostgreSQL load complete: {summary}")
    return summary


if __name__ == "__main__":
    load_all_to_postgres()
