"""
Unit Tests for Medallion Pipeline, Disproportionality Math (AC-01), Idempotency (AC-02), and DQ Checks.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from pipelines.local.bronze_to_silver import (
    date_to_quarter,
    normalize_generic_name,
    normalize_meddra_pt,
    run_bronze_to_silver,
)
from pipelines.local.ingest_openfda import run_ingestion
from pipelines.local.load_postgres import chunk_label_section
from pipelines.local.silver_to_gold import compute_disproportionality_metrics, run_silver_to_gold


# 5 hand-computed (a, b, c, d) pairs verified independently to satisfy AC-01 (tolerance <= 0.01)
HAND_COMPUTED_CASES = [
    # (a, b, c, d, expected_prr, expected_ror)
    (40, 160, 60, 1740, (40 / 200) / (60 / 1800), (40 * 1740) / (160 * 60)),
    (15, 285, 30, 2670, (15 / 300) / (30 / 2700), (15 * 2670) / (285 * 30)),
    (80, 420, 120, 4380, (80 / 500) / (120 / 4500), (80 * 4380) / (420 * 120)),
    (5, 95, 20, 1880, (5 / 100) / (20 / 1900), (5 * 1880) / (95 * 20)),
    (120, 880, 200, 8800, (120 / 1000) / (200 / 9000), (120 * 8800) / (880 * 200)),
]


@pytest.mark.parametrize("a,b,c,d,exp_prr,exp_ror", HAND_COMPUTED_CASES)
def test_ac01_prr_and_ror_match_hand_calculations(a: int, b: int, c: int, d: int, exp_prr: float, exp_ror: float):
    metrics = compute_disproportionality_metrics(a, b, c, d)
    assert abs(metrics["prr"] - exp_prr) < 0.01
    assert abs(metrics["ror"] - exp_ror) < 0.01
    assert metrics["prr_ci_lower"] < metrics["prr"] < metrics["prr_ci_upper"]
    assert metrics["ror_ci_lower"] < metrics["ror"] < metrics["ror_ci_upper"]


def test_zero_cell_haldane_anscombe_guard():
    metrics = compute_disproportionality_metrics(10, 0, 5, 100)
    assert metrics["prr"] > 0
    assert metrics["ror"] > 0
    assert not math.isnan(metrics["prr_ci_lower"])


def test_normalization_helpers():
    assert normalize_generic_name("  Atorvastatin Calcium ") == "atorvastatin"
    assert normalize_generic_name("SERTRALINE HCL") == "sertraline"
    assert normalize_meddra_pt("  rhabdomyolysis  ") == "Rhabdomyolysis"
    assert date_to_quarter("20240515") == "2024Q2"


def test_chunk_label_section():
    chunks = chunk_label_section(
        drug_name="amiodarone",
        set_id="set-123",
        section_name="boxed_warning",
        paragraphs=["Pulmonary toxicity can be fatal. " * 25],
        chunk_size=200,
        overlap=40,
    )
    assert len(chunks) >= 3
    assert all(c["drug_name"] == "amiodarone" and c["section_name"] == "boxed_warning" for c in chunks)


def test_ac02_pipeline_idempotency_and_dq_checks(tmp_path: Path):
    data_dir = str(tmp_path / "data")
    run_ingestion(
        drugs=["atorvastatin", "apixaban", "amiodarone", "metformin", "pembrolizumab",
               "empagliflozin", "sertraline", "lisinopril", "ibuprofen", "levofloxacin"],
        start_date="20240101",
        end_date="20251231",
        data_dir=data_dir,
        use_synthetic=True,
    )

    silver_1 = run_bronze_to_silver(data_dir=data_dir)
    gold_1, dq_1 = run_silver_to_gold(data_dir=data_dir)

    # All 5 DQ checks must pass
    assert len(dq_1) == 5
    assert all(chk["passed"] for chk in dq_1), f"Failed DQ checks: {dq_1}"

    # Re-run Silver -> Gold with identical parameters (AC-02)
    silver_2 = run_bronze_to_silver(data_dir=data_dir)
    gold_2, _ = run_silver_to_gold(data_dir=data_dir)

    assert len(silver_1) == len(silver_2)
    assert len(gold_1) == len(gold_2)
    assert gold_2.duplicated(subset=["generic_drug_name", "meddra_pt", "quarter"]).sum() == 0