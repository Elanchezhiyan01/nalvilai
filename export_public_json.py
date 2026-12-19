"""
Phase 8H Least-Privilege Public JSON Exporter.

Connects read-only as `crop_public_exporter` with strict TLS verification
(`sslmode=verify-full` + `certifi` CA bundle) and hostname pinning against
`EXPORT_EXPECTED_HOST`, reads only allowlisted columns for verified markets
with valid coordinates and their joined prices, and atomically publishes
deterministic JSON artifacts to `build/data/`.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
import logging
import math
import os
import re
import shutil
import sys
import tempfile
from typing import Any
from urllib.parse import parse_qs, urlparse

import certifi
from dotenv import load_dotenv
import psycopg

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

SCHEMA_VERSION = "1.0"
EXPECTED_DATABASE_NAME = "neondb"
EXPECTED_ROLE_NAME = "crop_public_exporter"
DEFAULT_OUTPUT_DIR = os.path.join("build", "data")

FORBIDDEN_EXPORT_FIELDS = frozenset({
    "market_id",
    "price_id",
    "source_reference",
    "source_batch",
    "created_at",
    "updated_at",
    "verification_status",
    "database_url",
    "password",
    "secret",
    "token",
})

ALLOWED_MARKET_COLUMNS = (
    "state",
    "district",
    "market_name",
    "market_type",
    "latitude",
    "longitude",
)

ALLOWED_PRICE_COLUMNS = (
    "state",
    "district",
    "market_name",
    "arrival_date",
    "commodity",
    "variety",
    "grade",
    "min_price",
    "max_price",
    "modal_price",
    "unit",
)

FORBIDDEN_URL_QUERY_PARAMS = frozenset({
    "host",
    "hostaddr",
    "dbname",
    "user",
    "sslrootcert",
    "sslcert",
    "sslkey",
    "service",
})

ROLE_PRIVILEGE_QUERY = """
SELECT
    session_user,
    current_user,
    r.rolsuper,
    r.rolcreaterole,
    r.rolcreatedb,
    r.rolreplication,
    r.rolbypassrls,
    r.rolinherit,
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
    CASE
        WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'crop_pipeline_app')
        THEN pg_has_role(session_user, 'crop_pipeline_app', 'MEMBER')
             OR pg_has_role(current_user, 'crop_pipeline_app', 'MEMBER')
        ELSE FALSE
    END,
    CASE
        WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'crop_admin_operator')
        THEN pg_has_role(session_user, 'crop_admin_operator', 'MEMBER')
             OR pg_has_role(current_user, 'crop_admin_operator', 'MEMBER')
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

MARKETS_QUERY = """
SELECT
    m.state,
    m.district,
    m.market_name,
    m.market_type,
    m.latitude,
    m.longitude
FROM public.markets AS m
WHERE m.verification_status = 'verified'
  AND m.latitude IS NOT NULL
  AND m.longitude IS NOT NULL
  AND m.latitude BETWEEN -90.0 AND 90.0
  AND m.longitude BETWEEN -180.0 AND 180.0
ORDER BY m.state, m.district, m.market_name;
"""

PRICE_STATS_QUERY = """
SELECT
    MIN(p.arrival_date),
    MAX(p.arrival_date),
    COUNT(*)
FROM public.prices AS p
INNER JOIN public.markets AS m ON m.market_id = p.market_id
WHERE m.verification_status = 'verified'
  AND m.latitude IS NOT NULL
  AND m.longitude IS NOT NULL
  AND m.latitude BETWEEN -90.0 AND 90.0
  AND m.longitude BETWEEN -180.0 AND 180.0;
"""

