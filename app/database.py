from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is required. Configure a PostgreSQL connection for ОмскСпецТех."
        )
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


engine = create_engine(
    _database_url(),
    pool_pre_ping=True,
    pool_recycle=1800,
    future=True,
)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_extensions() -> None:
    from .models import Base

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE spetstech_users "
                "ADD COLUMN IF NOT EXISTS kpp VARCHAR(12) NOT NULL DEFAULT ''"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE spetstech_users "
                "ADD COLUMN IF NOT EXISTS legal_address VARCHAR(255) NOT NULL DEFAULT ''"
            )
        )
        for column, size in (
            ("company_name", 200),
            ("inn", 12),
            ("kpp", 12),
            ("legal_address", 255),
        ):
            connection.execute(
                text(
                    f"ALTER TABLE spetstech_orders "
                    f"ADD COLUMN IF NOT EXISTS {column} VARCHAR({size}) NOT NULL DEFAULT ''"
                )
            )
