"""Tiny additive migration: add columns that exist in the models but not yet in the database.

create_all() creates missing tables but never adds columns to existing ones, so a deployed database
would break when a model gains a field. This only ever adds nullable/defaulted columns.
"""

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.sql.sqltypes import Boolean, Integer

from .models import Base

log = logging.getLogger(__name__)


def add_missing_columns(engine: Engine) -> list[str]:
    added: list[str] = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(engine.dialect)
                if isinstance(col.type, Boolean):
                    default = " DEFAULT FALSE" if engine.dialect.name == "postgresql" else " DEFAULT 0"
                elif isinstance(col.type, Integer):
                    default = " DEFAULT 0"
                elif "CHAR" in ddl.upper() or "TEXT" in ddl.upper():
                    default = " DEFAULT ''"
                else:
                    default = ""
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}{default}'))
                added.append(f"{table.name}.{col.name}")
    if added:
        log.info("Added columns: %s", ", ".join(added))
    return added


def fix_postgres_sequences(engine: Engine) -> None:
    """Rows that were inserted with an explicit id leave the serial counter behind; move it past them."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in ("business_profile", "leads"):
            conn.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {table}), 1))"
                )
            )
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_leads_user_id ON leads (user_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_business_profile_user_id ON business_profile (user_id)"))