LATEST_PRICES_QUERY = """
SELECT
    m.state,
    m.district,
    m.market_name,
    p.arrival_date,
    p.commodity,
    p.variety,
    p.grade,
    p.min_price,
    p.max_price,
    p.modal_price,
    p.unit
FROM public.prices AS p
INNER JOIN public.markets AS m ON m.market_id = p.market_id
WHERE m.verification_status = 'verified'
  AND m.latitude IS NOT NULL
  AND m.longitude IS NOT NULL
  AND m.latitude BETWEEN -90.0 AND 90.0
  AND m.longitude BETWEEN -180.0 AND 180.0
  AND p.arrival_date = %s
ORDER BY
    m.state,
    m.district,
    m.market_name,
    p.commodity,
    p.variety NULLS FIRST,
    p.grade NULLS FIRST;
"""


def get_trusted_ca_bundle() -> str:
    """Return and verify the certifi CA bundle path, failing closed if unavailable."""
    ca_path = certifi.where()
    if not ca_path or not os.path.isfile(ca_path) or not os.access(ca_path, os.R_OK):
        raise RuntimeError(
            f"SECURITY ABORT: Trusted CA bundle is unavailable or unreadable: {ca_path!r}"
        )
    return ca_path


def get_expected_host() -> str:
    """Read non-secret EXPORT_EXPECTED_HOST, failing closed if missing."""
    expected_host = (os.getenv("EXPORT_EXPECTED_HOST") or "").strip().lower()
    if not expected_host:
        raise ValueError("EXPORT_EXPECTED_HOST environment variable is required.")
    return expected_host


def validate_export_url(db_url: str, expected_host: str) -> str:
    """Validate scheme, host, database, and sslmode without exposing credentials."""
    cleaned = (db_url or "").strip()
    if not cleaned:
        raise ValueError("EXPORT_DATABASE_URL environment variable is required.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("postgresql", "postgres") or not cleaned.lower().startswith(f"{scheme}://"):
        raise ValueError("EXPORT_DATABASE_URL must start with 'postgresql://' or 'postgres://'.")

    normalized_expected = (expected_host or "").strip().lower()
    if not normalized_expected:
        raise ValueError("EXPORT_EXPECTED_HOST must not be empty.")

    actual_host = (parsed.hostname or "").strip().lower()
    if not actual_host or actual_host != normalized_expected:
        raise RuntimeError(
            f"SECURITY ABORT: EXPORT_DATABASE_URL host '{actual_host or '<missing>'}' "
            f"does not match EXPORT_EXPECTED_HOST '{normalized_expected}'."
        )

    db_name = (parsed.path or "").lstrip("/").strip()
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: EXPORT_DATABASE_URL database '{db_name or '<missing>'}' "
            f"does not match '{EXPECTED_DATABASE_NAME}'."
        )

    query_params = parse_qs(parsed.query, keep_blank_values=True)
    normalized_params: dict[str, list[str]] = {}
    for key, values in query_params.items():
        norm_key = key.strip().lower()
        normalized_params.setdefault(norm_key, []).extend(values)

    forbidden_found = sorted(set(normalized_params) & FORBIDDEN_URL_QUERY_PARAMS)
    if forbidden_found:
        raise RuntimeError(
            "SECURITY ABORT: EXPORT_DATABASE_URL contains forbidden libpq query parameter(s): "
            + ", ".join(forbidden_found)
            + "."
        )

    ssl_modes = [m.strip().lower() for m in normalized_params.get("sslmode", [])]
    if len(ssl_modes) != 1 or ssl_modes[0] != "verify-full":
        raise RuntimeError(
            "SECURITY ABORT: EXPORT_DATABASE_URL must specify exactly one sslmode=verify-full parameter."
        )

    return cleaned


