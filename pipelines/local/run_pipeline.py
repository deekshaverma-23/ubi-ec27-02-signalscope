"""
Single-command end-to-end Medallion Pipeline orchestrator for local / Docker Compose execution.
"""

from __future__ import annotations

import argparse
import logging
import time

from backend.app.db.init_db import init_database
from backend.app.db.seed import seed_demo_users
from pipelines.local.bronze_to_silver import run_bronze_to_silver
from pipelines.local.ingest_openfda import run_ingestion
from pipelines.local.load_postgres import load_all_to_postgres
from pipelines.local.silver_to_gold import run_silver_to_gold

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "module": "run_pipeline", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SignalScope Bronze -> Silver -> Gold pipeline.")
    parser.add_argument("--synthetic", action="store_true", help="Force seeded synthetic FAERS generation.")
    parser.add_argument("--skip-ingest", action="store_true", help="Reuse existing Bronze files.")
    args = parser.parse_args()

    t0 = time.perf_counter()
    logger.info("Step 0/5: Initializing PostgreSQL schema & seeding demo users...")
    init_database()
    seed_demo_users()

    if not args.skip_ingest:
        logger.info("Step 1/5: Ingesting openFDA FAERS & SPL Labels into Bronze...")
        run_ingestion(use_synthetic=True if args.synthetic else None)
    else:
        logger.info("Step 1/5: Skipping Bronze ingestion (--skip-ingest).")

    logger.info("Step 2/5: Transforming Bronze -> Silver (deduplication & normalization)...")
    run_bronze_to_silver()

    logger.info("Step 3/5: Aggregating Silver -> Gold (PRR, ROR, 95% CI, 5 DQ checks)...")
    run_silver_to_gold()

    logger.info("Step 4/5: Loading Gold tables, DQ metrics & SPL embeddings into PostgreSQL...")
    summary = load_all_to_postgres()

    elapsed = round(time.perf_counter() - t0, 2)
    logger.info(f"Step 5/5: Pipeline completed in {elapsed}s -> {summary}")


if __name__ == "__main__":
    main()