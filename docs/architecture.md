# SignalScope — System Architecture (UBI-EC27-02)

## 1. Architectural Overview

SignalScope is a three-tier, deterministic-first pharmacovigilance signal detection and triage platform built with **React (Vite + Tailwind)**, **FastAPI**, **PostgreSQL 16 + `pgvector`**, **Medallion Delta Pipelines (Databricks PySpark & Local Pandas/Delta)**, **Sentence-Transformers (`all-MiniLM-L6-v2`)**, and **LangGraph + local Ollama (`qwen2.5:3b`)**.

```text
+-----------------------------------------------------------------------------------+
|                        TIER 1: PRESENTATION LAYER (React SPA)                     |
|  Login (JWT) | Signal Dashboard | Drug-Event Detail | Label RAG Chat | Review UI  |
+-----------------------------------------+-----------------------------------------+
                                          | REST / JSON (Bearer JWT)
+-----------------------------------------v-----------------------------------------+
|                    TIER 2: APPLICATION LAYER (FastAPI + Pydantic)                 |
|  /auth/login | /signals | /stats/{drug}/{event} | /chat | /assessments/* | /audit |
|  Server-Side RBAC (401/403) | Structured JSON Logging | Global Exception Handler  |
+--------------------+------------------------------------+-------------------------+
                     | SQLAlchemy + pgvector              | LangGraph + Ollama
+--------------------v--------------------+ +-------------v-------------------------+
|   TIER 3A: DATA & STORAGE LAYER         | |   TIER 3B: GENERATIVE & AGENTIC AI    |
|   PostgreSQL 16 + pgvector (384-d)      | |   - Section-Aware Semantic RAG        |
|   Medallion Delta (Bronze/Silver/Gold)  | |   - Bounded 4-Tool Assessment Agent   |
|   5 Automated DQ Checks + Audit Log     | |   - Deterministic Refusal Guardrails  |
+-----------------------------------------+ +---------------------------------------+
```