def connect_exporter(db_url: str | None = None, expected_host: str | None = None):
    """Open a TLS-verified psycopg connection and verify connected host."""
    target_host = get_expected_host() if expected_host is None else expected_host.strip().lower()
    raw_url = os.getenv("EXPORT_DATABASE_URL") if db_url is None else db_url
    validated_url = validate_export_url(raw_url or "", target_host)
    ca_bundle = get_trusted_ca_bundle()

    conn = psycopg.connect(
        validated_url,
        sslmode="verify-full",
        sslrootcert=ca_bundle,
        autocommit=False,
    )
    actual_host = (getattr(conn.info, "host", None) or "").strip().lower()
    if not actual_host or actual_host != target_host:
        try:
            conn.close()
        except Exception:
            pass
        raise RuntimeError(
            f"SECURITY ABORT: Connected host '{actual_host or '<missing>'}' "
            f"does not match EXPORT_EXPECTED_HOST '{target_host}'."
        )
    return conn


def verify_exporter_session(cur, expected_host: str | None = None, conn=None) -> dict[str, str]:
    """Verify database, read-only state, role identity, and absence of elevated privileges."""
    if expected_host is not None and conn is not None:
        normalized_expected = expected_host.strip().lower()
        actual_host = (getattr(conn.info, "host", None) or "").strip().lower()
        if not actual_host or actual_host != normalized_expected:
            raise RuntimeError(
                f"SECURITY ABORT: Connected host '{actual_host or '<missing>'}' "
                f"does not match EXPORT_EXPECTED_HOST '{normalized_expected}'."
            )

    cur.execute("SELECT current_database();")
    db_row = cur.fetchone()
    db_name = db_row[0] if db_row else None
    if db_name != EXPECTED_DATABASE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: Expected database '{EXPECTED_DATABASE_NAME}' (got '{db_name}')."
        )

    cur.execute("SELECT current_setting('transaction_read_only');")
    ro_row = cur.fetchone()
    ro_state = (ro_row[0] if ro_row else "").strip().lower()
    if ro_state != "on":
        raise RuntimeError(
            f"SECURITY ABORT: Expected read-only transaction (transaction_read_only='{ro_state}')."
        )

    cur.execute(ROLE_PRIVILEGE_QUERY)
    row = cur.fetchone()
    if not row or len(row) != 15:
        raise RuntimeError(
            "SECURITY ABORT: Unable to verify authenticated role privileges in pg_roles."
        )

    (
        sess_user,
        curr_user,
        is_super,
        is_createrole,
        is_createdb,
        is_replication,
        is_bypassrls,
        is_inherit,
        is_neon_super,
        is_read_all,
        is_write_all,
        is_market_admin,
        is_pipeline_app,
        is_admin_operator,
        has_unexpected_membership,
    ) = row

    if sess_user != EXPECTED_ROLE_NAME or curr_user != EXPECTED_ROLE_NAME:
        raise RuntimeError(
            f"SECURITY ABORT: Exporter must authenticate strictly as '{EXPECTED_ROLE_NAME}' "
            f"(got session_user={sess_user}, current_user={curr_user})."
        )

    if any((
        is_super,
        is_createrole,
        is_createdb,
        is_replication,
        is_bypassrls,
        is_inherit,
        is_neon_super,
        is_read_all,
        is_write_all,
        is_market_admin,
        is_pipeline_app,
        is_admin_operator,
        has_unexpected_membership,
    )):
        raise RuntimeError(
            f"SECURITY ABORT: Role '{EXPECTED_ROLE_NAME}' holds elevated privileges "
            "or unintended role memberships."
        )

    return {
        "session_user": sess_user,
        "current_user": curr_user,
        "current_database": db_name,
    }


