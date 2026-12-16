"""
Phase 6C Database Migration Runner.

Applies migrations/002_normalize_schema.sql with:
- Advisory transactional locking (pg_advisory_xact_lock)
- Schema migration ledger tracking (public.schema_migrations)
- PostgreSQL server version verification (>= 15 for UNIQUE NULLS NOT DISTINCT)
- Role and ownership isolation audit (crop_market_admin vs crop_pipeline_app)
- Full catalog pre-flight validation of existing/legacy tables
"""

import argparse
import logging
import os
import sys
from urllib.parse import urlparse

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

MIGRATION_VERSION = "002_normalize_schema"
MIGRATION_DESCRIPTION = (
    "Normalized public.markets and public.prices with role-based trigger protection."
)
ADVISORY_LOCK_ID = 72683920194857281

EXPECTED_LEGACY_PRICES_COLS = {
    "id":            ("bigint", True),
    "arrival_date":  ("date", True),
    "state":         ("text", False),
    "district":      ("text", False),
    "market":        ("text", True),
    "commodity":     ("text", True),
    "min_price":     ("numeric", False),
    "max_price":     ("numeric", False),
    "modal_price":   ("numeric", False),
    "unit":          ("text", False),
    "distance_km":   ("double precision", False),
    "net_price":     ("numeric", False),
    "pct_change_7d": ("double precision", False),
}

EXPECTED_LEGACY_INDEXES = {
    "prices_pkey",
    "prices_arrival_date_market_commodity_key",
    "idx_prices_commodity",
    "idx_prices_market",
    "idx_prices_arrival_date",
}


EXPECTED_DATABASE_NAME = "neondb"


def get_expected_migration_host():
    """Return explicitly configured non-secret target endpoint hostname, failing closed if missing."""
    expected_host = (os.getenv("MIGRATION_EXPECTED_HOST") or "").strip().lower()
    if not expected_host:
        raise ValueError(
            "MIGRATION_EXPECTED_HOST environment variable is required to verify "
            "the target Neon endpoint before migration."
        )
    return expected_host


def get_migration_connection():
    """Connect using MIGRATION_DATABASE_URL only (never MARKET_ADMIN_DATABASE_URL or DATABASE_URL)."""
    migration_url = os.getenv("MIGRATION_DATABASE_URL")
    if not migration_url:
        raise ValueError(
            "MIGRATION_DATABASE_URL environment variable is required for migrations. "
            "Administrative credentials must not be stored in the routine pipeline .env."
        )
    expected_host = get_expected_migration_host()
    actual_host = (urlparse(migration_url).hostname or "").strip().lower()
    if not actual_host or actual_host != expected_host:
        raise RuntimeError(
            f"SECURITY ABORT: MIGRATION_DATABASE_URL endpoint host '{actual_host or '<missing>'}' "
            f"does not match MIGRATION_EXPECTED_HOST '{expected_host}'."
        )
    return psycopg.connect(migration_url)


def verify_migration_identity(cur, actual_host=None):
    """Enforce neondb_owner identity, neondb database, and expected endpoint hostname."""
    expected_host = get_expected_migration_host()
    norm_host = (actual_host or "").strip().lower()
    if not norm_host or norm_host != expected_host:
        raise RuntimeError(
            f"SECURITY ABORT: Connected endpoint host '{norm_host or '<missing>'}' "
            f"does not match MIGRATION_EXPECTED_HOST '{expected_host}'."
        )

    cur.execute("SELECT session_user, current_user, current_database();")
    sess_user, curr_user, db_name = cur.fetchone()
    if sess_user != "neondb_owner" or curr_user != "neondb_owner":
        raise RuntimeError(
            f"SECURITY ABORT: migrate.py must authenticate strictly as 'neondb_owner' "
            f"(got session_user={sess_user}, current_user={curr_user})."
        )
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: migrate.py must execute against database '{EXPECTED_DATABASE_NAME}' "
            f"(got '{db_name}')."
        )


