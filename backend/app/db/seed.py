"""
Idempotent seed script for demo Safety Analyst and Safety Physician accounts.
"""

from __future__ import annotations

from sqlalchemy import select

from backend.app.core.security import hash_password
from backend.app.db.models import User
from backend.app.db.session import SessionLocal


def seed_demo_users() -> None:
    demo_accounts = [
        {
            "username": "analyst1",
            "full_name": "Deeksha Verma (Safety Analyst)",
            "role": "analyst",
            "password": "AnalystPassword123!",
        },
        {
            "username": "physician1",
            "full_name": "Dr. A. Sharma (Safety Physician)",
            "role": "physician",
            "password": "PhysicianPassword123!",
        },
    ]

    with SessionLocal() as db:
        for acc in demo_accounts:
            existing = db.scalar(select(User).where(User.username == acc["username"]))
            if existing is None:
                db.add(
                    User(
                        username=acc["username"],
                        full_name=acc["full_name"],
                        role=acc["role"],
                        hashed_password=hash_password(acc["password"]),
                        is_active=True,
                    )
                )
        db.commit()


if __name__ == "__main__":
    seed_demo_users()