def _slugify(value: str) -> str:
    """Convert text to a lowercase ASCII slug for deterministic market keys."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not slug:
        raise ValueError(f"Cannot generate market key slug from blank value: {value!r}")
    return slug


def build_market_key(state: str, district: str, market_name: str) -> str:
    """Build a deterministic human-readable market key from natural identity."""
    return f"{_slugify(state)}--{_slugify(district)}--{_slugify(market_name)}"


def _require_non_empty_text(value: Any, field_name: str) -> str:
    if value is None:
        raise ValueError(f"Required text field '{field_name}' is NULL.")
    text = str(value).strip()
    if not text:
        raise ValueError(f"Required text field '{field_name}' is empty.")
    return text


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _to_finite_float(value: Any, field_name: str, *, required: bool = False) -> float | None:
    if value is None:
        if required:
            raise ValueError(f"Required numeric field '{field_name}' is NULL.")
        return None
    if isinstance(value, bool):
        raise ValueError(f"Numeric field '{field_name}' must not be boolean.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Numeric field '{field_name}' is not finite: {value!r}")
        num = float(value)
    else:
        num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"Numeric field '{field_name}' is not finite: {value!r}")
    return num


def _format_arrival_date(value: Any, *, field_name: str = "arrival_date") -> str:
    """Preserve exact arrival_date as YYYY-MM-DD without timezone conversion."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        stripped = value.strip()
        parsed = date.fromisoformat(stripped)
        if parsed.isoformat() != stripped:
            raise ValueError(f"Non-canonical date string for '{field_name}': {value!r}")
        return stripped
    raise ValueError(f"Invalid date value for '{field_name}': {value!r}")


def _validate_coordinates(latitude: float | None, longitude: float | None) -> tuple[float, float]:
    if latitude is None or longitude is None:
        raise ValueError("Market coordinates must both be present and non-null.")
    if not (-90.0 <= latitude <= 90.0):
        raise ValueError(f"Latitude out of valid WGS84 range [-90, 90]: {latitude}")
    if not (-180.0 <= longitude <= 180.0):
        raise ValueError(f"Longitude out of valid WGS84 range [-180, 180]: {longitude}")
    return latitude, longitude


def build_markets_payload(raw_market_rows) -> tuple[dict[str, Any], dict[tuple[str, str, str], str]]:
    """Build deterministic markets payload and natural-key-to-market_key index."""
    markets: list[dict[str, Any]] = []
    key_index: dict[tuple[str, str, str], str] = {}
    seen_market_keys: dict[str, tuple[str, str, str]] = {}

    for row in raw_market_rows:
        if len(row) != len(ALLOWED_MARKET_COLUMNS):
            raise ValueError(
                f"Expected {len(ALLOWED_MARKET_COLUMNS)} market columns, got {len(row)}."
            )
        raw_state, raw_district, raw_market_name, raw_market_type, raw_lat, raw_lon = row

        state = _require_non_empty_text(raw_state, "state")
        district = _require_non_empty_text(raw_district, "district")
        market_name = _require_non_empty_text(raw_market_name, "market_name")
        market_type = _optional_text(raw_market_type)

        lat = _to_finite_float(raw_lat, "latitude", required=True)
        lon = _to_finite_float(raw_lon, "longitude", required=True)
        valid_lat, valid_lon = _validate_coordinates(lat, lon)

        natural_key = (state, district, market_name)
        market_key = build_market_key(state, district, market_name)

        if market_key in seen_market_keys:
            existing = seen_market_keys[market_key]
            raise ValueError(
                f"Market key collision detected for '{market_key}': "
                f"{existing!r} conflicts with {natural_key!r}."
            )

        seen_market_keys[market_key] = natural_key
        key_index[natural_key] = market_key
        markets.append({
            "market_key": market_key,
            "state": state,
            "district": district,
            "market_name": market_name,
            "market_type": market_type,
            "latitude": valid_lat,
            "longitude": valid_lon,
        })

    markets.sort(key=lambda item: (item["market_key"], item["state"], item["district"], item["market_name"]))

    payload = {
        "schema_version": SCHEMA_VERSION,
        "record_count": len(markets),
        "markets": markets,
    }
    return payload, key_index


