"""
Database setup and read-only schema inspection helper.

Updated for Phase 6C normalized architecture:
- Schema creation/migration is delegated to migrate.py (using MIGRATION_DATABASE_URL).
- Legacy single-table DDL creation is disabled so it cannot overwrite or mask
  the normalized public.markets + public.prices architecture.
"""

import logging
import os

from dotenv import load_dotenv
import psycopg
from psycopg import sql

from load import verify_routine_role
from migrate import apply_migration, get_migration_connection

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
load_dotenv()


def get_connection():
    """Load routine DATABASE_URL from .env for read-only schema inspection."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is missing in .env")
    return psycopg.connect(database_url)


def create_tables():
    """
    Delegate schema initialization to migrate.apply_migration() using
    the dedicated migration connection (MIGRATION_DATABASE_URL).
    """
    with get_migration_connection() as conn:
        apply_migration(conn)


def inspect_database(conn=None):
    """Inspect public.schema_migrations, public.markets, and public.prices as crop_pipeline_app."""
    logging.info("--- Inspecting Normalized PostgreSQL Database Schema ---")
    if conn is not None:
        with conn.cursor() as cur:
            verify_routine_role(cur)
            _run_inspect_queries(cur)
        return

    with get_connection() as owned_conn:
        owned_conn.autocommit = True
        with owned_conn.cursor() as cur:
            verify_routine_role(cur)
            _run_inspect_queries(cur)


def _run_inspect_queries(cur):
    cur.execute(
        """
        SELECT tablename FROM pg_catalog.pg_tables
        WHERE schemaname = 'public'
          AND tablename IN ('schema_migrations', 'markets', 'prices')
        ORDER BY tablename;
        """
    )
    tables = [r[0] for r in cur.fetchall()]
    logging.info(f"Present public tables: {tables}")

    for tbl in tables:
        cur.execute(
            sql.SQL("SELECT COUNT(*) FROM public.{};").format(
                sql.Identifier(tbl)
            )
        )
        cnt = cur.fetchone()[0]
        logging.info(f"Table public.{tbl}: {cnt} rows")


if __name__ == "__main__":
    inspect_database()
