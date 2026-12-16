"""
Phase 6C Administrative Market Registration & Verification Loader.

Reads data/market_coordinates.json and registers all 210 Tamil Nadu markets
(206 verified + 4 NEEDS_REVIEW with NULL coordinates) into public.markets using
an authorized crop_admin_operator connection (MARKET_ADMIN_DATABASE_URL).
Administrative credentials must NEVER be stored in the routine pipeline .env.
"""

import argparse
import json
import logging
import math
import os
import sys
from urllib.parse import urlparse

import certifi
import psycopg
from psycopg.pq import TransactionStatus

from load import clean_text

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

ADVISORY_LOCK_ID = 72683920194857281
ALLOWED_MARKET_TYPES = {"Uzhavar Sandhai", "APMC", "Regulated Market", "Other"}
EXPECTED_ADMIN_HOST = "ep-soft-poetry-ax1qqbs9.c-4.us-east-2.aws.neon.tech"


def get_trusted_ca_bundle():
    """Return and verify the certifi CA bundle path, failing closed if unavailable."""
    ca_path = certifi.where()
    if not ca_path or not os.path.isfile(ca_path) or not os.access(ca_path, os.R_OK):
        raise RuntimeError(
            f"SECURITY ABORT: Trusted CA bundle is unavailable or unreadable: {ca_path!r}"
        )
    return ca_path


def validate_admin_url(admin_url):
    """Validate scheme and exact production host without exposing credentials."""
    cleaned = (admin_url or "").strip()
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("postgresql", "postgres") or not cleaned.lower().startswith(f"{scheme}://"):
        raise ValueError(
            "MARKET_ADMIN_DATABASE_URL must start with 'postgresql://' or 'postgres://'."
        )
    actual_host = (parsed.hostname or "").strip().lower()
    if not actual_host or actual_host != EXPECTED_ADMIN_HOST:
        raise RuntimeError(
            f"SECURITY ABORT: MARKET_ADMIN_DATABASE_URL host '{actual_host or '<missing>'}' "
            f"does not match '{EXPECTED_ADMIN_HOST}'."
        )
    return cleaned


def get_admin_connection():
    """Connect using MARKET_ADMIN_DATABASE_URL with verify-full TLS and host verification."""
    admin_url = os.getenv("MARKET_ADMIN_DATABASE_URL")
    if not admin_url:
        raise ValueError(
            "MARKET_ADMIN_DATABASE_URL environment variable is required. "
            "Administrative credentials must not be stored in the routine pipeline .env."
        )
    validated_url = validate_admin_url(admin_url)
    ca_bundle = get_trusted_ca_bundle()
    conn = psycopg.connect(
        validated_url,
        sslmode="verify-full",
        sslrootcert=ca_bundle,
    )
    actual_host = (getattr(conn.info, "host", None) or "").strip().lower()
    if actual_host != EXPECTED_ADMIN_HOST:
        try:
            conn.close()
        except Exception:
            pass
        raise RuntimeError(
            f"SECURITY ABORT: Connected host '{actual_host or '<missing>'}' "
            f"does not match '{EXPECTED_ADMIN_HOST}'."
        )
    return conn


def clean_coordinate(val):
    """Validate and convert coordinate input to finite Python float or None."""
    if val is None:
        return None
    if isinstance(val, bool):
        raise ValueError(f"Boolean value not valid for coordinate: {val}")
    f = float(val)
    if math.isinf(f):
        raise ValueError(f"Infinite value not valid for coordinate: {val}")
    if math.isnan(f):
        return None
    return f


def validate_and_protect_market(existing_verified, incoming):
    """
    Validate coordinate pairs and enforce immutability of existing verified markets:
    - Same coordinates and same source: accept.
    - Incoming NULL coordinates and NULL source on verified market: preserve existing values.
    - Different coordinates or different non-null source: reject.
    - Attempted status downgrade (verified -> NEEDS_REVIEW): reject.
    """
    state = clean_text(incoming.get("state"))
    district = clean_text(incoming.get("district"))
    market_name = clean_text(incoming.get("market_name"))
    market_type = clean_text(incoming.get("market_type"))
    status = clean_text(incoming.get("verification_status"))
    source = clean_text(incoming.get("source_reference"))

    if not state or not district or not market_name:
        raise ValueError(f"Incomplete market identity: {(state, district, market_name)}")
    if market_type is not None and market_type not in ALLOWED_MARKET_TYPES:
        raise ValueError(f"Invalid market_type '{market_type}' for '{market_name}'")
    if status not in ("verified", "NEEDS_REVIEW"):
        raise ValueError(f"Invalid verification_status '{status}' for '{market_name}'")

    lat = clean_coordinate(incoming.get("latitude"))
    lon = clean_coordinate(incoming.get("longitude"))

    if (lat is None) != (lon is None):
        raise ValueError(f"Coordinate pair mismatch for '{market_name}': lat={lat}, lon={lon}")

    has_coords = lat is not None and lon is not None
    if has_coords:
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise ValueError(f"Coordinate out of WGS84 bounds for '{market_name}': ({lat}, {lon})")

    key = (state, district, market_name)
    if key in existing_verified:
        curr = existing_verified[key]
        if status != "verified":
            raise ValueError(
                f"Unauthorized status downgrade for verified market '{key}' to '{status}'."
            )
        if not has_coords:
            lat, lon = curr["lat"], curr["lon"]
        elif lat != curr["lat"] or lon != curr["lon"]:
            raise ValueError(
                f"Unauthorized coordinate alteration for verified market '{key}': "
                f"Database=({curr['lat']}, {curr['lon']}) vs Incoming=({lat}, {lon})."
            )

        if source is None:
            source = curr["source"]
        elif curr["source"] != source:
            raise ValueError(
                f"Unauthorized source_reference alteration for verified market '{key}': "
                f"Database='{curr['source']}' vs Incoming='{source}'."
            )
    else:
        if status == "verified" and not has_coords:
            raise ValueError(f"Verified market '{key}' must provide both coordinates.")
        if status == "NEEDS_REVIEW" and has_coords:
            raise ValueError(f"NEEDS_REVIEW market '{key}' must have NULL coordinates.")

    return {
        "state": state,
        "district": district,
        "market_name": market_name,
        "market_type": market_type,
        "latitude": lat,
        "longitude": lon,
        "verification_status": status,
        "source_reference": source,
    }