def build_prices_latest_payload(
    raw_price_rows,
    latest_arrival_date: str | None,
    market_key_index: dict[tuple[str, str, str], str],
) -> dict[str, Any]:
    """Build deterministic prices_latest payload joined to verified market keys."""
    if latest_arrival_date is None:
        if raw_price_rows:
            raise ValueError("Price rows provided without a latest_arrival_date.")
        return {
            "schema_version": SCHEMA_VERSION,
            "arrival_date": None,
            "record_count": 0,
            "prices": [],
        }

    canonical_latest = _format_arrival_date(latest_arrival_date, field_name="latest_arrival_date")
    prices: list[dict[str, Any]] = []

    for row in raw_price_rows:
        if len(row) != len(ALLOWED_PRICE_COLUMNS):
            raise ValueError(
                f"Expected {len(ALLOWED_PRICE_COLUMNS)} price columns, got {len(row)}."
            )
        (
            raw_state,
            raw_district,
            raw_market_name,
            raw_arrival_date,
            raw_commodity,
            raw_variety,
            raw_grade,
            raw_min_price,
            raw_max_price,
            raw_modal_price,
            raw_unit,
        ) = row

        state = _require_non_empty_text(raw_state, "state")
        district = _require_non_empty_text(raw_district, "district")
        market_name = _require_non_empty_text(raw_market_name, "market_name")
        natural_key = (state, district, market_name)
        if natural_key not in market_key_index:
            raise ValueError(
                f"Price row references unexported or unverified market: {natural_key!r}."
            )

        arrival_date_str = _format_arrival_date(raw_arrival_date)
        if arrival_date_str != canonical_latest:
            raise ValueError(
                f"Price row arrival_date '{arrival_date_str}' does not match "
                f"latest arrival_date '{canonical_latest}'."
            )

        commodity = _require_non_empty_text(raw_commodity, "commodity")
        variety = _optional_text(raw_variety)
        grade = _optional_text(raw_grade)
        unit = _require_non_empty_text(raw_unit, "unit")

        min_price = _to_finite_float(raw_min_price, "min_price", required=False)
        max_price = _to_finite_float(raw_max_price, "max_price", required=False)
        modal_price = _to_finite_float(raw_modal_price, "modal_price", required=True)

        if modal_price is None or modal_price <= 0:
            raise ValueError(f"modal_price must be > 0, got {modal_price!r}.")

        prices.append({
            "market_key": market_key_index[natural_key],
            "state": state,
            "district": district,
            "market_name": market_name,
            "arrival_date": arrival_date_str,
            "commodity": commodity,
            "variety": variety,
            "grade": grade,
            "min_price": min_price,
            "max_price": max_price,
            "modal_price": modal_price,
            "unit": unit,
        })

    prices.sort(key=lambda item: (
        item["market_key"],
        item["commodity"],
        "" if item["variety"] is None else item["variety"],
        item["variety"] is not None,
        "" if item["grade"] is None else item["grade"],
        item["grade"] is not None,
    ))

    return {
        "schema_version": SCHEMA_VERSION,
        "arrival_date": canonical_latest,
        "record_count": len(prices),
        "prices": prices,
    }


