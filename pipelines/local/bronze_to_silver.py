"""
Silver Layer Transformation:
- Deduplicates reports by (safetyreportid, latest safetyreportversion)
- Normalizes generic drug names and MedDRA preferred terms
- Explodes report-drug-reaction rows with seriousness & outcome flags
- Writes idempotently to a local Delta table using delta-rs
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

import pandas as pd
from deltalake import write_deltalake

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "module": "bronze_to_silver", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)

OUTCOME_LABELS: dict[str, str] = {
    "1": "Recovered/Resolved",
    "2": "Recovering/Resolving",
    "3": "Not Recovered/Not Resolved",
    "4": "Recovered with Sequelae",
    "5": "Fatal",
    "6": "Unknown",
}


def normalize_generic_name(name: str) -> str:
    """Normalizes drug generic names (lowercase, strips salt suffixes and extra whitespace)."""
    cleaned = re.sub(r"\s+", " ", name.strip().lower())
    for suffix in (" calcium", " sodium", " hydrochloride", " hcl", " besylate", " tartrate"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    return cleaned


def normalize_meddra_pt(term: str) -> str:
    """Standardizes MedDRA Preferred Term casing (Title/Sentence case with trimmed whitespace)."""
    cleaned = re.sub(r"\s+", " ", term.strip())
    if not cleaned:
        return ""
    return cleaned[0].upper() + cleaned[1:].lower()


def date_to_quarter(receivedate: str) -> str:
    """Converts YYYYMMDD string to YYYYQn format."""
    if not receivedate or len(receivedate) < 6:
        return "UNKNOWN"
    year = receivedate[:4]
    month = int(receivedate[4:6])
    quarter = (month - 1) // 3 + 1
    return f"{year}Q{quarter}"


def run_bronze_to_silver(data_dir: str | None = None) -> pd.DataFrame:
    """Reads Bronze FAERS JSON files, deduplicates by report version, normalizes, and writes Silver Delta."""
    base_dir = Path(data_dir or os.getenv("DATA_DIR", "./data"))
    bronze_events_dir = base_dir / "bronze" / "faers_events"
    silver_delta_dir = base_dir / "silver" / "faers_reactions"

    manifest_path = base_dir / "bronze" / "manifest.json"
    target_drugs = set()
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        target_drugs = {normalize_generic_name(d) for d in manifest.get("drugs", [])}

    # Step 1: Collect latest version per safetyreportid
    latest_reports: dict[str, dict[str, Any]] = {}
    raw_files = sorted(bronze_events_dir.glob("*.json"))

    for file_path in raw_files:
        records = json.loads(file_path.read_text(encoding="utf-8"))
        for rec in records:
            report_id = str(rec.get("safetyreportid") or "").strip()
            if not report_id:
                continue
            try:
                version = int(str(rec.get("safetyreportversion") or "1"))
            except ValueError:
                version = 1

            existing = latest_reports.get(report_id)
            if existing is None or version >= existing["_parsed_version"]:
                rec["_parsed_version"] = version
                latest_reports[report_id] = rec

    logger.info(f"Deduplicated to {len(latest_reports)} unique safety reports from {len(raw_files)} Bronze files")

    # Step 2: Explode report -> target drugs -> MedDRA reactions
    rows: list[dict[str, Any]] = []
    for report_id, rec in latest_reports.items():
        receivedate = str(rec.get("receivedate") or "")[:8]
        quarter = date_to_quarter(receivedate)
        is_serious = str(rec.get("serious") or "2") == "1"
        is_death = str(rec.get("seriousnessdeath") or "2") == "1"
        is_hosp = str(rec.get("seriousnesshospitalization") or "2") == "1"

        patient = rec.get("patient") or {}
        drugs_list = patient.get("drug") or []
        reactions_list = patient.get("reaction") or []

        matched_drugs: set[str] = set()
        for d_obj in drugs_list:
            openfda_block = d_obj.get("openfda") or {}
            generics = openfda_block.get("generic_name") or []
            if not generics and d_obj.get("medicinalproduct"):
                generics = [d_obj["medicinalproduct"]]

            for g in generics:
                norm_g = normalize_generic_name(str(g))
                if not target_drugs or norm_g in target_drugs:
                    matched_drugs.add(norm_g)

        unique_reactions: dict[str, str] = {}
        for r_obj in reactions_list:
            raw_pt = str(r_obj.get("reactionmeddrapt") or "").strip()
            if not raw_pt:
                continue
            norm_pt = normalize_meddra_pt(raw_pt)
            outcome_code = str(r_obj.get("reactionoutcome") or "6")
            if norm_pt not in unique_reactions:
                unique_reactions[norm_pt] = outcome_code

        for drug_name in sorted(matched_drugs):
            for meddra_pt, outcome_code in sorted(unique_reactions.items()):
                rows.append(
                    {
                        "safetyreportid": report_id,
                        "safetyreportversion": rec["_parsed_version"],
                        "receivedate": receivedate,
                        "quarter": quarter,
                        "generic_drug_name": drug_name,
                        "meddra_pt": meddra_pt,
                        "is_serious": is_serious,
                        "is_death": is_death,
                        "is_hospitalization": is_hosp,
                        "reaction_outcome_code": outcome_code,
                        "reaction_outcome_label": OUTCOME_LABELS.get(outcome_code, "Unknown"),
                    }
                )

    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("Silver transformation produced 0 rows. Check Bronze ingestion output.")

    # Guarantee grain uniqueness: one row per (safetyreportid, generic_drug_name, meddra_pt)
    df = df.drop_duplicates(subset=["safetyreportid", "generic_drug_name", "meddra_pt"]).reset_index(drop=True)

    silver_delta_dir.mkdir(parents=True, exist_ok=True)
    write_deltalake(str(silver_delta_dir), df, mode="overwrite")
    logger.info(f"Wrote {len(df)} clean report-drug-reaction rows to Silver Delta at {silver_delta_dir}")
    return df


if __name__ == "__main__":
    run_bronze_to_silver()