def prepare_market_records(coordinates_path="data/market_coordinates.json", default_state="Tamil Nadu"):
    """Load and validate all 210 markets in memory before opening a DB transaction."""
    if not os.path.exists(coordinates_path):
        raise FileNotFoundError(f"Coordinates JSON not found: {coordinates_path}")

    with open(coordinates_path, "r", encoding="utf-8-sig") as f:
        raw_markets = json.load(f)

    records = []
    seen_keys = set()
    verified_cnt = 0
    needs_review_cnt = 0

    for market_name, data in raw_markets.items():
        candidate = {
            "state": default_state,
            "district": data.get("district"),
            "market_name": market_name,
            "market_type": data.get("market_type"),
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "verification_status": data.get("verification_status"),
            "source_reference": data.get("source"),
        }
        validated = validate_and_protect_market({}, candidate)
        key = (validated["state"], validated["district"], validated["market_name"])
        if key in seen_keys:
            raise ValueError(f"Duplicate composite market key in JSON: {key}")
        seen_keys.add(key)

        if validated["verification_status"] == "verified":
            verified_cnt += 1
        else:
            needs_review_cnt += 1
        records.append(validated)

    logging.info(
        f"Validated {len(records)} market records from {coordinates_path} "
        f"({verified_cnt} verified, {needs_review_cnt} NEEDS_REVIEW)."
    )
    return records


def verify_admin_role(cur):
    """
    Ensure connection authenticates strictly as crop_admin_operator with
    crop_market_admin membership and zero cluster/superuser/global-data privileges.
    """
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
                THEN pg_has_role(session_user, 'crop_market_admin', 'USAGE')
                     AND pg_has_role(current_user, 'crop_market_admin', 'USAGE')
                ELSE FALSE
            END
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
    ) = row

    if sess_user != "crop_admin_operator" or curr_user != "crop_admin_operator":
        raise RuntimeError(
            f"SECURITY ABORT: admin_seed_markets.py must authenticate as 'crop_admin_operator' "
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
    ):
        raise RuntimeError(
            f"SECURITY ABORT: crop_admin_operator holds unexpected elevated privileges "
            f"(super={is_super}, createrole={is_createrole}, createdb={is_createdb}, "
            f"replication={is_replication}, bypassrls={is_bypassrls}, "
            f"neon_superuser={is_neon_super}, read_all={is_read_all}, write_all={is_write_all})."
        )
    if not is_admin:
        raise RuntimeError(
            f"SECURITY ABORT: Connection (session_user={sess_user}, current_user={curr_user}) "
            "lacks crop_market_admin membership required for market seeding."
        )