def inspect_table_catalog(cur, schema_name, table_name):
    """
    Inspect exact columns, PostgreSQL types, nullability, defaults,
    constraints (PK/UNIQUE/CHECK/FK), indexes, triggers, and row count.
    """
    cur.execute(
        """
        SELECT
            a.attname,
            pg_catalog.format_type(a.atttypid, a.atttypmod),
            a.attnotnull,
            pg_catalog.pg_get_expr(d.adbin, d.adrelid)
        FROM pg_catalog.pg_attribute a
        LEFT JOIN pg_catalog.pg_attrdef d
            ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
          AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum;
        """,
        (schema_name, table_name),
    )
    columns = {
        r[0]: {"type": r[1], "not_null": r[2], "default": r[3]}
        for r in cur.fetchall()
    }

    cur.execute(
        """
        SELECT c.conname, c.contype, pg_catalog.pg_get_constraintdef(c.oid, true)
        FROM pg_catalog.pg_constraint c
        JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
        JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = %s AND t.relname = %s;
        """,
        (schema_name, table_name),
    )
    constraints = {r[0]: {"type": r[1], "def": r[2]} for r in cur.fetchall()}

    cur.execute(
        """
        SELECT indexname, indexdef
        FROM pg_catalog.pg_indexes
        WHERE schemaname = %s AND tablename = %s;
        """,
        (schema_name, table_name),
    )
    indexes = {r[0]: r[1] for r in cur.fetchall()}

    cur.execute(
        """
        SELECT tg.tgname
        FROM pg_catalog.pg_trigger tg
        JOIN pg_catalog.pg_class c ON c.oid = tg.tgrelid
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s AND NOT tg.tgisinternal;
        """,
        (schema_name, table_name),
    )
    triggers = [r[0] for r in cur.fetchall()]

    cur.execute(
        sql.SQL("SELECT COUNT(*) FROM {}.{};").format(
            sql.Identifier(schema_name),
            sql.Identifier(table_name),
        )
    )
    row_count = cur.fetchone()[0]

    return {
        "columns": columns,
        "constraints": constraints,
        "indexes": indexes,
        "triggers": triggers,
        "row_count": row_count,
    }


