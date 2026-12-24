# Databricks Free Edition: SignalScope medallion pipeline

The notebook is the independently verified cloud alternative to the local Docker pipeline. It reads synthetic source files in a Unity Catalog volume and writes managed Delta tables using PySpark. It requires neither the local PostgreSQL database nor the LLM. Do not use these seeded records or reference-label fixtures as clinical evidence.

## 1. Export the reproducible seeded corpus
From the repository root in PowerShell with Docker Compose available:

```powershell
$exportDir = "D:\signalscope-databricks-export"
New-Item -ItemType Directory -Force -Path $exportDir | Out-Null
@'
import json
import shutil
import tempfile
from pathlib import Path
from pipelines.local.ingest_openfda import DEFAULT_DRUGS, run_ingestion

out = Path("/export")
with tempfile.TemporaryDirectory() as tmp:
    manifest = run_ingestion(
        drugs=DEFAULT_DRUGS,
        start_date="20240101",
        end_date="20251231",
        data_dir=tmp,
        use_synthetic=True,
    )
    bronze = Path(tmp) / "bronze"
    assert manifest["mode"] == "synthetic_seeded"
    assert manifest["unique_report_ids"] == 50000
    assert all(v == "seeded_reference_label" for v in manifest["label_sources"].values())
    count = 0
    with (out / "faers_events.jsonl").open("w", encoding="utf-8") as f:
        for path in sorted((bronze / "faers_events").glob("*.json")):
            for record in json.loads(path.read_text(encoding="utf-8")):
                assert record["safetyreportid"].startswith("SYN-")
                record["_source_file"] = path.name
                f.write(json.dumps(record) + "\n")
                count += 1
    with (out / "drug_labels.jsonl").open("w", encoding="utf-8") as f:
        for path in sorted((bronze / "drug_labels").glob("*.json")):
            f.write(json.dumps(json.loads(path.read_text(encoding="utf-8"))) + "\n")
    shutil.copyfile(bronze / "manifest.json", out / "manifest.json")
    assert count == 51040
    print("Export successful:", count, "raw reports")
'@ | docker compose run --rm --no-deps -T `
  -v "${exportDir}:/export" `
  -v "${PWD}/pipelines/local/ingest_openfda.py:/app/pipelines/local/ingest_openfda.py:ro" `
  pipeline python -
```

Export runs in a temporary directory and does not overwrite the local application's data. Upload only the three generated files: `faers_events.jsonl`, `drug_labels.jsonl`, `manifest.json`. Do not upload .env or secrets.

## 2. Import and run

1. In Catalog Explorer create a managed volume `workspace.default.signalscope_raw` (or use an authorized equivalent volume/schema).
2. Upload the three files into the volume root.
3. Import `signalscope_medallion.py` in Workspace as a Python source notebook and attach Serverless compute.
4. Retain the default parameters for standard-cohort verification: raw_volume_path=/Volumes/workspace/default/signalscope_raw, start_date=20240101, end_date=20251231, target_drugs empty (manifest cohort), target_schema=workspace.default.
5. Run all cells. The final cell should print `SIGNALSCOPE DATABRICKS VERIFICATION PASSED`.
6. Under Jobs & Pipelines create a job named SignalScope Medallion Pipeline, add notebook task `medallion_pipeline`, choose Workspace source and the imported notebook, and use Serverless compute. Run manually (on demand). Keep maximum concurrent runs at one; don't run the notebook manually at the same time. No schedule is required for this batch demo.

## 3. Verify the persisted results

```sql
SELECT mode, bronze_rows, unique_reports, silver_rows, gold_rows,
       candidate_signals, label_chunks, dq_passed,
       gold_duplicate_keys, outcome_inconsistent_rows,
       native_exact_hash_match, metric_difference_count,
       max_metric_absolute_difference, local_reference_match,
       identical_prior_run, elapsed_seconds, verified_at
FROM workspace.default.signalscope_run_summary;
```

Expected standard cohort: 51,040 Bronze records, 50,000 unique reports, 86,947 Silver rows, 1,152 Gold rows, 47 candidates, 27 chunks and 5/5 DQ. A successful subsequent run with the same manifest should have identical_prior_run=True; on the first run it may be null. Gold must match within 0.01, and its normalized reference digest must match. The recorded run had a single 0.0001 PRR difference (0.8212 Spark vs 0.8213 Python) and native_exact_hash_match=False. Native Spark data is retained. The Job succeeded on 25 December 2026 IST in 2m 12s.

The notebook replaces only its own named tables: signalscope_faers_bronze, signalscope_labels_bronze, signalscope_bronze_manifest, signalscope_faers_silver, signalscope_drug_event_stats_gold, signalscope_pipeline_dq_results, signalscope_label_chunks and signalscope_run_summary. Use separate target schemas for separate cohorts and avoid concurrent writes.

## Scope

The independent Databricks pipeline does not implement cloud-to-PostgreSQL delivery or embeddings. The local Docker pipeline performs both. Live openFDA ingestion, scheduled weekly increments and clinical validity remain unverified. See the [evaluation report](../../docs/evaluation_report.md#databricks-free-edition-verification).
