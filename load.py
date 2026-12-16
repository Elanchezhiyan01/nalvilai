"""
Phase 6C Routine Historical Price Loader.

Connects as the least-privilege application role (crop_pipeline_app),
performs fail-closed pre-validation across all input records, resolves
market_ids via read-only composite natural key lookup, and inserts prices
idempotently with ON CONFLICT DO NOTHING inside one top-level transaction.
"""

import argparse
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
import logging
import math
import os
import sys
from urllib.parse import urlparse

import certifi
from dotenv import load_dotenv
import numpy as np
import pandas as pd
import psycopg
from psycopg.pq import TransactionStatus

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

ADVISORY_LOCK_ID = 72683920194857281
MAX_ABS_NUMERIC_12_2 = Decimal("9999999999.99")
EXPECTED_ROUTINE_HOST = "ep-soft-poetry-ax1qqbs9.c-4.us-east-2.aws.neon.tech"
EXPECTED_DATABASE_NAME = "neondb"


def get_trusted_ca_bundle():
    """Return and verify the certifi CA bundle path, failing closed if unavailable."""
    ca_path = certifi.where()
    if not ca_path or not os.path.isfile(ca_path) or not os.access(ca_path, os.R_OK):
        raise RuntimeError(
            f"SECURITY ABORT: Trusted CA bundle is unavailable or unreadable: {ca_path!r}"
        )
    return ca_path


def validate_routine_url(db_url):
    """Validate scheme, exact production host, and database name without exposing credentials."""
    cleaned = (db_url or "").strip()
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("postgresql", "postgres") or not cleaned.lower().startswith(f"{scheme}://"):
        raise ValueError("DATABASE_URL must start with 'postgresql://' or 'postgres://'.")
    actual_host = (parsed.hostname or "").strip().lower()
    if not actual_host or actual_host != EXPECTED_ROUTINE_HOST:
        raise RuntimeError(
            f"SECURITY ABORT: DATABASE_URL host '{actual_host or '<missing>'}' "
            f"does not match '{EXPECTED_ROUTINE_HOST}'."
        )
    db_name = (parsed.path or "").lstrip("/").strip()
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: DATABASE_URL database '{db_name or '<missing>'}' "
            f"does not match '{EXPECTED_DATABASE_NAME}'."
        )
    return cleaned


def get_connection():
    """Load routine DATABASE_URL from .env with verify-full TLS and host verification."""
    load_dotenv()
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise ValueError("DATABASE_URL not found in environment.")
    validated_url = validate_routine_url(db_url)
    ca_bundle = get_trusted_ca_bundle()
    conn = psycopg.connect(
        validated_url,
        sslmode="verify-full",
        sslrootcert=ca_bundle,
    )
    actual_host = (getattr(conn.info, "host", None) or "").strip().lower()
    if actual_host != EXPECTED_ROUTINE_HOST:
        try:
            conn.close()
        except Exception:
            pass
        raise RuntimeError(
            f"SECURITY ABORT: Connected host '{actual_host or '<missing>'}' "
            f"does not match '{EXPECTED_ROUTINE_HOST}'."
        )
    return conn


def clean_text(val):
    """Strip whitespace from text inputs; convert missing/blank values to None (SQL NULL)."""
    if val is None or val is pd.NA:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    s = str(val).strip()
    return s if s != "" else None


def clean_date(val):
    """Convert date representations to Python datetime.date for PostgreSQL DATE."""
    if val is None or val is pd.NA:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    try:
        dt = pd.to_datetime(val, errors="raise")
        if pd.isna(dt):
            return None
        return dt.date()
    except Exception as e:
        raise ValueError(f"Invalid arrival_date '{val}': {e}")