def verify_roles_and_ownership(cur):
    """
    Validate exact attributes, memberships, privilege isolation, and object
    ownership for all approved Phase 6C roles before applying the migration.
    Aborts immediately if any existing role has unexpected attributes or memberships.
    """
    cur.execute(
        """
        SELECT
            r.rolname,
            r.rolcanlogin,
            r.rolinherit,
            r.rolsuper,
            r.rolcreaterole,
            r.rolcreatedb,
            r.rolreplication,
            r.rolbypassrls,
            has_schema_privilege(r.rolname, 'public', 'CREATE')
        FROM pg_catalog.pg_roles r
        WHERE r.rolname IN ('neondb_owner', 'crop_market_admin', 'crop_admin_operator', 'crop_pipeline_app');
        """
    )
    role_attrs = {
        r[0]: {
            "rolcanlogin": r[1],
            "rolinherit": r[2],
            "rolsuper": r[3],
            "rolcreaterole": r[4],
            "rolcreatedb": r[5],
            "rolreplication": r[6],
            "rolbypassrls": r[7],
            "public_create": r[8],
        }
        for r in cur.fetchall()
    }

    for required in ("neondb_owner", "crop_market_admin", "crop_admin_operator", "crop_pipeline_app"):
        if required not in role_attrs:
            raise RuntimeError(f"ABORTING: Required role '{required}' does not exist.")

    cur.execute(
        """
        SELECT r.rolname, b.rolname, m.inherit_option, m.set_option, m.admin_option
        FROM pg_catalog.pg_auth_members m
        JOIN pg_catalog.pg_roles r ON r.oid = m.member
        JOIN pg_catalog.pg_roles b ON b.oid = m.roleid
        WHERE r.rolname IN ('neondb_owner', 'crop_market_admin', 'crop_admin_operator', 'crop_pipeline_app')
        ORDER BY r.rolname, b.rolname;
        """
    )
    memberships = {
        "neondb_owner": [],
        "crop_market_admin": [],
        "crop_admin_operator": [],
        "crop_pipeline_app": [],
    }
    for member, target_role, inh, set_opt, adm in cur.fetchall():
        memberships.setdefault(member, []).append((target_role, inh, set_opt, adm))

    # Exact approved specifications for non-owner roles
    expected_specs = {
        "crop_market_admin": {
            "attrs": {
                "rolcanlogin": False,
                "rolsuper": False,
                "rolcreaterole": False,
                "rolcreatedb": False,
                "rolreplication": False,
                "rolbypassrls": False,
                "public_create": False,
            },
            "memberships": [],
        },
        "crop_admin_operator": {
            "attrs": {
                "rolcanlogin": True,
                "rolinherit": True,
                "rolsuper": False,
                "rolcreaterole": False,
                "rolcreatedb": False,
                "rolreplication": False,
                "rolbypassrls": False,
                "public_create": False,
            },
            "memberships": [("crop_market_admin", True, True, False)],
        },
        "crop_pipeline_app": {
            "attrs": {
                "rolcanlogin": True,
                "rolinherit": True,
                "rolsuper": False,
                "rolcreaterole": False,
                "rolcreatedb": False,
                "rolreplication": False,
                "rolbypassrls": False,
                "public_create": False,
            },
            "memberships": [],
        },
    }

    for role_name, spec in expected_specs.items():
        actual_attrs = role_attrs[role_name]
        for attr_key, exp_val in spec["attrs"].items():
            if actual_attrs[attr_key] != exp_val:
                raise RuntimeError(
                    f"SECURITY VIOLATION: Role '{role_name}' has unexpected {attr_key}="
                    f"{actual_attrs[attr_key]} (expected {exp_val})."
                )
        if memberships[role_name] != spec["memberships"]:
            raise RuntimeError(
                f"SECURITY VIOLATION: Role '{role_name}' has unexpected memberships "
                f"{memberships[role_name]} (expected {spec['memberships']})."
            )

    # neondb_owner must remain migration owner only:
    # PostgreSQL 16+ CREATEROLE automatically records an ADMIN-only row
    # (inherit=False, set=False, admin=True) for roles created by neondb_owner.
    # Reject any inherited (USAGE) or activatable (SET) crop_market_admin capability,
    # as well as any unexpected memberships on neondb_owner.
    cur.execute(
        """
        SELECT
            pg_has_role('neondb_owner', 'crop_market_admin', 'USAGE'),
            pg_has_role('neondb_owner', 'crop_market_admin', 'SET');
        """
    )
    owner_has_usage, owner_can_set = cur.fetchone()
    if owner_has_usage or owner_can_set:
        raise RuntimeError(
            "SECURITY VIOLATION: Migration owner 'neondb_owner' must not hold "
            f"crop_market_admin USAGE or SET capability (usage={owner_has_usage}, set={owner_can_set})."
        )

    for target_role, inh, set_opt, adm in memberships["neondb_owner"]:
        if target_role in ("crop_market_admin", "crop_admin_operator", "crop_pipeline_app"):
            if inh or set_opt:
                raise RuntimeError(
                    f"SECURITY VIOLATION: Migration owner 'neondb_owner' holds unexpected "
                    f"privilege option on '{target_role}' (inherit={inh}, set={set_opt}, admin={adm})."
                )
        elif target_role != "neon_superuser":
            raise RuntimeError(
                f"SECURITY VIOLATION: Migration owner 'neondb_owner' holds unexpected "
                f"membership '{target_role}' (inherit={inh}, set={set_opt}, admin={adm})."
            )

    cur.execute(
        """
        SELECT pg_catalog.pg_get_userbyid(nspowner)
        FROM pg_catalog.pg_namespace WHERE nspname = 'public';
        """
    )
    public_owner = cur.fetchone()[0]
    if public_owner in ("crop_pipeline_app", "crop_market_admin", "crop_admin_operator"):
        raise RuntimeError(f"SECURITY VIOLATION: Non-owner role '{public_owner}' owns schema public.")

    # Ensure unprivileged/non-migration roles do not own existing tables or trigger functions
    cur.execute(
        """
        SELECT tablename, tableowner FROM pg_catalog.pg_tables
        WHERE schemaname = 'public' AND tablename IN ('markets', 'prices');
        """
    )
    for tbl, owner in cur.fetchall():
        if owner in ("crop_pipeline_app", "crop_market_admin", "crop_admin_operator"):
            raise RuntimeError(f"SECURITY VIOLATION: Role '{owner}' owns public.{tbl}.")

    cur.execute(
        """
        SELECT p.proname, pg_catalog.pg_get_userbyid(p.proowner)
        FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname IN ('protect_verified_markets', 'protect_verified_markets_truncate');
        """
    )
    for fn, owner in cur.fetchall():
        if owner in ("crop_pipeline_app", "crop_market_admin", "crop_admin_operator"):
            raise RuntimeError(f"SECURITY VIOLATION: Role '{owner}' owns function public.{fn}.")

    logging.info("Pre-migration exact role specification and ownership audit passed.")