def seed_markets(conn, coordinates_path="data/market_coordinates.json", default_state="Tamil Nadu", test_mode=True):
    """
    Seed all 210 markets inside one atomic top-level transaction.
    Defaults to test_mode=True (rolls back unless test_mode=False is passed explicitly).
    """
    if conn.autocommit:
        raise RuntimeError("seed_markets() requires autocommit=False.")
    if conn.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError(
            f"Connection must be IDLE before seeding markets (status={conn.info.transaction_status.name})."
        )

    prevalidated = prepare_market_records(coordinates_path=coordinates_path, default_state=default_state)

    upsert_market_sql = """
    INSERT INTO public.markets (
        state, district, market_name, market_type, latitude, longitude,
        verification_status, source_reference
    ) VALUES (
        %(state)s, %(district)s, %(market_name)s, %(market_type)s, %(latitude)s, %(longitude)s,
        %(verification_status)s, %(source_reference)s
    )
    ON CONFLICT (state, district, market_name) DO UPDATE SET
        market_type = COALESCE(EXCLUDED.market_type, public.markets.market_type),
        latitude = CASE
            WHEN public.markets.verification_status = 'verified'
                 AND EXCLUDED.latitude IS NULL AND EXCLUDED.longitude IS NULL
                THEN public.markets.latitude
            ELSE EXCLUDED.latitude
        END,
        longitude = CASE
            WHEN public.markets.verification_status = 'verified'
                 AND EXCLUDED.latitude IS NULL AND EXCLUDED.longitude IS NULL
                THEN public.markets.longitude
            ELSE EXCLUDED.longitude
        END,
        verification_status = CASE
            WHEN public.markets.verification_status = 'verified' AND EXCLUDED.verification_status IS NULL
                THEN public.markets.verification_status
            ELSE EXCLUDED.verification_status
        END,
        source_reference = CASE
            WHEN public.markets.verification_status = 'verified' AND EXCLUDED.source_reference IS NULL
                THEN public.markets.source_reference
            ELSE EXCLUDED.source_reference
        END,
        updated_at = NOW()
    WHERE
        public.markets.market_type IS DISTINCT FROM COALESCE(EXCLUDED.market_type, public.markets.market_type)
        OR public.markets.verification_status != 'verified'
        OR (EXCLUDED.latitude IS NOT NULL AND EXCLUDED.latitude IS DISTINCT FROM public.markets.latitude)
        OR (EXCLUDED.longitude IS NOT NULL AND EXCLUDED.longitude IS DISTINCT FROM public.markets.longitude)
        OR (EXCLUDED.verification_status IS NOT NULL AND EXCLUDED.verification_status IS DISTINCT FROM public.markets.verification_status)
        OR (EXCLUDED.source_reference IS NOT NULL AND EXCLUDED.source_reference IS DISTINCT FROM public.markets.source_reference);
    """

    with conn.transaction(force_rollback=test_mode):
        with conn.cursor() as cur:
            verify_admin_role(cur)
            cur.execute("SELECT pg_advisory_xact_lock(%s);", (ADVISORY_LOCK_ID,))
            cur.execute("LOCK TABLE public.markets IN SHARE ROW EXCLUSIVE MODE;")

            cur.execute(
                """
                SELECT state, district, market_name, latitude, longitude, source_reference
                FROM public.markets
                WHERE verification_status = 'verified';
                """
            )
            existing_verified = {
                (r[0], r[1], r[2]): {"lat": r[3], "lon": r[4], "source": r[5]}
                for r in cur.fetchall()
            }

            protected_records = [validate_and_protect_market(existing_verified, rec) for rec in prevalidated]
            cur.executemany(upsert_market_sql, protected_records, returning=False)

            cur.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE verification_status = 'verified' AND latitude IS NOT NULL AND longitude IS NOT NULL) AS verified,
                    COUNT(*) FILTER (WHERE verification_status = 'NEEDS_REVIEW' AND latitude IS NULL AND longitude IS NULL) AS needs_review
                FROM public.markets;
                """
            )
            total_cnt, verified_cnt, nr_cnt = cur.fetchone()
            logging.info(
                f"[MARKET SEED {'ROLLBACK PENDING' if test_mode else 'COMMITTING'}] "
                f"total={total_cnt}, verified={verified_cnt}, NEEDS_REVIEW(null_coords)={nr_cnt}"
            )
            if (total_cnt, verified_cnt, nr_cnt) != (210, 206, 4):
                raise RuntimeError(
                    f"Unexpected market counts after seeding: total={total_cnt}, "
                    f"verified={verified_cnt}, NEEDS_REVIEW={nr_cnt} (expected 210, 206, 4)."
                )

    return {"total": total_cnt, "verified": verified_cnt, "needs_review": nr_cnt, "test_mode": test_mode}


def verify_market_counts_separate_connection():
    """Verify final market counts using a separate read-only connection."""
    with get_admin_connection() as verify_conn:
        verify_conn.autocommit = True
        with verify_conn.cursor() as cur:
            verify_admin_role(cur)
            cur.execute(
                """
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE verification_status = 'verified'),
                    COUNT(*) FILTER (WHERE verification_status = 'NEEDS_REVIEW' AND latitude IS NULL AND longitude IS NULL)
                FROM public.markets;
                """
            )
            total_cnt, verified_cnt, nr_cnt = cur.fetchone()
    logging.info(
        f"[POST-RUN MARKET VERIFICATION] total={total_cnt}, verified={verified_cnt}, NEEDS_REVIEW={nr_cnt}"
    )
    return total_cnt, verified_cnt, nr_cnt


def main():
    parser = argparse.ArgumentParser(description="Administratively seed all 210 Tamil Nadu markets.")
    parser.add_argument("--json", default=os.path.join("data", "market_coordinates.json"), help="Path to coordinates JSON.")
    parser.add_argument("--state", default="Tamil Nadu", help="State name for market keys.")
    parser.add_argument("--commit", action="store_true", help="Explicitly disable test_mode and commit.")
    args = parser.parse_args()

    test_mode = not args.commit

    try:
        with get_admin_connection() as conn:
            seed_markets(conn, coordinates_path=args.json, default_state=args.state, test_mode=test_mode)
        verify_market_counts_separate_connection()
    except Exception as e:
        logging.error(f"Market seeding failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
