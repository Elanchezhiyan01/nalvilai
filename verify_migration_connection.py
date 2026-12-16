"""
Phase 7D Read-Only Production Connection Verifier.

Verifies that neondb_owner credentials can connect to the intended Neon
production endpoint and database in read-only mode without modifying any
schema, roles, data, or .env files.
"""

import getpass
import os
import sys
from urllib.parse import urlparse

import psycopg

EXPECTED_DATABASE_NAME = "neondb"
EXPECTED_ROLE_NAME = "neondb_owner"
IDENTITY_QUERY = """
SELECT
    session_user,
    current_user,
    current_database(),
    inet_server_addr()::text;
"""


def get_expected_host():
    """Read non-secret MIGRATION_EXPECTED_HOST, failing closed if missing."""
    expected_host = (os.getenv("MIGRATION_EXPECTED_HOST") or "").strip().lower()
    if not expected_host:
        raise ValueError(
            "MIGRATION_EXPECTED_HOST environment variable is required."
        )
    return expected_host


def validate_connection_hostname(conn_str, expected_host):
    """Validate URL hostname against expected_host without exposing credentials."""
    if not conn_str or not conn_str.strip():
        raise ValueError("Connection string input must not be empty.")
    actual_host = (urlparse(conn_str).hostname or "").strip().lower()
    if not actual_host or actual_host != expected_host:
        raise RuntimeError(
            f"SECURITY ABORT: Connection hostname '{actual_host or '<missing>'}' "
            f"does not match MIGRATION_EXPECTED_HOST '{expected_host}'."
        )
    return actual_host


def verify_connection(conn, expected_host):
    """Execute read-only identity query and verify role, database, and host."""
    actual_host = (getattr(conn.info, "host", None) or "").strip().lower()
    if not actual_host or actual_host != expected_host:
        raise RuntimeError(
            f"SECURITY ABORT: Actual connected host '{actual_host or '<missing>'}' "
            f"does not match MIGRATION_EXPECTED_HOST '{expected_host}'."
        )

    conn.read_only = True
    with conn.transaction(force_rollback=True):
        with conn.cursor() as cur:
            cur.execute(IDENTITY_QUERY)
            row = cur.fetchone()
            if not row or len(row) != 4:
                raise RuntimeError("SECURITY ABORT: Unexpected identity query result.")
            sess_user, curr_user, db_name, server_addr = row

    if sess_user != EXPECTED_ROLE_NAME or curr_user != EXPECTED_ROLE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: Expected '{EXPECTED_ROLE_NAME}' "
            f"(got session_user={sess_user}, current_user={curr_user})."
        )
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: Expected database '{EXPECTED_DATABASE_NAME}' (got '{db_name}')."
        )

    return {
        "session_user": sess_user,
        "current_user": curr_user,
        "current_database": db_name,
        "host": actual_host,
        "inet_server_addr": server_addr,
    }


def main():
    conn_str = None
    conn = None
    try:
        expected_host = get_expected_host()
        conn_str = getpass.getpass("Enter MIGRATION_DATABASE_URL (masked): ")
        validate_connection_hostname(conn_str, expected_host)

        conn = psycopg.connect(conn_str, autocommit=False)
        conn_str = None
        info = verify_connection(conn, expected_host)

        print("PASS: Read-only production connection verified.")
        print(f"  session_user:     {info['session_user']}")
        print(f"  current_user:     {info['current_user']}")
        print(f"  current_database: {info['current_database']}")
        print(f"  host:             {info['host']}")
        print(f"  inet_server_addr: {info['inet_server_addr']}")
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        conn_str = None
        conn = None


if __name__ == "__main__":
    main()