def preflight_and_prepare(cur):
    """
    Validate any untracked public.markets or trigger functions and verify
    the exact legacy public.prices schema before dropping it.
    """
    # 1. Refuse untracked public.markets or trigger functions
    cur.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'markets';
        """
    )
    if cur.fetchone():
        cur.execute("LOCK TABLE public.markets IN ACCESS EXCLUSIVE MODE;")
        cat = inspect_table_catalog(cur, "public", "markets")
        raise RuntimeError(
            f"ABORTING: Untracked public.markets already exists "
            f"(rows={cat['row_count']}, columns={list(cat['columns'].keys())}). "
            f"Refusing to bypass schema validation with CREATE TABLE IF NOT EXISTS."
        )

    cur.execute(
        """
        SELECT p.proname FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname IN ('protect_verified_markets', 'protect_verified_markets_truncate');
        """
    )
    existing_funcs = [r[0] for r in cur.fetchall()]
    if existing_funcs:
        raise RuntimeError(
            f"ABORTING: Untracked trigger function(s) already exist in public: {existing_funcs}."
        )

    # 2. Validate legacy public.prices if present
    cur.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'prices';
        """
    )
    if cur.fetchone():
        cur.execute("LOCK TABLE public.prices IN ACCESS EXCLUSIVE MODE;")
        cat = inspect_table_catalog(cur, "public", "prices")

        if set(cat["columns"].keys()) != set(EXPECTED_LEGACY_PRICES_COLS.keys()):
            raise RuntimeError(
                f"ABORTING: Legacy public.prices column mismatch: {set(cat['columns'].keys())}"
            )

        for col, (exp_type, exp_nn) in EXPECTED_LEGACY_PRICES_COLS.items():
            actual = cat["columns"][col]
            if actual["type"] != exp_type or actual["not_null"] != exp_nn:
                raise RuntimeError(
                    f"ABORTING: Legacy public.prices.{col} expected ({exp_type}, not_null={exp_nn}), "
                    f"found {actual}"
                )

        if "nextval" not in (cat["columns"]["id"]["default"] or ""):
            raise RuntimeError("ABORTING: Legacy public.prices.id missing sequence default.")
        if cat["columns"]["unit"]["default"] != "'per_quintal'::text":
            raise RuntimeError(
                f"ABORTING: Unexpected default on legacy public.prices.unit: {cat['columns']['unit']['default']}"
            )

        con_defs = {c["type"]: c["def"] for c in cat["constraints"].values()}
        if con_defs.get("p") != "PRIMARY KEY (id)":
            raise RuntimeError(f"ABORTING: Unexpected PK on legacy public.prices: {cat['constraints']}")
        if con_defs.get("u") != "UNIQUE (arrival_date, market, commodity)":
            raise RuntimeError(f"ABORTING: Unexpected UNIQUE on legacy public.prices: {cat['constraints']}")
        if any(c["type"] in ("c", "f") for c in cat["constraints"].values()):
            raise RuntimeError(f"ABORTING: Unexpected CHECK/FK constraints on legacy public.prices: {cat['constraints']}")
        if set(cat["indexes"].keys()) != EXPECTED_LEGACY_INDEXES:
            raise RuntimeError(f"ABORTING: Unexpected indexes on legacy public.prices: {set(cat['indexes'].keys())}")
        if cat["triggers"]:
            raise RuntimeError(f"ABORTING: Unexpected triggers on legacy public.prices: {cat['triggers']}")
        if cat["row_count"] != 0:
            raise RuntimeError(
                f"ABORTING: Legacy public.prices contains {cat['row_count']} records. "
                "Manual backup and approval required."
            )

        cur.execute("DROP TABLE public.prices;")
        logging.info("Validated empty legacy public.prices dropped cleanly.")