def clean_monetary_numeric(val, field_name="price", min_val=0, strictly_positive=False):
    """
    Validate and convert input to Decimal conforming strictly to NUMERIC(12,2)
    using context-independent tuple inspection (immune to Decimal context rounding).
    """
    if isinstance(val, (bool, np.bool_)):
        raise ValueError(f"{field_name}: Boolean value is not permitted as monetary numeric: {val}")

    if val is None or val is pd.NA:
        return None

    if isinstance(val, Decimal):
        if val.is_nan() or val.is_infinite():
            raise ValueError(f"{field_name}: Special Decimal value not permitted: {val}")
        d = val
    elif isinstance(val, str):
        s = val.strip()
        if s == "":
            return None
        if s.lower() in ("nan", "+nan", "-nan", "inf", "-inf", "+inf", "infinity", "-infinity", "+infinity"):
            raise ValueError(f"{field_name}: Special floating string not permitted: '{val}'")
        try:
            d = Decimal(s)
            if d.is_nan() or d.is_infinite():
                raise ValueError(f"{field_name}: String parsed to special non-finite Decimal: '{val}'")
        except InvalidOperation:
            raise ValueError(f"{field_name}: Invalid monetary numeric string: '{val}'")
    elif isinstance(val, (int, np.integer)):
        d = Decimal(int(val))
    elif isinstance(val, (float, np.floating)):
        if math.isinf(val) or np.isinf(val):
            raise ValueError(f"{field_name}: Floating-point infinity is not permitted: {val}")
        if math.isnan(val) or np.isnan(val):
            return None
        d = Decimal(str(val))
    elif pd.isna(val):
        return None
    else:
        raise ValueError(f"{field_name}: Unsupported numeric type: {type(val)}")

    sign, digits, exp = d.as_tuple()

    if all(dig == 0 for dig in digits):
        d_clean = Decimal("0")
    else:
        first_nz = 0
        while first_nz < len(digits) and digits[first_nz] == 0:
            first_nz += 1
        last_nz = len(digits) - 1
        while last_nz > first_nz and digits[last_nz] == 0:
            last_nz -= 1

        eff_digits = digits[first_nz : last_nz + 1]
        stripped_trailing = (len(digits) - 1) - last_nz
        eff_exp = exp + stripped_trailing

        effective_scale = -eff_exp if eff_exp < 0 else 0
        effective_int_digits = (len(eff_digits) + eff_exp) if eff_exp >= 0 else max(0, len(eff_digits) + eff_exp)

        if effective_scale > 2:
            raise ValueError(
                f"{field_name}: Effective decimal scale ({effective_scale}) exceeds "
                f"NUMERIC(12,2) limit of 2 decimal places: '{val}'"
            )
        if effective_int_digits > 10:
            raise ValueError(
                f"{field_name}: Effective integer digits ({effective_int_digits}) exceed "
                f"NUMERIC(12,2) limit of 10 integer digits (max 9999999999.99): '{val}'"
            )

        if eff_exp > 0:
            d_clean = Decimal((sign, eff_digits + (0,) * eff_exp, 0))
        else:
            d_clean = Decimal((sign, eff_digits, eff_exp))

        if d_clean.copy_abs() > MAX_ABS_NUMERIC_12_2:
            raise ValueError(
                f"{field_name}: Magnitude exceeds NUMERIC(12,2) limit (max 9999999999.99): '{val}'"
            )

    if strictly_positive and d_clean <= 0:
        raise ValueError(f"{field_name}: Value must be strictly positive (> 0), got: {d_clean}")
    if not strictly_positive and min_val is not None and d_clean < min_val:
        raise ValueError(f"{field_name}: Value must be >= {min_val}, got: {d_clean}")

    return d_clean