def serialize_deterministic_json(payload: Any) -> bytes:
    """Serialize payload to deterministic UTF-8 JSON with strict NaN rejection."""
    text = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ) + "\n"
    return text.encode("utf-8")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _assert_no_forbidden_fields(obj: Any, *, path: str = "$") -> None:
    """Recursively fail if any forbidden internal/operational field key is present."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            normalized_key = str(key).strip().lower()
            if normalized_key in FORBIDDEN_EXPORT_FIELDS:
                raise ValueError(f"Forbidden field '{key}' detected at {path}.{key}.")
            _assert_no_forbidden_fields(value, path=f"{path}.{key}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_no_forbidden_fields(item, path=f"{path}[{idx}]")


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Invalid JSON numeric constant detected: {token}")


def _load_strict_json(file_path: str) -> tuple[Any, bytes]:
    with open(file_path, "rb") as f:
        raw = f.read()
    parsed = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
    return parsed, raw


def build_manifest_payload(
    *,
    markets_bytes: bytes,
    prices_latest_bytes: bytes,
    markets_count: int,
    prices_total_count: int,
    prices_latest_count: int,
    min_arrival_date: str | None,
    max_arrival_date: str | None,
    generated_at: datetime | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute manifest metadata, exact date range, freshness, and SHA-256 hashes."""
    now_utc = generated_at if generated_at is not None else datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    now_utc = now_utc.astimezone(timezone.utc)

    ref_date = reference_date if reference_date is not None else now_utc.date()

    days_since_latest: int | None = None
    if max_arrival_date is not None:
        latest_dt = date.fromisoformat(max_arrival_date)
        days_since_latest = (ref_date - latest_dt).days

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "counts": {
            "markets": markets_count,
            "prices_total": prices_total_count,
            "prices_latest": prices_latest_count,
        },
        "date_range": {
            "min_arrival_date": min_arrival_date,
            "max_arrival_date": max_arrival_date,
            "latest_arrival_date": max_arrival_date,
        },
        "freshness": {
            "reference_date": ref_date.isoformat(),
            "latest_arrival_date": max_arrival_date,
            "days_since_latest": days_since_latest,
            "is_empty": prices_latest_count == 0,
        },
        "files": {
            "markets.json": {
                "sha256": _sha256_bytes(markets_bytes),
                "bytes": len(markets_bytes),
                "record_count": markets_count,
            },
            "prices_latest.json": {
                "sha256": _sha256_bytes(prices_latest_bytes),
                "bytes": len(prices_latest_bytes),
                "record_count": prices_latest_count,
            },
        },
    }


def validate_staged_snapshot(staging_dir: str) -> dict[str, Any]:
    """Validate staged JSON files, hashes, record counts, dates, and forbidden fields."""
    expected_files = ("manifest.json", "markets.json", "prices_latest.json")
    for filename in expected_files:
        path = os.path.join(staging_dir, filename)
        if not os.path.isfile(path):
            raise ValueError(f"Missing required staged artifact: {filename}")

    manifest, _ = _load_strict_json(os.path.join(staging_dir, "manifest.json"))
    markets_doc, markets_raw = _load_strict_json(os.path.join(staging_dir, "markets.json"))
    prices_doc, prices_raw = _load_strict_json(os.path.join(staging_dir, "prices_latest.json"))

    _assert_no_forbidden_fields(manifest, path="manifest")
    _assert_no_forbidden_fields(markets_doc, path="markets")
    _assert_no_forbidden_fields(prices_doc, path="prices_latest")

    # Verify hashes and byte lengths
    files_meta = manifest.get("files", {})
    for name, raw_bytes, doc, list_key in (
        ("markets.json", markets_raw, markets_doc, "markets"),
        ("prices_latest.json", prices_raw, prices_doc, "prices"),
    ):
        meta = files_meta.get(name)
        if not isinstance(meta, dict):
            raise ValueError(f"Manifest missing file metadata for '{name}'.")
        actual_sha = _sha256_bytes(raw_bytes)
        if meta.get("sha256") != actual_sha:
            raise ValueError(
                f"SHA-256 mismatch for '{name}': expected {meta.get('sha256')}, got {actual_sha}."
            )
        if meta.get("bytes") != len(raw_bytes):
            raise ValueError(
                f"Byte size mismatch for '{name}': expected {meta.get('bytes')}, got {len(raw_bytes)}."
            )
        records = doc.get(list_key)
        if not isinstance(records, list):
            raise ValueError(f"'{name}' field '{list_key}' must be a JSON array.")
        if doc.get("record_count") != len(records) or meta.get("record_count") != len(records):
            raise ValueError(f"Record count mismatch for '{name}'.")

    # Verify manifest counts match data documents
    counts = manifest.get("counts", {})
    if counts.get("markets") != len(markets_doc["markets"]):
        raise ValueError("Manifest counts.markets does not match markets.json record count.")
    if counts.get("prices_latest") != len(prices_doc["prices"]):
        raise ValueError(
            "Manifest counts.prices_latest does not match prices_latest.json record count."
        )

    # Verify unique market keys and referential integrity of latest prices
    market_keys: set[str] = set()
    for market in markets_doc["markets"]:
        mk = market.get("market_key")
        if not mk or mk in market_keys:
            raise ValueError(f"Invalid or duplicate market_key in markets.json: {mk!r}")
        market_keys.add(mk)

    date_range = manifest.get("date_range", {})
    latest_date = date_range.get("latest_arrival_date")
    if prices_doc.get("arrival_date") != latest_date:
        raise ValueError(
            "prices_latest.json arrival_date does not match manifest date_range.latest_arrival_date."
        )

    if prices_doc["prices"]:
        if latest_date is None:
            raise ValueError("Non-empty prices_latest.json must declare a latest_arrival_date.")
        _format_arrival_date(latest_date, field_name="latest_arrival_date")
        for price in prices_doc["prices"]:
            if price.get("market_key") not in market_keys:
                raise ValueError(
                    f"prices_latest.json references unknown market_key: {price.get('market_key')!r}"
                )
            if price.get("arrival_date") != latest_date:
                raise ValueError(
                    f"prices_latest.json contains arrival_date {price.get('arrival_date')!r}, "
                    f"expected {latest_date!r}."
                )
    else:
        if latest_date is not None and counts.get("prices_total", 0) > 0:
            raise ValueError(
                "prices_latest.json is empty despite non-null latest_arrival_date and prices_total > 0."
            )

    min_date = date_range.get("min_arrival_date")
    max_date = date_range.get("max_arrival_date")
    if min_date is not None and max_date is not None:
        if date.fromisoformat(min_date) > date.fromisoformat(max_date):
            raise ValueError(
                f"Invalid date_range: min_arrival_date '{min_date}' > max_arrival_date '{max_date}'."
            )

    return manifest