def verify_post_migration_state(cur):
    """
    Confirm exact least-privilege grants for crop_pipeline_app, crop_market_admin,
    and inherited crop_admin_operator, plus protection triggers after DDL execution.
    """
    cur.execute(
        """
        SELECT
            role_name,
            has_table_privilege(role_name, 'public.markets', 'SELECT'),
            has_table_privilege(role_name, 'public.markets', 'INSERT'),
            has_table_privilege(role_name, 'public.markets', 'UPDATE'),
            has_table_privilege(role_name, 'public.markets', 'DELETE'),
            has_table_privilege(role_name, 'public.markets', 'TRUNCATE'),
            has_table_privilege(role_name, 'public.prices', 'SELECT'),
            has_table_privilege(role_name, 'public.prices', 'INSERT'),
            has_table_privilege(role_name, 'public.prices', 'UPDATE'),
            has_table_privilege(role_name, 'public.prices', 'DELETE'),
            has_table_privilege(role_name, 'public.prices', 'TRUNCATE'),
            has_table_privilege(role_name, 'public.schema_migrations', 'SELECT'),
            has_sequence_privilege(role_name, 'public.prices_price_id_seq', 'USAGE'),
            has_sequence_privilege(role_name, 'public.markets_market_id_seq', 'USAGE')
        FROM (VALUES ('crop_pipeline_app'), ('crop_market_admin'), ('crop_admin_operator')) AS t(role_name);
        """
    )
    actual_acls = {row[0]: tuple(row[1:]) for row in cur.fetchall()}
    expected_acls = {
        "crop_pipeline_app":   (True, False, False, False, False, True, True,  False, False, False, True, True,  False),
        "crop_market_admin":   (True, True,  True,  False, False, True, False, False, False, False, True, False, True),
        "crop_admin_operator": (True, True,  True,  False, False, True, False, False, False, False, True, False, True),
    }
    if actual_acls != expected_acls:
        raise RuntimeError(f"Post-migration ACL verification failed: {actual_acls} != {expected_acls}")

    mkt_cat = inspect_table_catalog(cur, "public", "markets")
    if set(mkt_cat["triggers"]) != {"trg_protect_verified_markets", "trg_protect_verified_markets_truncate"}:
        raise RuntimeError(f"Expected market protection triggers missing: {mkt_cat['triggers']}")


def apply_migration(conn, sql_path="migrations/002_normalize_schema.sql"):
    """
    Execute migration 002 atomically under advisory lock and pre-flight validation.
    """
    if conn.autocommit:
        raise RuntimeError("Migration requires autocommit=False.")
    if conn.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError(
            f"Connection must be IDLE before migration (current: {conn.info.transaction_status.name})."
        )

    if not os.path.exists(sql_path):
        raise FileNotFoundError(f"Migration SQL file not found: {sql_path}")

    with conn.transaction():
        with conn.cursor() as cur:
            verify_migration_identity(cur, actual_host=getattr(conn.info, "host", None))
            cur.execute("SELECT pg_advisory_xact_lock(%s);", (ADVISORY_LOCK_ID,))
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.schema_migrations (
                    version VARCHAR(50) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    description TEXT NOT NULL
                );
                """
            )
            cur.execute(
                "SELECT 1 FROM public.schema_migrations WHERE version = %s;",
                (MIGRATION_VERSION,),
            )
            if cur.fetchone():
                logging.info(f"Migration '{MIGRATION_VERSION}' already applied. Skipping.")
                return False

            cur.execute("SELECT current_setting('server_version_num')::integer;")
            server_ver = cur.fetchone()[0]
            if server_ver < 150000:
                raise RuntimeError(
                    f"PostgreSQL >= 15.0 required for UNIQUE NULLS NOT DISTINCT (found {server_ver})."
                )

            verify_roles_and_ownership(cur)
            preflight_and_prepare(cur)

            with open(sql_path, "r", encoding="utf-8") as f:
                cur.execute(f.read())

            verify_post_migration_state(cur)

            cur.execute(
                "INSERT INTO public.schema_migrations (version, description) VALUES (%s, %s);",
                (MIGRATION_VERSION, MIGRATION_DESCRIPTION),
            )
            logging.info(f"Migration '{MIGRATION_VERSION}' applied and verified successfully.")
            return True


def main():
    parser = argparse.ArgumentParser(description="Apply Phase 6C database migration 002.")
    parser.add_argument("--sql", default="migrations/002_normalize_schema.sql", help="Path to migration SQL file.")
    args = parser.parse_args()

    try:
        with get_migration_connection() as conn:
            apply_migration(conn, sql_path=args.sql)
    except Exception as e:
        logging.error(f"Migration failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
