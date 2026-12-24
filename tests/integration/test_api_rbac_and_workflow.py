"""
Integration Tests for FastAPI Endpoints, JWT Auth, Server-Side RBAC (401/403),
Bounded Assessment Agent, Physician Approval Gate, and Audit Logging.
"""

from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient

from ai.rag.retriever import get_embedding_model
from backend.app.db.models import AuditLog, Drug, DrugEventStat, Event, LabelChunk, Signal
from backend.app.db.session import SessionLocal


def _get_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/auth/login",
        data={"username": username, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _seed_sample_signal() -> int:
    with SessionLocal() as db:
        if not db.get(Drug, 1):
            db.merge(Drug(generic_name="atorvastatin", brand_names='["Lipitor"]', spl_set_id="spl-atorva-001"))
        if not db.get(Event, 1):
            db.merge(Event(meddra_pt="Rhabdomyolysis"))
        db.flush()

        existing_stat = db.query(DrugEventStat).filter_by(
            generic_drug_name="atorvastatin", meddra_pt="Rhabdomyolysis", quarter="ALL"
        ).first()
        if not existing_stat:
            db.add(
                DrugEventStat(
                    generic_drug_name="atorvastatin",
                    meddra_pt="Rhabdomyolysis",
                    quarter="ALL",
                    a_count=45,
                    b_count=455,
                    c_count=30,
                    d_count=4470,
                    total_reports_n=5000,
                    prr=13.5,
                    prr_ci_lower=8.58,
                    prr_ci_upper=21.24,
                    ror=14.74,
                    ror_ci_lower=9.21,
                    ror_ci_upper=23.59,
                    serious_count=38,
                    death_count=3,
                    hospitalization_count=25,
                    outcome_breakdown_json=json.dumps({"Recovered/Resolved": 30, "Fatal": 3}),
                    is_candidate_signal=True,
                )
            )

        sig = db.query(Signal).filter_by(generic_drug_name="atorvastatin", meddra_pt="Rhabdomyolysis").first()
        if not sig:
            sig = Signal(
                generic_drug_name="atorvastatin",
                meddra_pt="Rhabdomyolysis",
                latest_prr=13.5,
                latest_ror=14.74,
                case_count=45,
                status="New",
            )
            db.add(sig)

        db.query(LabelChunk).filter_by(drug_name="atorvastatin", set_id="spl-atorva-001").delete()
        chunk_text = "Myopathy and Rhabdomyolysis: Discontinue atorvastatin if markedly elevated CPK levels occur."
        vec = get_embedding_model().encode([chunk_text], normalize_embeddings=True)[0].tolist()
        db.add(
            LabelChunk(
                drug_name="atorvastatin",
                set_id="spl-atorva-001",
                section_name="warnings_and_precautions",
                chunk_index=0,
                content=chunk_text,
                embedding=vec,
            )
        )

        db.commit()
        db.refresh(sig)
        return sig.id


def test_health_and_openapi_docs(client: TestClient):
    assert client.get("/health").status_code == 200
    docs_resp = client.get("/openapi.json")
    assert docs_resp.status_code == 200
    paths = docs_resp.json()["paths"]
    for required in (
        "/signals",
        "/stats/{drug}/{event}",
        "/chat",
        "/assessments/{signal_id}/draft",
        "/assessments/{assessment_id}/decision",
    ):
        assert required in paths


def test_ac11_unauthenticated_returns_401(client: TestClient):
    assert client.get("/signals").status_code == 401
    assert client.post("/chat", json={"question": "Test?"}).status_code == 401


def test_ac03_signals_filter_latency_and_stats(client: TestClient):
    signal_id = _seed_sample_signal()
    analyst_token = _get_token(client, "analyst1", "AnalystPassword123!")
    headers = {"Authorization": f"Bearer {analyst_token}"}

    t0 = time.perf_counter()
    resp = client.get("/signals?drug=atorvastatin&min_prr=2.0", headers=headers)
    elapsed = time.perf_counter() - t0

    assert resp.status_code == 200
    assert elapsed < 2.0  # AC-03: under 2 seconds
    assert any(item["id"] == signal_id for item in resp.json()["items"])

    stats_resp = client.get("/stats/atorvastatin/Rhabdomyolysis", headers=headers)
    assert stats_resp.status_code == 200
    assert stats_resp.json()["cumulative"]["prr"] == 13.5


def test_ac04_ac06_ac11_ac13_agent_draft_and_physician_approval_gate(client: TestClient):
    signal_id = _seed_sample_signal()
    analyst_token = _get_token(client, "analyst1", "AnalystPassword123!")
    physician_token = _get_token(client, "physician1", "PhysicianPassword123!")

    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    physician_headers = {"Authorization": f"Bearer {physician_token}"}

    # 1. Analyst triggers Signal Assessment Agent
    draft_resp = client.post(f"/assessments/{signal_id}/draft", headers=analyst_headers)
    assert draft_resp.status_code == 201
    draft_data = draft_resp.json()
    assessment_id = draft_data["id"]

    # AC-04 & AC-13: Contains statistics, citations, recommendation & inspectable tool trace
    assert draft_data["status"] == "Pending Approval"
    assert draft_data["recommendation"] in {"Recommend Escalation", "Continue Monitoring", "Recommend Close"}
    assert len(draft_data["citations"]) >= 1
    assert len(draft_data["tool_trace"]) >= 3

    duplicate_draft = client.post(f"/assessments/{signal_id}/draft", headers=analyst_headers)
    assert duplicate_draft.status_code == 409

    # 2. AC-11: Analyst attempts to approve -> MUST return HTTP 403 Forbidden
    forbidden_resp = client.post(
        f"/assessments/{assessment_id}/decision",
        headers=analyst_headers,
        json={
            "decision": "Approved",
            "target_signal_status": "Escalated",
            "physician_notes": "Attempted unauthorized escalation by analyst.",
        },
    )
    assert forbidden_resp.status_code == 403

    # 3. AC-06: Physician approves escalation -> Signal transitions to 'Escalated' + AuditLog written
    approve_resp = client.post(
        f"/assessments/{assessment_id}/decision",
        headers=physician_headers,
        json={
            "decision": "Approved",
            "target_signal_status": "Escalated",
            "physician_notes": "Confirmed disproportionality and severe rhabdomyolysis cases; escalating to safety committee.",
        },
    )
    assert approve_resp.status_code == 200
    approved_data = approve_resp.json()
    assert approved_data["status"] == "Approved"
    assert approved_data["approval"]["physician_username"] == "physician1"

    sig_check = client.get(f"/signals/{signal_id}", headers=physician_headers).json()
    assert sig_check["status"] == "Escalated"

    # Finalized signals cannot be silently reopened through the draft endpoint.
    reopen = client.post(f"/assessments/{signal_id}/draft", headers=analyst_headers)
    assert reopen.status_code == 409
    repeated_decision = client.post(
        f"/assessments/{assessment_id}/decision",
        headers=physician_headers,
        json={
            "decision": "Approved",
            "target_signal_status": "Escalated",
            "physician_notes": "Duplicate decision regression test.",
        },
    )
    assert repeated_decision.status_code == 409
    assert client.get(f"/signals/{signal_id}", headers=analyst_headers).json()["status"] == "Escalated"

    with SessionLocal() as db:
        audit = (
            db.query(AuditLog)
            .filter_by(entity_type="signal", entity_id=str(signal_id), action="PHYSICIAN_APPROVED")
            .first()
        )
        assert audit is not None