def _publish_staging_directory(staging_dir: str, output_dir: str) -> None:
    """Atomically swap staging_dir into output_dir, restoring backup on failure."""
    abs_output = os.path.abspath(output_dir)
    parent_dir = os.path.dirname(abs_output)
    os.makedirs(parent_dir, exist_ok=True)

    backup_dir: str | None = None
    try:
        if os.path.exists(abs_output):
            backup_dir = tempfile.mkdtemp(prefix=".export_backup_", dir=parent_dir)
            # Remove the empty placeholder dir created by mkdtemp so os.replace works across platforms
            os.rmdir(backup_dir)
            os.replace(abs_output, backup_dir)
        os.replace(staging_dir, abs_output)
    except Exception:
        if backup_dir and os.path.exists(backup_dir) and not os.path.exists(abs_output):
            try:
                os.replace(backup_dir, abs_output)
            except Exception as restore_exc:
                logging.error(
                    "Failed to restore previous snapshot backup from '%s' to '%s': %s",
                    backup_dir,
                    abs_output,
                    restore_exc,
                )
        raise
    else:
        if backup_dir and os.path.exists(backup_dir):
            shutil.rmtree(backup_dir, ignore_errors=True)


def _write_durable_file(path: str, data: bytes) -> None:
    """Write bytes to path, flush Python buffers, and fsync to disk."""
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def write_and_publish_snapshot(
    *,
    markets_payload: dict[str, Any],
    prices_latest_payload: dict[str, Any],
    prices_total_count: int,
    min_arrival_date: str | None,
    max_arrival_date: str | None,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    generated_at: datetime | None = None,
    reference_date: date | None = None,
    validator=None,
) -> dict[str, Any]:
    """Write artifacts to a staging directory, validate them, and atomically publish."""
    abs_output = os.path.abspath(output_dir)
    parent_dir = os.path.dirname(abs_output)
    os.makedirs(parent_dir, exist_ok=True)

    staging_dir = tempfile.mkdtemp(prefix=".export_staging_", dir=parent_dir)
    try:
        markets_bytes = serialize_deterministic_json(markets_payload)
        prices_bytes = serialize_deterministic_json(prices_latest_payload)

        manifest_payload = build_manifest_payload(
            markets_bytes=markets_bytes,
            prices_latest_bytes=prices_bytes,
            markets_count=markets_payload["record_count"],
            prices_total_count=prices_total_count,
            prices_latest_count=prices_latest_payload["record_count"],
            min_arrival_date=min_arrival_date,
            max_arrival_date=max_arrival_date,
            generated_at=generated_at,
            reference_date=reference_date,
        )
        manifest_bytes = serialize_deterministic_json(manifest_payload)

        _write_durable_file(os.path.join(staging_dir, "markets.json"), markets_bytes)
        _write_durable_file(os.path.join(staging_dir, "prices_latest.json"), prices_bytes)
        _write_durable_file(os.path.join(staging_dir, "manifest.json"), manifest_bytes)

        check_fn = validate_staged_snapshot if validator is None else validator
        validated_manifest = check_fn(staging_dir)

        _publish_staging_directory(staging_dir, abs_output)
        return validated_manifest
    finally:
        if os.path.exists(staging_dir):
            shutil.rmtree(staging_dir, ignore_errors=True)


