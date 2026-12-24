"""
Creates pgvector extension and all SignalScope tables from scratch idempotently.
"""

from __future__ import annotations

from sqlalchemy import text

from backend.app.db.models import Base
from backend.app.db.session import engine


def init_database() -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_database()
