"""
Bronze Layer Ingestion: openFDA FAERS Adverse Events & Drug Labels.
Supports live openFDA REST API pagination + deterministic seeded synthetic fallback.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "module": "ingest_openfda", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)

OPENFDA_EVENT_URL = "https://api.fda.gov/drug/event.json"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"

DEFAULT_DRUGS = [
    "atorvastatin",
    "apixaban",
    "amiodarone",
    "metformin",
    "pembrolizumab",
    "empagliflozin",
    "sertraline",
    "lisinopril",
    "ibuprofen",
    "levofloxacin",
]

# Clinically realistic seed pairs for synthetic fallback & validation
SYNTHETIC_SIGNAL_PROFILES: dict[str, list[tuple[str, float, bool]]] = {
    "atorvastatin": [
        ("Rhabdomyolysis", 0.14, True),
        ("Myalgia", 0.22, False),
        ("Alanine aminotransferase increased", 0.10, True),
        ("Nausea", 0.08, False),
        ("Fatigue", 0.09, False),
    ],
    "apixaban": [
        ("Gastrointestinal haemorrhage", 0.18, True),
        ("Epistaxis", 0.15, False),
        ("Haematuria", 0.11, True),
        ("Anaemia", 0.12, True),
        ("Dizziness", 0.07, False),
    ],
    "amiodarone": [
        ("Pulmonary fibrosis", 0.13, True),
        ("Electrocardiogram QT prolonged", 0.16, True),
        ("Hypothyroidism", 0.14, False),
        ("Hepatotoxicity", 0.09, True),
        ("Tremor", 0.08, False),
    ],
    "metformin": [
        ("Lactic acidosis", 0.08, True),
        ("Diarrhoea", 0.28, False),
        ("Nausea", 0.20, False),
        ("Abdominal pain", 0.12, False),
        ("Vitamin B12 deficiency", 0.06, False),
    ],
    "pembrolizumab": [
        ("Pneumonitis", 0.15, True),
        ("Colitis", 0.14, True),
        ("Hypothyroidism", 0.16, False),
        ("Hepatitis", 0.10, True),
        ("Rash", 0.15, False),
    ],
    "empagliflozin": [
        ("Diabetic ketoacidosis", 0.14, True),
        ("Urinary tract infection", 0.22, False),
        ("Vulvovaginal mycotic infection", 0.13, False),
        ("Dehydration", 0.11, True),
        ("Hypotension", 0.09, False),
    ],
    "sertraline": [
        ("Serotonin syndrome", 0.09, True),
        ("Insomnia", 0.21, False),
        ("Nausea", 0.19, False),
        ("Hyponatraemia", 0.08, True),
        ("Hyperhidrosis", 0.11, False),
    ],
    "lisinopril": [
        ("Angioedema", 0.13, True),
        ("Cough", 0.27, False),
        ("Hyperkalaemia", 0.12, True),
        ("Hypotension", 0.15, False),
        ("Acute kidney injury", 0.09, True),
    ],
    "ibuprofen": [
        ("Gastrointestinal ulcer", 0.15, True),
        ("Acute kidney injury", 0.12, True),
        ("Dyspepsia", 0.24, False),
        ("Rash", 0.10, False),
        ("Hypertension", 0.08, False),
    ],
    "levofloxacin": [
        ("Tendonitis", 0.15, True),
        ("Tendon rupture", 0.09, True),
        ("Electrocardiogram QT prolonged", 0.11, True),
        ("Peripheral neuropathy", 0.10, True),
        ("Nausea", 0.16, False),
    ],
}

SYNTHETIC_LABELS: dict[str, dict[str, Any]] = {
    "atorvastatin": {
        "boxed_warning": [],
        "warnings_and_precautions": [
            "Myopathy and Rhabdomyolysis: Risk factors include age 65 years or greater, uncontrolled hypothyroidism, renal impairment, and concomitant use with certain other drugs. Discontinue if markedly elevated CPK levels occur or myopathy is diagnosed."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (incidence >= 5%) are nasopharyngitis, arthralgia, diarrhea, pain in extremity, and urinary tract infection. Cases of rhabdomyolysis and elevated hepatic transaminases have been reported."
        ],
    },
    "apixaban": {
        "boxed_warning": [
            "WARNING: PREMATURE DISCONTINUATION INCREASES THE RISK OF THROMBOTIC EVENTS. Epidural or spinal hematomas may occur in patients treated with apixaban who are receiving neuraxial anesthesia or undergoing spinal puncture."
        ],
        "warnings_and_precautions": [
            "Bleeding: Apixaban increases the risk of bleeding and can cause serious, potentially fatal bleeding including gastrointestinal haemorrhage, haematuria, and intracranial hemorrhage."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (> 1%) are related to bleeding, including epistaxis, contusion, hematuria, gastrointestinal haemorrhage, and anemia."
        ],
    },
    "amiodarone": {
        "boxed_warning": [
            "WARNING: PULMONARY, HEPATIC, AND PROARRHYTHMIC TOXICITY. Pulmonary toxicity (including pulmonary fibrosis and interstitial pneumonitis) can be fatal. Hepatotoxicity and liver failure have been reported."
        ],
        "warnings_and_precautions": [
            "QT Prolongation and Proarrhythmia: Amiodarone prolongs the QT interval and may cause Torsades de Pointes. Monitor thyroid function for hypothyroidism or hyperthyroidism."
        ],
        "adverse_reactions": [
            "Common adverse reactions include nausea, vomiting, tremor, ataxia, hypothyroidism, pulmonary fibrosis, hepatotoxicity, and electrocardiogram QT prolonged."
        ],
    },
    "metformin": {
        "boxed_warning": [
            "WARNING: LACTIC ACIDOSIS. Postmarketing cases of metformin-associated lactic acidosis have resulted in death, hypothermia, hypotension, and resistant bradyarrhythmias."
        ],
        "warnings_and_precautions": [
            "Vitamin B12 Deficiency: Metformin may lower vitamin B12 levels. Monitor hematologic parameters annually."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (> 5%) are diarrhea, nausea, vomiting, flatulence, asthenia, indigestion, abdominal discomfort, and headache."
        ],
    },
    "pembrolizumab": {
        "boxed_warning": [],
        "warnings_and_precautions": [
            "Immune-Mediated Adverse Reactions: Severe and fatal immune-mediated adverse reactions can occur in any organ system, including immune-mediated pneumonitis, colitis, hepatitis, endocrinopathies (hypothyroidism), and nephritis."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (>= 20%) are fatigue, musculoskeletal pain, rash, diarrhea, pyrexia, cough, decreased appetite, pruritus, dyspnea, constipation, and nausea."
        ],
    },
    "empagliflozin": {
        "boxed_warning": [],
        "warnings_and_precautions": [
            "Ketoacidosis: Reports of diabetic ketoacidosis (DKA), a serious life-threatening condition requiring urgent hospitalization, have been identified in patients with type 1 and type 2 diabetes mellitus. Volume depletion and hypotension may also occur."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (>= 5%) are urinary tract infections and female genital mycotic infections (vulvovaginal mycotic infection)."
        ],
    },
    "sertraline": {
        "boxed_warning": [
            "WARNING: SUICIDAL THOUGHTS AND BEHAVIORS. Antidepressants increased the risk of suicidal thoughts and behaviors in pediatric and young adult patients."
        ],
        "warnings_and_precautions": [
            "Serotonin Syndrome: Potentially life-threatening serotonin syndrome has been reported with SSRIs, particularly with concomitant serotonergic drugs. Hyponatremia may occur as a result of treatment with SSRIs."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (>= 5% and twice placebo) are nausea, diarrhea, dyspepsia, tremor, dizziness, insomnia, somnolence, and hyperhidrosis."
        ],
    },
    "lisinopril": {
        "boxed_warning": [
            "WARNING: FETAL TOXICITY. When pregnancy is detected, discontinue lisinopril as soon as possible. Drugs that act directly on the renin-angiotensin system can cause injury and death to the developing fetus."
        ],
        "warnings_and_precautions": [
            "Angioedema and Anaphylactoid Reactions: Head and neck angioedema can occur at any time during treatment and may be fatal. Monitor renal function (acute kidney injury) and serum potassium (hyperkalemia)."
        ],
        "adverse_reactions": [
            "Common adverse reactions include cough, dizziness, headache, hypotension, hyperkalemia, and angioedema."
        ],
    },
    "ibuprofen": {
        "boxed_warning": [
            "WARNING: RISK OF SERIOUS CARDIOVASCULAR AND GASTROINTESTINAL EVENTS. NSAIDs cause an increased risk of serious cardiovascular thrombotic events and serious gastrointestinal adverse events including bleeding, ulceration, and perforation."
        ],
        "warnings_and_precautions": [
            "Renal Toxicity and Hyperkalemia: Long-term administration of NSAIDs has resulted in renal papillary necrosis and acute kidney injury. May lead to onset of new hypertension."
        ],
        "adverse_reactions": [
            "Most common adverse reactions are dyspepsia, nausea, abdominal pain, gastrointestinal ulcer, rash, dizziness, and fluid retention."
        ],
    },
    "levofloxacin": {
        "boxed_warning": [
            "WARNING: SERIOUS ADVERSE REACTIONS INCLUDING TENDINITIS, TENDON RUPTURE, PERIPHERAL NEUROPATHY, CENTRAL NERVOUS SYSTEM EFFECTS AND EXACERBATION OF MYASTHENIA GRAVIS."
        ],
        "warnings_and_precautions": [
            "Prolongation of the QT Interval: Fluoroquinolones including levofloxacin have been associated with prolongation of the QT interval on the electrocardiogram and infrequent cases of arrhythmia."
        ],
        "adverse_reactions": [
            "Most common adverse reactions (>= 3%) are nausea, headache, diarrhea, insomnia, constipation, and dizziness. Tendonitis and peripheral neuropathy require immediate discontinuation."
        ],
    },
}


def generate_quarter_windows(start_date: str, end_date: str) -> list[tuple[str, str, str]]:
    """Splits [start_date, end_date] (YYYYMMDD) into calendar quarter windows."""
    start_dt = datetime.strptime(start_date, "%Y%m%d")
    end_dt = datetime.strptime(end_date, "%Y%m%d")
    if start_dt > end_dt:
        raise ValueError("OPENFDA_START_DATE must not be after OPENFDA_END_DATE")

    quarters: list[tuple[str, str, str]] = []
    year = start_dt.year
    q = (start_dt.month - 1) // 3 + 1

    while True:
        q_start_month = (q - 1) * 3 + 1
        q_start = datetime(year, q_start_month, 1)
        if q == 4:
            q_end = datetime(year, 12, 31)
        else:
            q_end = datetime(year, q_start_month + 3, 1) - timedelta(days=1)

        if q_start > end_dt:
            break

        eff_start = max(q_start, start_dt).strftime("%Y%m%d")
        eff_end = min(q_end, end_dt).strftime("%Y%m%d")
        quarters.append((f"{year}Q{q}", eff_start, eff_end))

        q += 1
        if q > 4:
            q = 1
            year += 1

    return quarters


def _fetch_with_retry(url: str, params: dict[str, Any], max_retries: int = 3) -> dict[str, Any] | None:
    """Fetches JSON from openFDA with exponential backoff."""
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, params=params, timeout=20)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 404:
                # Preserve the API error payload when it is JSON.
                try:
                    return resp.json()
                except ValueError:
                    return {"results": []}
            if resp.status_code == 429:
                wait = 2 ** (attempt + 1)
                logger.warning(f"openFDA rate limit (429), sleeping {wait}s")
                time.sleep(wait)
            else:
                logger.warning(f"openFDA HTTP {resp.status_code} on attempt {attempt + 1}")
        except requests.RequestException as exc:
            logger.warning(f"Request failed on attempt {attempt + 1}: {type(exc).__name__}")
            time.sleep(1.5 ** attempt)
    return None


def fetch_drug_events_openfda(
    drug: str,
    q_label: str,
    q_start: str,
    q_end: str,
    api_key: str | None = None,
    max_records: int = 800,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]] | None:
    """Fetches up to `max_records` FAERS reports for a drug in a single quarter."""
    records: list[dict[str, Any]] = []
    limit = 100
    skip = 0

    while skip < max_records:
        search_query = (
            f'patient.drug.openfda.generic_name:"{drug}" '
            f"AND receivedate:[{q_start} TO {q_end}]"
        )
        params: dict[str, Any] = {
            "search": search_query,
            "limit": min(limit, max_records - skip),
            "skip": skip,
        }
        if api_key:
            params["api_key"] = api_key

        payload = _fetch_with_retry(OPENFDA_EVENT_URL, params)
        if payload is None:
            return None  # Trigger synthetic fallback if network/API blocked

        if raw_dir is not None:
            raw_dir.mkdir(parents=True, exist_ok=True)
            (raw_dir / f"{drug}_{q_label}_{skip:05d}.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )

        batch = payload.get("results", [])
        if not batch:
            break

        records.extend(batch)
        if len(batch) < limit:
            break
        skip += limit
        time.sleep(0.25)

    logger.info(f"Fetched {len(records)} raw FAERS reports for {drug} in {q_label}")
    return records


def get_seeded_reference_label(drug: str) -> dict[str, Any]:
    """Return the existing project label fixture, NOT a verified FDA SPL."""
    fb = SYNTHETIC_LABELS.get(
        drug.lower(),
        {"boxed_warning": [], "warnings_and_precautions": [], "adverse_reactions": []},
    )
    return {
        "drug_name": drug.lower(),
        "set_id": f"seed-set-{drug.lower()}",
        "spl_id": f"seed-spl-{drug.lower()}",
        "effective_time": None,
        "brand_names": [drug.capitalize()],
        "boxed_warning": fb["boxed_warning"],
        "warnings_and_precautions": fb["warnings_and_precautions"],
        "adverse_reactions": fb["adverse_reactions"],
        "source": "seeded_reference_label",
        "is_openfda_label": False,
        "source_url": None,
    }


def fetch_drug_label_openfda(
    drug: str, api_key: str | None = None, raw_dir: Path | None = None
) -> dict[str, Any]:
    """Fetch and preserve the live SPL response; extract fields for RAG."""
    params: dict[str, Any] = {
        "search": f'openfda.generic_name:"{drug}"',
        "limit": 1,
    }
    if api_key:
        params["api_key"] = api_key

    payload = _fetch_with_retry(OPENFDA_LABEL_URL, params)
    if payload is not None and raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{drug}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )

    if payload and payload.get("results"):
        res = payload["results"][0]
        openfda_meta = res.get("openfda", {})
        return {
            "drug_name": drug.lower(),
            "set_id": res.get("set_id", f"openfda-{drug}"),
            "spl_id": res.get("id", f"spl-{drug}"),
            "effective_time": res.get("effective_time"),
            "brand_names": openfda_meta.get("brand_name", [drug.capitalize()]),
            "boxed_warning": res.get("boxed_warning", []),
            "warnings_and_precautions": res.get("warnings_and_precautions", res.get("warnings", [])),
            "adverse_reactions": res.get("adverse_reactions", []),
            "source": "openfda_live",
            "is_openfda_label": True,
            "source_url": OPENFDA_LABEL_URL,
        }

    return get_seeded_reference_label(drug)


def generate_synthetic_faers_for_quarter(
    drug: str,
    q_label: str,
    q_start: str,
    q_end: str,
    num_reports: int = 625,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """
    Generates deterministic, seeded FAERS reports (>= 50,000 report-reaction rows across 10 drugs x 8 quarters)
    with realistic injected signals and version duplicates to test Silver deduplication.
    """
    rng = random.Random(f"{seed}-{drug}-{q_label}")
    start_dt = datetime.strptime(q_start, "%Y%m%d")
    end_dt = datetime.strptime(q_end, "%Y%m%d")
    span_days = (end_dt - start_dt).days
    if span_days < 0:
        raise ValueError("Quarter start date must not be after end date")

    profile = SYNTHETIC_SIGNAL_PROFILES.get(drug.lower(), [("Nausea", 0.15, False), ("Headache", 0.15, False)])
    background_events = [
        ("Headache", False),
        ("Fatigue", False),
        ("Dizziness", False),
        ("Pyrexia", False),
        ("Dyspnoea", True),
        ("Vomiting", False),
        ("Pruritus", False),
        ("Asthenia", False),
    ]

    reports: list[dict[str, Any]] = []
    for idx in range(num_reports):
        report_id = f"SYN-{drug.upper()}-{q_label}-{idx:05d}"
        recv_date = (start_dt + timedelta(days=rng.randint(0, span_days))).strftime("%Y%m%d")

        # 10 drugs x 8 quarters x 625 reports = 50,000 unique reports before reaction expansion.
        chosen_reactions: list[dict[str, Any]] = []
        is_serious = False

        for term, prob, serious_flag in profile:
            # Slight upward drift in later quarters for trend testing
            quarter_boost = 1.15 if q_label.endswith(("Q3", "Q4")) else 1.0
            if rng.random() < (prob * quarter_boost):
                outcome = rng.choice(["1", "2", "3", "4", "5"]) if serious_flag else rng.choice(["1", "2", "6"])
                chosen_reactions.append({"reactionmeddrapt": term, "reactionoutcome": outcome})
                if serious_flag:
                    is_serious = True

        if not chosen_reactions:
            bg_term, bg_ser = rng.choice(background_events)
            chosen_reactions.append({"reactionmeddrapt": bg_term, "reactionoutcome": "1"})
            is_serious = bg_ser

        # Add a second background reaction 60% of the time
        if rng.random() < 0.60:
            bg_term, bg_ser = rng.choice(background_events)
            if all(r["reactionmeddrapt"] != bg_term for r in chosen_reactions):
                chosen_reactions.append({"reactionmeddrapt": bg_term, "reactionoutcome": "1"})
                is_serious = is_serious or bg_ser

        record = {
            "safetyreportid": report_id,
            "safetyreportversion": "1",
            "receivedate": recv_date,
            "serious": "1" if is_serious else "2",
            "seriousnessdeath": "1" if (is_serious and rng.random() < 0.08) else "2",
            "seriousnesshospitalization": "1" if (is_serious and rng.random() < 0.45) else "2",
            "patient": {
                "drug": [
                    {
                        "medicinalproduct": drug.upper(),
                        "drugcharacterization": "1",
                        "openfda": {"generic_name": [drug.upper()]},
                    }
                ],
                "reaction": chosen_reactions,
            },
        }
        # A synthetic fatal reaction outcome must have a report-level death flag.
        # A death flag does not imply that every reaction in that report was fatal.
        # Keep the original seeded report/reaction selection and seriousness flags.
        # Where the independently generated outcome conflicts, use "Unknown".
        if record["seriousnessdeath"] != "1":
            for reaction in chosen_reactions:
                if reaction["reactionoutcome"] == "5":
                    reaction["reactionoutcome"] = "6"

        reports.append(record)

        # Inject 2% duplicate version records to validate Silver version deduplication
        if idx % 50 == 0:
            newer = json.loads(json.dumps(record))
            newer["safetyreportversion"] = "2"
            reports.append(newer)

    return reports


def _publish_bronze(staging: Path, bronze: Path) -> None:
    """Replace only pipeline-owned outputs; restore prior outputs if installation fails."""
    bronze.mkdir(parents=True, exist_ok=True)
    backup = staging / "backup"
    backup.mkdir()
    old_names: list[str] = []
    new_names: list[str] = []
    names = ("faers_events", "drug_labels", "raw", "manifest.json")
    try:
        for name in names:
            if (bronze / name).exists():
                (bronze / name).rename(backup / name)
                old_names.append(name)
        for name in names:
            (staging / name).rename(bronze / name)
            new_names.append(name)
    except Exception:
        for name in reversed(new_names):
            (bronze / name).rename(staging / name)
        for name in reversed(old_names):
            (backup / name).rename(bronze / name)
        raise


def run_ingestion(
    drugs: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    data_dir: str | None = None,
    use_synthetic: bool | None = None,
) -> dict[str, Any]:
    """Collect a single-source FAERS cohort and separately track SPL provenance."""
    configured_drugs = os.getenv("TARGET_DRUGS") or ",".join(DEFAULT_DRUGS)
    requested_drugs = drugs if drugs is not None else configured_drugs.split(",")
    target_drugs = list(dict.fromkeys(d.strip().lower() for d in requested_drugs if d.strip()))
    if not target_drugs or any(not re.fullmatch(r"[a-z0-9][a-z0-9 _-]*", d) for d in target_drugs):
        raise ValueError("TARGET_DRUGS must contain valid generic drug names")

    s_date = start_date or os.getenv("OPENFDA_START_DATE") or "20240101"
    e_date = end_date or os.getenv("OPENFDA_END_DATE") or "20251231"
    if not re.fullmatch(r"[0-9]{8}", s_date) or not re.fullmatch(r"[0-9]{8}", e_date):
        raise ValueError("Ingestion dates must have format YYYYMMDD")
    quarters = generate_quarter_windows(s_date, e_date)
    base_dir = Path(data_dir or os.getenv("DATA_DIR") or "./data")
    base_dir.mkdir(parents=True, exist_ok=True)
    force_synthetic = (
        use_synthetic
        if use_synthetic is not None
        else os.getenv("USE_SYNTHETIC_FALLBACK", "false").strip().lower() == "true"
    )
    api_key = os.getenv("OPENFDA_API_KEY") or None
    fallback_reason: str | None = None
    mode_used = "synthetic_seeded" if force_synthetic else "openfda_live"

    # Stage a complete run. Existing Bronze files remain intact if collection fails.
    with tempfile.TemporaryDirectory(prefix=".bronze-stage-", dir=base_dir) as tmp:
        staging = Path(tmp)
        events_dir = staging / "faers_events"
        labels_dir = staging / "drug_labels"
        raw_dir = staging / "raw"
        event_pages_dir = raw_dir / "faers_pages"
        label_responses_dir = raw_dir / "label_responses"
        for directory in (events_dir, labels_dir, event_pages_dir, label_responses_dir):
            directory.mkdir(parents=True, exist_ok=True)

        # Live ingestion: never add artificial reports to individual failed batches.
        if not force_synthetic:
            for drug in target_drugs:
                for q_label, q_start, q_end in quarters:
                    records = fetch_drug_events_openfda(
                        drug, q_label, q_start, q_end, api_key=api_key, raw_dir=event_pages_dir
                    )
                    if not records:
                        fallback_reason = f"No usable live FAERS records for {drug} in {q_label}"
                        break
                    (events_dir / f"{drug}_{q_label}.json").write_text(
                        json.dumps(records, ensure_ascii=False), encoding="utf-8"
                    )
                if fallback_reason:
                    break

        # When any live batch fails, replace the entire active cohort with seeded data.
        # Previously fetched API pages remain separate in raw/faers_pages for provenance only.
        if force_synthetic or fallback_reason:
            if fallback_reason:
                mode_used = "synthetic_seeded_fallback"
                logger.warning(f"{fallback_reason}; generating a wholly synthetic FAERS cohort")
            for drug in target_drugs:
                for q_label, q_start, q_end in quarters:
                    records = generate_synthetic_faers_for_quarter(drug, q_label, q_start, q_end)
                    (events_dir / f"{drug}_{q_label}.json").write_text(
                        json.dumps(records, ensure_ascii=False), encoding="utf-8"
                    )

        # A forced synthetic run must make no FDA HTTP requests, including label requests.
        # Live/automatic fallback runs may still retrieve genuine labels independently.
        label_sources: dict[str, str] = {}
        for drug in target_drugs:
            label_doc = (
                get_seeded_reference_label(drug)
                if force_synthetic
                else fetch_drug_label_openfda(drug, api_key=api_key, raw_dir=label_responses_dir)
            )
            (labels_dir / f"{drug}.json").write_text(
                json.dumps(label_doc, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            label_sources[drug] = label_doc["source"]

        # Record exactly which input files and sources belong to the active dataset.
        total_reports = 0
        report_ids: set[str] = set()
        event_files: list[dict[str, Any]] = []
        for path in sorted(events_dir.glob("*.json")):
            records = json.loads(path.read_text(encoding="utf-8"))
            total_reports += len(records)
            report_ids.update(str(r["safetyreportid"]) for r in records if r.get("safetyreportid"))
            event_files.append({"file": path.name, "source": mode_used, "report_records": len(records)})

        manifest = {
            "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_event_url": OPENFDA_EVENT_URL,
            "source_label_url": OPENFDA_LABEL_URL,
            "license": (
                "U.S. FDA Public Domain (openFDA Terms of Service)"
                if mode_used == "openfda_live"
                else "Project-generated synthetic test data; not FDA patient reports"
            ),
            "mode": mode_used,
            "is_synthetic_events": mode_used != "openfda_live",
            "fallback_reason": fallback_reason,
            "synthetic_seed": 42 if mode_used != "openfda_live" else None,
            "drugs": target_drugs,
            "quarters": [q[0] for q in quarters],
            "start_date": s_date,
            "end_date": e_date,
            "total_bronze_reports": total_reports,
            "unique_report_ids": len(report_ids),
            "event_files": event_files,
            "label_sources": label_sources,
            "all_labels_from_openfda": all(v == "openfda_live" for v in label_sources.values()),
            "raw_api_event_pages_used": mode_used == "openfda_live",
            "raw_api_event_pages_count": len(list(event_pages_dir.glob("*.json"))),
            "raw_api_label_responses_count": len(list(label_responses_dir.glob("*.json"))),
        }
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        _publish_bronze(staging, base_dir / "bronze")

    logger.info(
        f"Bronze ingestion complete: {total_reports} raw records; "
        f"{len(report_ids)} unique report IDs; {len(target_drugs)} drugs; "
        f"{len(quarters)} quarters; mode={mode_used}"
    )
    logger.info(f"Label sources: {label_sources}")
    return manifest


if __name__ == "__main__":
    run_ingestion()