def prepare_price_records(prices_csv, batch_id):
    """
    Read and fail-closed validate all rows from processed_prices.csv in memory
    before opening any database transaction.
    """
    if not batch_id or not str(batch_id).strip():
        raise ValueError("An explicit, non-empty batch_id is required for source_batch provenance.")
    batch_id = str(batch_id).strip()

    if not os.path.exists(prices_csv):
        raise FileNotFoundError(f"Input CSV not found: {prices_csv}")

    df = pd.read_csv(prices_csv)
    baseline_required_cols = [
        "state", "district", "market", "commodity", "variety", "grade",
        "arrival_date", "min_price", "max_price", "modal_price",
    ]
    mapped_required_cols = [
        "source_state", "source_district", "source_market",
        "target_state", "target_district", "target_market", "target_market_id",
        "commodity", "variety", "grade",
        "arrival_date", "min_price", "max_price", "modal_price", "batch_id",
    ]
    mapped_marker_cols = {
        "source_state", "source_district", "source_market",
        "target_state", "target_district", "target_market", "target_market_id", "batch_id",
    }

    is_mapped_mode = any(c in df.columns for c in mapped_marker_cols)
    if is_mapped_mode:
        missing_cols = [c for c in mapped_required_cols if c not in df.columns]
        if missing_cols:
            raise ValueError(f"Partial mapped CSV rejected: missing required mapped columns {missing_cols}")
        input_mode = "mapped"
    else:
        missing_cols = [c for c in baseline_required_cols if c not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required CSV columns: {missing_cols}")
        input_mode = "baseline"

    total_input = len(df)
    validated_records = []
    seen_keys = set()
    errors = []
    variety_ws_changed = 0
    grade_ws_changed = 0

    for idx, row in df.iterrows():
        commodity = clean_text(row.get("commodity"))
        raw_variety = row.get("variety")
        raw_grade = row.get("grade")
        variety = clean_text(raw_variety)
        grade = clean_text(raw_grade)

        if raw_variety is not None and not pd.isna(raw_variety) and str(raw_variety) != (variety or ""):
            variety_ws_changed += 1
        if raw_grade is not None and not pd.isna(raw_grade) and str(raw_grade) != (grade or ""):
            grade_ws_changed += 1

        if is_mapped_mode:
            row_batch_id = clean_text(row.get("batch_id"))
            if row_batch_id != batch_id:
                errors.append(f"Row {idx}: CSV batch_id '{row_batch_id}' does not match expected '{batch_id}'")
                continue
            target_state = clean_text(row.get("target_state"))
            target_district = clean_text(row.get("target_district"))
            target_market = clean_text(row.get("target_market"))
            raw_tmid = row.get("target_market_id")
            try:
                if raw_tmid is None or pd.isna(raw_tmid):
                    raise ValueError("missing target_market_id")
                target_market_id = int(raw_tmid)
                if target_market_id <= 0:
                    raise ValueError("target_market_id must be positive")
            except (ValueError, TypeError):
                errors.append(f"Row {idx}: Invalid target_market_id '{raw_tmid}'")
                continue
            if not target_state or not target_district or not target_market:
                errors.append(f"Row {idx}: Missing mandatory target market identity ({target_state}, {target_district}, {target_market})")
                continue
            market_key = (target_state, target_district, target_market)
        else:
            state = clean_text(row.get("state"))
            district = clean_text(row.get("district"))
            market_name = clean_text(row.get("market"))
            if not state or not district or not market_name:
                errors.append(f"Row {idx}: Missing mandatory market identity ({state}, {district}, {market_name})")
                continue
            target_market_id = None
            market_key = (state, district, market_name)
        if not commodity:
            errors.append(f"Row {idx}: Missing mandatory commodity")
            continue

        try:
            arrival_date = clean_date(row.get("arrival_date"))
            if arrival_date is None:
                raise ValueError("arrival_date is missing")
        except ValueError as e:
            errors.append(f"Row {idx}: {e}")
            continue

        comp_key = (arrival_date, market_key, commodity, variety, grade)
        if comp_key in seen_keys:
            errors.append(f"Row {idx}: Duplicate composite price key {comp_key}")
            continue
        seen_keys.add(comp_key)

        try:
            p_min = clean_monetary_numeric(row.get("min_price"), "min_price", min_val=0, strictly_positive=False)
            p_max = clean_monetary_numeric(row.get("max_price"), "max_price", min_val=0, strictly_positive=False)
            p_mod = clean_monetary_numeric(row.get("modal_price"), "modal_price", min_val=0, strictly_positive=True)
            if p_mod is None:
                raise ValueError("modal_price cannot be NULL")
            if p_min is not None and p_max is not None and p_min > p_max:
                raise ValueError(f"min_price ({p_min}) > max_price ({p_max})")
            if p_min is not None and p_mod < p_min:
                raise ValueError(f"modal_price ({p_mod}) < min_price ({p_min})")
            if p_max is not None and p_mod > p_max:
                raise ValueError(f"modal_price ({p_mod}) > max_price ({p_max})")
        except ValueError as e:
            errors.append(f"Row {idx}: {e}")
            continue

        validated_records.append({
            "market_key": market_key,
            "target_market_id": target_market_id,
            "arrival_date": arrival_date,
            "commodity": commodity,
            "variety": variety,
            "grade": grade,
            "min_price": p_min,
            "max_price": p_max,
            "modal_price": p_mod,
            "source_batch": batch_id,
        })

    if errors:
        sample = "\n".join(f" - {e}" for e in errors[:10])
        raise ValueError(
            f"ABORTING BASELINE LOAD: Pre-validation failed with {len(errors)} error(s) "
            f"across {total_input} rows. Zero records inserted:\n{sample}"
        )

    summary = {
        "input_mode": input_mode,
        "total_input": total_input,
        "validated": len(validated_records),
        "variety_ws_changed": variety_ws_changed,
        "grade_ws_changed": grade_ws_changed,
    }
    logging.info(
        f"In-memory pre-validation passed: {total_input} records validated, 0 rejected. "
        f"Whitespace normalization affected {variety_ws_changed} variety rows and {grade_ws_changed} grade rows."
    )
    return validated_records, summary


def verify_routine_role(cur):
    """
    Enforce that load.py authenticates strictly as crop_pipeline_app against neondb
    with zero superuser, replication, admin, or unexpected role memberships.
    """
    cur.execute("SELECT current_database();")
    db_row = cur.fetchone()
    db_name = db_row[0] if db_row else None
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: load.py must execute against database '{EXPECTED_DATABASE_NAME}' "
            f"(got '{db_name}')."
        )

    cur.execute(
        """
        SELECT
            session_user,
            current_user,
            r.rolsuper,
            r.rolcreaterole,
            r.rolcreatedb,
            r.rolreplication,
            r.rolbypassrls,
            CASE
                WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'neon_superuser')
                THEN pg_has_role(session_user, 'neon_superuser', 'MEMBER')
                     OR pg_has_role(current_user, 'neon_superuser', 'MEMBER')
                ELSE FALSE
            END,
            CASE
                WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'pg_read_all_data')
                THEN pg_has_role(session_user, 'pg_read_all_data', 'MEMBER')
                     OR pg_has_role(current_user, 'pg_read_all_data', 'MEMBER')
                ELSE FALSE
            END,
            CASE
                WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'pg_write_all_data')
                THEN pg_has_role(session_user, 'pg_write_all_data', 'MEMBER')
                     OR pg_has_role(current_user, 'pg_write_all_data', 'MEMBER')
                ELSE FALSE
            END,
            CASE
                WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'crop_market_admin')
                THEN pg_has_role(session_user, 'crop_market_admin', 'MEMBER')
                     OR pg_has_role(current_user, 'crop_market_admin', 'MEMBER')
                ELSE FALSE
            END,
            EXISTS (
                SELECT 1
                FROM pg_catalog.pg_auth_members m
                JOIN pg_catalog.pg_roles rm ON rm.oid = m.member
                WHERE rm.rolname IN (session_user, current_user)
            )
        FROM pg_catalog.pg_roles r
        WHERE r.rolname = session_user;
        """
    )
    row = cur.fetchone()
    if not row:
        raise RuntimeError("SECURITY ABORT: Unable to resolve authenticated session_user in pg_roles.")
    (
        sess_user,
        curr_user,
        is_super,
        is_createrole,
        is_createdb,
        is_replication,
        is_bypassrls,
        is_neon_super,
        is_read_all,
        is_write_all,
        is_admin,
        has_unexpected_membership,
    ) = row

    if sess_user != "crop_pipeline_app" or curr_user != "crop_pipeline_app":
        raise RuntimeError(
            f"SECURITY ABORT: load.py must authenticate strictly as 'crop_pipeline_app' "
            f"(got session_user={sess_user}, current_user={curr_user})."
        )
    if (
        is_super
        or is_createrole
        or is_createdb
        or is_replication
        or is_bypassrls
        or is_neon_super
        or is_read_all
        or is_write_all
        or is_admin
        or has_unexpected_membership
    ):
        raise RuntimeError(
            f"SECURITY ABORT: crop_pipeline_app holds unexpected elevated privileges or memberships "
            f"(super={is_super}, createrole={is_createrole}, createdb={is_createdb}, "
            f"replication={is_replication}, bypassrls={is_bypassrls}, "
            f"neon_superuser={is_neon_super}, read_all={is_read_all}, "
            f"write_all={is_write_all}, crop_market_admin={is_admin}, "
            f"has_unexpected_membership={has_unexpected_membership})."
        )