def export_snapshot(
    conn,
    *,
    expected_host: str | None = None,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    generated_at: datetime | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Run read-only export against an open connection and atomically publish artifacts."""
    conn.read_only = True
    with conn.transaction(force_rollback=True):
        with conn.cursor() as cur:
            verify_exporter_session(cur, expected_host=expected_host, conn=conn)

            cur.execute(MARKETS_QUERY)
            raw_market_rows = cur.fetchall()

            cur.execute(PRICE_STATS_QUERY)
            stats_row = cur.fetchone()
            if not stats_row or len(stats_row) != 3:
                raise RuntimeError("Unexpected price statistics query result.")
            raw_min_date, raw_max_date, raw_total_count = stats_row

            min_arrival_date = (
                _format_arrival_date(raw_min_date, field_name="min_arrival_date")
                if raw_min_date is not None
                else None
            )
            max_arrival_date = (
                _format_arrival_date(raw_max_date, field_name="max_arrival_date")
                if raw_max_date is not None
                else None
            )
            prices_total_count = int(raw_total_count)

            if max_arrival_date is not None:
                cur.execute(LATEST_PRICES_QUERY, (date.fromisoformat(max_arrival_date),))
                raw_price_rows = cur.fetchall()
            else:
                raw_price_rows = []

    markets_payload, market_key_index = build_markets_payload(raw_market_rows)
    prices_latest_payload = build_prices_latest_payload(
        raw_price_rows,
        max_arrival_date,
        market_key_index,
    )

    return write_and_publish_snapshot(
        markets_payload=markets_payload,
        prices_latest_payload=prices_latest_payload,
        prices_total_count=prices_total_count,
        min_arrival_date=min_arrival_date,
        max_arrival_date=max_arrival_date,
        output_dir=output_dir,
        generated_at=generated_at,
        reference_date=reference_date,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export verified public market and price JSON.")
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help=f"Destination directory for exported JSON files (default: {DEFAULT_OUTPUT_DIR}).",
    )
    args = parser.parse_args(argv)

    conn = None
    try:
        load_dotenv(override=False)
        expected_host = get_expected_host()
        conn = connect_exporter(expected_host=expected_host)
        manifest = export_snapshot(conn, expected_host=expected_host, output_dir=args.output_dir)
        logging.info(
            "Export complete: markets=%s prices_latest=%s prices_total=%s latest_arrival_date=%s",
            manifest["counts"]["markets"],
            manifest["counts"]["prices_latest"],
            manifest["counts"]["prices_total"],
            manifest["date_range"]["latest_arrival_date"],
        )
        return 0
    except Exception as exc:
        logging.error("Export failed: %s", exc)
        return 1
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