def validate_batch_manifest(manifest_path, prices_csv, batch_id, expected_record_count):
    """Verify manifest completeness, counts, batch_id, and processed CSV SHA-256."""
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"Manifest file not found: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    if manifest.get("batch_id") != batch_id:
        raise ValueError(
            f"Manifest batch_id '{manifest.get('batch_id')}' does not match requested '{batch_id}'."
        )
    if manifest.get("complete") is not True:
        raise ValueError("ABORTING: Manifest is not marked complete=True.")
    if manifest.get("transformation_complete") is not True:
        raise ValueError("ABORTING: Manifest is not marked transformation_complete=True.")
    if manifest.get("fetched_records") != manifest.get("api_total"):
        raise ValueError(
            f"ABORTING: Manifest fetched_records ({manifest.get('fetched_records')}) != "
            f"api_total ({manifest.get('api_total')})."
        )
    if manifest.get("processed_record_count") != expected_record_count:
        raise ValueError(
            f"ABORTING: Manifest processed_record_count ({manifest.get('processed_record_count')}) != "
            f"CSV record count ({expected_record_count})."
        )

    h = hashlib.sha256()
    with open(prices_csv, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual_sha = h.hexdigest()
    if actual_sha != manifest.get("processed_file_sha256"):
        raise ValueError(
            "ABORTING: Processed CSV SHA-256 does not match manifest processed_file_sha256."
        )


def load_data(conn, prices_csv="data/processed_prices.csv", batch_id=None, test_mode=True, manifest_path=None):
    """
    Top-level transactional orchestration for routine price loading.
    - test_mode=True by default (requires explicit test_mode=False for commit).
    - Requires IDLE connection with autocommit=False.
    - Never inserts, updates, deletes, or truncates public.markets.
    """
    if conn.autocommit:
        raise RuntimeError("load_data() requires a connection with autocommit=False.")
    if conn.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError(
            f"Connection must be IDLE before starting top-level transaction "
            f"(current status: {conn.info.transaction_status.name})."
        )

    validated_records, summary = prepare_price_records(prices_csv, batch_id)
    if batch_id != "tamil_nadu_20260910_baseline" and not manifest_path:
        raise ValueError(
            f"ABORTING: Newly extracted batch '{batch_id}' requires --manifest for completeness and hash verification."
        )
    if manifest_path:
        validate_batch_manifest(manifest_path, prices_csv, batch_id, len(validated_records))

    insert_price_sql = """
    INSERT INTO public.prices (
        market_id, arrival_date, commodity, variety, grade,
        min_price, max_price, modal_price, source_batch
    ) VALUES (
        %(market_id)s, %(arrival_date)s, %(commodity)s, %(variety)s, %(grade)s,
        %(min_price)s, %(max_price)s, %(modal_price)s, %(source_batch)s
    )
    ON CONFLICT (arrival_date, market_id, commodity, variety, grade)
    DO NOTHING;
    """

    with conn.transaction(force_rollback=test_mode):
        if conn.info.transaction_status != TransactionStatus.INTRANS:
            raise RuntimeError("Expected active transaction inside conn.transaction().")

        with conn.cursor() as cur:
            verify_routine_role(cur)

            # 1. Shared advisory transaction lock
            cur.execute("SELECT pg_advisory_xact_lock(%s);", (ADVISORY_LOCK_ID,))

            # 2. Consistent table lock order (markets -> prices) using routine ACL levels
            cur.execute("LOCK TABLE public.markets IN ACCESS SHARE MODE;")
            cur.execute("LOCK TABLE public.prices IN ROW EXCLUSIVE MODE;")

            # 3. Resolve / validate market_ids via read-only lookup
            if summary["input_mode"] == "mapped":
                distinct_targets = {
                    (rec["target_market_id"], rec["market_key"][0], rec["market_key"][1], rec["market_key"][2])
                    for rec in validated_records
                }
                target_ids = sorted({t[0] for t in distinct_targets})
                cur.execute(
                    """
                    SELECT market_id, state, district, market_name, verification_status, latitude, longitude
                    FROM public.markets
                    WHERE market_id = ANY(%s);
                    """,
                    (target_ids,),
                )
                db_markets = {r[0]: r[1:] for r in cur.fetchall()}

                for t_id, t_state, t_dist, t_mkt in sorted(distinct_targets):
                    if t_id not in db_markets:
                        raise ValueError(f"ABORTING: target_market_id {t_id} does not exist in public.markets.")
                    db_state, db_dist, db_mkt, v_status, lat, lon = db_markets[t_id]
                    if db_state != t_state:
                        raise ValueError(f"ABORTING: target_market_id {t_id} state mismatch (expected '{t_state}', got '{db_state}').")
                    if db_dist != t_dist:
                        raise ValueError(f"ABORTING: target_market_id {t_id} district mismatch (expected '{t_dist}', got '{db_dist}').")
                    if db_mkt != t_mkt:
                        raise ValueError(f"ABORTING: target_market_id {t_id} market_name mismatch (expected '{t_mkt}', got '{db_mkt}').")
                    if v_status != "verified":
                        raise ValueError(f"ABORTING: target_market_id {t_id} is not verified (status='{v_status}').")
                    if lat is None or lon is None:
                        raise ValueError(f"ABORTING: target_market_id {t_id} is missing coordinates.")

                db_records = [
                    {
                        "market_id": rec["target_market_id"],
                        "arrival_date": rec["arrival_date"],
                        "commodity": rec["commodity"],
                        "variety": rec["variety"],
                        "grade": rec["grade"],
                        "min_price": rec["min_price"],
                        "max_price": rec["max_price"],
                        "modal_price": rec["modal_price"],
                        "source_batch": rec["source_batch"],
                    }
                    for rec in validated_records
                ]
            else:
                cur.execute("SELECT state, district, market_name, market_id FROM public.markets;")
                market_map = {(r[0], r[1], r[2]): r[3] for r in cur.fetchall()}

                unmapped = sorted({rec["market_key"] for rec in validated_records if rec["market_key"] not in market_map})
                if unmapped:
                    raise ValueError(
                        f"ABORTING: {len(unmapped)} market key(s) in CSV are not registered in public.markets: "
                        f"{unmapped[:5]}. An administrator must register unresolved markets before loading prices."
                    )

                db_records = [
                    {
                        "market_id": market_map[rec["market_key"]],
                        "arrival_date": rec["arrival_date"],
                        "commodity": rec["commodity"],
                        "variety": rec["variety"],
                        "grade": rec["grade"],
                        "min_price": rec["min_price"],
                        "max_price": rec["max_price"],
                        "modal_price": rec["modal_price"],
                        "source_batch": rec["source_batch"],
                    }
                    for rec in validated_records
                ]

            # 4. Execute batch insert with returning=False for accurate rowcount
            cur.executemany(insert_price_sql, db_records, returning=False)
            if cur.rowcount < 0:
                raise RuntimeError(f"Invalid cursor.rowcount returned by driver: {cur.rowcount}")

            inserted = cur.rowcount
            skipped = len(db_records) - inserted

            metrics = {
                "total_input_records": summary["total_input"],
                "inserted_records": inserted,
                "skipped_records": skipped,
                "rejected_records": 0,
                "variety_ws_changed": summary["variety_ws_changed"],
                "grade_ws_changed": summary["grade_ws_changed"],
                "test_mode": test_mode,
            }

            logging.info(
                f"[TRANSACTION METRICS - {'ROLLBACK PENDING' if test_mode else 'COMMITTING'}] "
                f"Total: {metrics['total_input_records']} | "
                f"Inserted: {metrics['inserted_records']} | "
                f"Skipped: {metrics['skipped_records']} | "
                f"Rejected: {metrics['rejected_records']}"
            )

    if test_mode:
        logging.info("[TEST MODE] Top-level transaction rolled back cleanly.")
    else:
        logging.info(
            f"[COMMITTED METRICS] Committed {metrics['inserted_records']} inserted and "
            f"{metrics['skipped_records']} skipped price rows for batch '{batch_id}'."
        )
    return metrics


def verify_counts_separate_connection():
    """Verify final public.markets and public.prices counts using a fresh read-only connection."""
    with get_connection() as verify_conn:
        verify_conn.autocommit = True
        with verify_conn.cursor() as cur:
            verify_routine_role(cur)
            cur.execute("SELECT COUNT(*) FROM public.markets;")
            markets_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM public.prices;")
            prices_count = cur.fetchone()[0]
    logging.info(f"[POST-RUN VERIFICATION] public.markets={markets_count} rows, public.prices={prices_count} rows.")
    return markets_count, prices_count


def main():
    parser = argparse.ArgumentParser(description="Load validated crop prices into PostgreSQL.")
    parser.add_argument("--csv", default=os.path.join("data", "processed_prices.csv"), help="Path to processed CSV.")
    parser.add_argument("--batch-id", required=True, help="Explicit source batch identifier (e.g., tamil_nadu_20260910_baseline).")
    parser.add_argument("--manifest", default=None, help="Optional batch manifest JSON for completeness & hash verification.")
    parser.add_argument("--commit", action="store_true", help="Explicitly disable test_mode and commit to PostgreSQL.")
    args = parser.parse_args()

    test_mode = not args.commit

    try:
        with get_connection() as conn:
            load_data(conn, prices_csv=args.csv, batch_id=args.batch_id, test_mode=test_mode, manifest_path=args.manifest)
        verify_counts_separate_connection()
    except Exception as e:
        logging.error(f"Price load failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
