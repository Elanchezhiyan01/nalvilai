from __future__ import annotations

from contextlib import nullcontext
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
from unittest.mock import patch

import pytest

import export_public_json as exporter

TEST_HOST = "ep-example-test.aws.neon.tech"
TEST_URL = f"postgresql://crop_public_exporter:fake-pass@{TEST_HOST}/neondb?sslmode=verify-full"


class FakeCursor:
    def __init__(
        self,
        *,
        db_name: str = "neondb",
        read_only_state: str = "on",
        role_row=None,
        market_rows=None,
        price_stats=None,
        price_rows=None,
        fail_on: str | None = None,
    ):
        self.db_name = db_name
        self.read_only_state = read_only_state
        self.role_row = (
            ("crop_public_exporter", "crop_public_exporter") + (False,) * 13
            if role_row is None
            else role_row
        )
        self.market_rows = market_rows if market_rows is not None else []
        self.price_stats = price_stats if price_stats is not None else (None, None, 0)
        self.price_rows = price_rows if price_rows is not None else []
        self.fail_on = fail_on
        self.executed: list[tuple[str, object]] = []
        self._last_rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        normalized = " ".join(sql.split()).lower()
        if self.fail_on and self.fail_on in normalized:
            raise RuntimeError(f"Simulated DB failure matching '{self.fail_on}'")

        if "select current_database()" in normalized:
            self._last_rows = [(self.db_name,)]
        elif "select current_setting('transaction_read_only')" in normalized:
            self._last_rows = [(self.read_only_state,)]
        elif "from pg_catalog.pg_roles" in normalized:
            self._last_rows = [self.role_row] if self.role_row is not None else []
        elif "min(p.arrival_date)" in normalized:
            self._last_rows = [self.price_stats]
        elif "from public.prices" in normalized:
            self._last_rows = list(self.price_rows)
        elif "from public.markets" in normalized:
            self._last_rows = list(self.market_rows)
        else:
            self._last_rows = []

    def fetchone(self):
        return self._last_rows[0] if self._last_rows else None

    def fetchall(self):
        return list(self._last_rows)


class FakeConn:
    def __init__(self, cur: FakeCursor, host: str = TEST_HOST):
        self._cur = cur
        self.info = type("Info", (), {"host": host})()
        self.read_only = False
        self.closed = False
        self.transaction_force_rollback: list[bool] = []
        self.read_only_at_transaction_entry: list[bool] = []

    def transaction(self, force_rollback: bool = False):
        self.transaction_force_rollback.append(force_rollback)
        self.read_only_at_transaction_entry.append(self.read_only)
        return nullcontext()

    def cursor(self):
        return self._cur

    def close(self):
        self.closed = True


def _sample_market_rows():
    return [
        ("Tamil Nadu", "Madurai", "Madurai (Uzhavar Sandhai)", "Uzhavar Sandhai", 9.9252, 78.1198),
        ("Tamil Nadu", "Chengalpattu", "Pallavaram (Uzhavar Sandhai)", "Uzhavar Sandhai", 12.9675, 80.1491),
    ]


def _sample_price_rows(arrival: date = date(2026, 11, 15)):
    return [
        (
            "Tamil Nadu",
            "Madurai",
            "Madurai (Uzhavar Sandhai)",
            arrival,
            "Tomato",
            "Local",
            "FAQ",
            Decimal("1200.00"),
            Decimal("1800.00"),
            Decimal("1500.00"),
            "per_quintal",
        ),
        (
            "Tamil Nadu",
            "Chengalpattu",
            "Pallavaram (Uzhavar Sandhai)",
            arrival,
            "Onion",
            None,
            None,
            Decimal("2000.00"),
            Decimal("2600.00"),
            Decimal("2300.00"),
            "per_quintal",
        ),
    ]


def test_tls_configuration_uses_verify_full_and_certifi():
    fake_conn = FakeConn(FakeCursor(), host=TEST_HOST)
    with patch.object(exporter.certifi, "where", return_value=__file__), \
         patch.object(exporter.psycopg, "connect", return_value=fake_conn) as mock_connect:
        conn = exporter.connect_exporter(db_url=TEST_URL, expected_host=TEST_HOST)

    assert conn is fake_conn
    mock_connect.assert_called_once_with(
        TEST_URL,
        sslmode="verify-full",
        sslrootcert=__file__,
        autocommit=False,
    )


def test_tls_ca_bundle_missing_fails_closed():
    with patch.object(exporter.certifi, "where", return_value="Z:/nonexistent/cacert.pem"):
        with pytest.raises(RuntimeError, match="CA bundle"):
            exporter.get_trusted_ca_bundle()


@pytest.mark.parametrize("bad_mode", ["disable", "allow", "prefer", "require", "verify-ca"])
def test_validate_export_url_rejects_sslmode_downgrade(bad_mode):
    url = f"postgresql://crop_public_exporter:secret-value@{TEST_HOST}/neondb?sslmode={bad_mode}"
    with pytest.raises(RuntimeError, match="verify-full") as exc_info:
        exporter.validate_export_url(url, TEST_HOST)
    assert "secret-value" not in str(exc_info.value)


@pytest.mark.parametrize(
    "bad_param",
    ["host", "hostaddr", "dbname", "user", "sslrootcert", "sslcert", "sslkey", "service", "HostAddr", "SSLROOTCERT"],
)
def test_validate_export_url_rejects_forbidden_query_params(bad_param):
    url = (
        f"postgresql://crop_public_exporter:secret-value@{TEST_HOST}/neondb"
        f"?sslmode=verify-full&{bad_param}=override-val"
    )
    with pytest.raises(RuntimeError, match="forbidden libpq query parameter") as exc_info:
        exporter.validate_export_url(url, TEST_HOST)
    assert "secret-value" not in str(exc_info.value)


@pytest.mark.parametrize(
    "query",
    [
        "",
        "?sslmode=",
        "?sslmode=verify-full&sslmode=verify-full",
        "?sslmode=verify-full&sslmode=disable",
        "?sslmode=require&sslmode=verify-full",
    ],
)
def test_validate_export_url_requires_single_verify_full_sslmode(query):
    url = f"postgresql://crop_public_exporter:secret-value@{TEST_HOST}/neondb{query}"
    with pytest.raises(RuntimeError, match="exactly one sslmode=verify-full") as exc_info:
        exporter.validate_export_url(url, TEST_HOST)
    assert "secret-value" not in str(exc_info.value)


def test_expected_host_required(monkeypatch):
    monkeypatch.delenv("EXPORT_EXPECTED_HOST", raising=False)
    with pytest.raises(ValueError, match="EXPORT_EXPECTED_HOST"):
        exporter.get_expected_host()


def test_hostname_and_database_validation_pre_and_post_connect():
    wrong_host_url = "postgresql://crop_public_exporter:supersecret@wrong.aws.neon.tech/neondb?sslmode=verify-full"
    with pytest.raises(RuntimeError, match="EXPORT_EXPECTED_HOST") as exc_info:
        exporter.validate_export_url(wrong_host_url, TEST_HOST)
    assert "supersecret" not in str(exc_info.value)

    wrong_db_url = f"postgresql://crop_public_exporter:supersecret@{TEST_HOST}/postgres?sslmode=verify-full"
    with pytest.raises(RuntimeError, match="neondb") as exc_info:
        exporter.validate_export_url(wrong_db_url, TEST_HOST)
    assert "supersecret" not in str(exc_info.value)

    bad_scheme_url = f"http://crop_public_exporter:supersecret@{TEST_HOST}/neondb"
    with pytest.raises(ValueError, match="postgresql://"):
        exporter.validate_export_url(bad_scheme_url, TEST_HOST)

    # Post-connect host mismatch closes connection and aborts
    fake_conn = FakeConn(FakeCursor(), host="unexpected.aws.neon.tech")
    with patch.object(exporter.certifi, "where", return_value=__file__), \
         patch.object(exporter.psycopg, "connect", return_value=fake_conn):
        with pytest.raises(RuntimeError, match="Connected host"):
            exporter.connect_exporter(db_url=TEST_URL, expected_host=TEST_HOST)
    assert fake_conn.closed is True


def test_role_identity_database_readonly_and_privilege_checks():
    # Wrong database
    cur = FakeCursor(db_name="otherdb")
    with pytest.raises(RuntimeError, match="neondb"):
        exporter.verify_exporter_session(cur)

    # Not read-only
    cur = FakeCursor(read_only_state="off")
    with pytest.raises(RuntimeError, match="read-only"):
        exporter.verify_exporter_session(cur)

    # Wrong session_user
    cur = FakeCursor(role_row=("neondb_owner", "crop_public_exporter") + (False,) * 13)
    with pytest.raises(RuntimeError, match="crop_public_exporter"):
        exporter.verify_exporter_session(cur)

    # Wrong current_user
    cur = FakeCursor(role_row=("crop_public_exporter", "crop_pipeline_app") + (False,) * 13)
    with pytest.raises(RuntimeError, match="crop_public_exporter"):
        exporter.verify_exporter_session(cur)

    # Each privilege / attribute (including rolinherit) / membership flag must fail closed
    for flag_index in range(13):
        flags = [False] * 13
        flags[flag_index] = True
        cur = FakeCursor(role_row=("crop_public_exporter", "crop_public_exporter") + tuple(flags))
        with pytest.raises(RuntimeError, match="elevated privileges"):
            exporter.verify_exporter_session(cur)

    # Valid least-privilege role passes
    cur = FakeCursor()
    info = exporter.verify_exporter_session(cur, expected_host=TEST_HOST, conn=FakeConn(cur))
    assert info == {
        "session_user": "crop_public_exporter",
        "current_user": "crop_public_exporter",
        "current_database": "neondb",
    }


def test_column_allowlist_and_no_select_star():
    for query in (exporter.MARKETS_QUERY, exporter.PRICE_STATS_QUERY, exporter.LATEST_PRICES_QUERY):
        assert "select *" not in " ".join(query.split()).lower()

    lower_markets = exporter.MARKETS_QUERY.lower()
    lower_prices = exporter.LATEST_PRICES_QUERY.lower()
    for forbidden in ("source_reference", "source_batch", "created_at", "updated_at", "price_id"):
        assert forbidden not in lower_markets
        assert forbidden not in lower_prices

    # market_id may appear only in the JOIN predicate, never in SELECT list
    prices_select_clause = lower_prices.split("from ", 1)[0]
    markets_select_clause = lower_markets.split("from ", 1)[0]
    assert "market_id" not in prices_select_clause
    assert "market_id" not in markets_select_clause
    assert "verification_status" not in markets_select_clause
    assert "verification_status" not in prices_select_clause


def test_verified_market_filtering_and_coordinate_validation():
    assert "verification_status = 'verified'" in exporter.MARKETS_QUERY
    assert "latitude is not null" in exporter.MARKETS_QUERY.lower()
    assert "longitude is not null" in exporter.MARKETS_QUERY.lower()
    assert "verification_status = 'verified'" in exporter.LATEST_PRICES_QUERY
    assert "inner join public.markets" in exporter.LATEST_PRICES_QUERY.lower()

    # Reject NULL coordinates
    with pytest.raises(ValueError, match="latitude"):
        exporter.build_markets_payload([("TN", "Chennai", "Koyambedu", "APMC", None, 80.19)])

    # Reject out-of-range coordinates
    with pytest.raises(ValueError, match="Latitude out of valid"):
        exporter.build_markets_payload([("TN", "Chennai", "Koyambedu", "APMC", 95.0, 80.19)])

    # Reject NaN coordinates
    with pytest.raises(ValueError, match="not finite"):
        exporter.build_markets_payload([("TN", "Chennai", "Koyambedu", "APMC", float("nan"), 80.19)])

    # Reject price referencing unverified/unexported market
    _, key_index = exporter.build_markets_payload(_sample_market_rows())
    with pytest.raises(ValueError, match="unverified"):
        exporter.build_prices_latest_payload(
            [("Tamil Nadu", "Vellore", "Unverified Market", date(2026, 11, 15), "Tomato", None, None, 10, 20, 15, "per_quintal")],
            "2026-11-15",
            key_index,
        )


def test_market_key_collision_detection():
    colliding_rows = [
        ("Tamil Nadu", "Vellore", "Vellore-RM", "Regulated Market", 12.91, 79.13),
        ("Tamil Nadu", "Vellore", "Vellore RM", "Regulated Market", 12.92, 79.14),
    ]
    with pytest.raises(ValueError, match="collision"):
        exporter.build_markets_payload(colliding_rows)


def test_deterministic_json_unicode_and_nan_rejection():
    rows_a = _sample_market_rows()
    rows_b = list(reversed(rows_a))

    payload_a, _ = exporter.build_markets_payload(rows_a)
    payload_b, _ = exporter.build_markets_payload(rows_b)

    bytes_a = exporter.serialize_deterministic_json(payload_a)
    bytes_b = exporter.serialize_deterministic_json(payload_b)
    assert bytes_a == bytes_b

    unicode_bytes = exporter.serialize_deterministic_json({"name": "உழவர் சந்தை", "note": "café"})
    unicode_text = unicode_bytes.decode("utf-8")
    assert "உழவர் சந்தை" in unicode_text
    assert "café" in unicode_text

    with pytest.raises(ValueError):
        exporter.serialize_deterministic_json({"bad": float("nan")})
    with pytest.raises(ValueError):
        exporter.serialize_deterministic_json({"bad": float("inf")})


def test_historical_date_freshness_and_counts(tmp_path):
    historical_latest = date(2026, 11, 15)
    historical_min = date(2026, 10, 1)
    ref_date = date(2026, 12, 19)
    gen_time = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)

    cur = FakeCursor(
        market_rows=_sample_market_rows(),
        price_stats=(historical_min, historical_latest, 42),
        price_rows=_sample_price_rows(historical_latest),
    )
    conn = FakeConn(cur, host=TEST_HOST)
    out_dir = tmp_path / "build" / "data"

    manifest = exporter.export_snapshot(
        conn,
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
        generated_at=gen_time,
        reference_date=ref_date,
    )

    assert conn.read_only is True
    assert conn.read_only_at_transaction_entry == [True]
    assert conn.transaction_force_rollback == [True]
    assert manifest["counts"] == {"markets": 2, "prices_total": 42, "prices_latest": 2}
    assert manifest["date_range"] == {
        "min_arrival_date": "2026-10-01",
        "max_arrival_date": "2026-11-15",
        "latest_arrival_date": "2026-11-15",
    }
    assert manifest["freshness"] == {
        "reference_date": "2026-12-19",
        "latest_arrival_date": "2026-11-15",
        "days_since_latest": 34,
        "is_empty": False,
    }

    # Verify latest prices file holds exact historical arrival_date and no forbidden keys
    prices_path = out_dir / "prices_latest.json"
    prices_raw = prices_path.read_bytes()
    prices_doc = json.loads(prices_raw.decode("utf-8"))
    assert prices_doc["arrival_date"] == "2026-11-15"
    assert all(p["arrival_date"] == "2026-11-15" for p in prices_doc["prices"])
    for p in prices_doc["prices"]:
        for forbidden in exporter.FORBIDDEN_EXPORT_FIELDS:
            assert forbidden not in p

    # Verify SHA-256 hash matches manifest
    expected_sha = hashlib.sha256(prices_raw).hexdigest()
    assert manifest["files"]["prices_latest.json"]["sha256"] == expected_sha

    # Confirm the parameterized latest query passed the max arrival_date
    latest_calls = [params for sql, params in cur.executed if "p.arrival_date = %s" in sql]
    assert latest_calls == [(historical_latest,)]


def test_empty_dataset_handling(tmp_path):
    cur = FakeCursor(market_rows=[], price_stats=(None, None, 0), price_rows=[])
    conn = FakeConn(cur, host=TEST_HOST)
    out_dir = tmp_path / "build" / "data"

    manifest = exporter.export_snapshot(
        conn,
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
        generated_at=datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc),
        reference_date=date(2026, 12, 19),
    )

    assert manifest["counts"] == {"markets": 0, "prices_total": 0, "prices_latest": 0}
    assert manifest["date_range"] == {
        "min_arrival_date": None,
        "max_arrival_date": None,
        "latest_arrival_date": None,
    }
    assert manifest["freshness"]["is_empty"] is True
    assert manifest["freshness"]["days_since_latest"] is None

    markets_doc = json.loads((out_dir / "markets.json").read_text(encoding="utf-8"))
    prices_doc = json.loads((out_dir / "prices_latest.json").read_text(encoding="utf-8"))
    assert markets_doc["markets"] == []
    assert prices_doc["prices"] == []
    assert prices_doc["arrival_date"] is None


def test_failed_export_preserves_previous_snapshot_and_cleans_staging(tmp_path):
    parent = tmp_path / "build"
    out_dir = parent / "data"

    # First, publish a valid snapshot
    good_cur = FakeCursor(
        market_rows=_sample_market_rows(),
        price_stats=(date(2026, 11, 15), date(2026, 11, 15), 2),
        price_rows=_sample_price_rows(date(2026, 11, 15)),
    )
    exporter.export_snapshot(
        FakeConn(good_cur, host=TEST_HOST),
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
        generated_at=datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc),
        reference_date=date(2026, 12, 19),
    )
    original_manifest = (out_dir / "manifest.json").read_bytes()
    original_markets = (out_dir / "markets.json").read_bytes()
    original_prices = (out_dir / "prices_latest.json").read_bytes()

    # Failure during validation preserves snapshot and cleans staging
    def failing_validator(_staging_dir):
        raise ValueError("Injected validation failure")

    with pytest.raises(ValueError, match="Injected validation failure"):
        exporter.write_and_publish_snapshot(
            markets_payload={"schema_version": "1.0", "record_count": 0, "markets": []},
            prices_latest_payload={"schema_version": "1.0", "arrival_date": None, "record_count": 0, "prices": []},
            prices_total_count=0,
            min_arrival_date=None,
            max_arrival_date=None,
            output_dir=str(out_dir),
            validator=failing_validator,
        )

    assert (out_dir / "manifest.json").read_bytes() == original_manifest
    assert (out_dir / "markets.json").read_bytes() == original_markets
    assert (out_dir / "prices_latest.json").read_bytes() == original_prices
    assert [p for p in os.listdir(parent) if p.startswith(".export_staging_")] == []

    # Failure during DB query preserves snapshot
    bad_cur = FakeCursor(fail_on="min(p.arrival_date)")
    with pytest.raises(RuntimeError, match="Simulated DB failure"):
        exporter.export_snapshot(
            FakeConn(bad_cur, host=TEST_HOST),
            expected_host=TEST_HOST,
            output_dir=str(out_dir),
        )

    assert (out_dir / "manifest.json").read_bytes() == original_manifest
    assert (out_dir / "markets.json").read_bytes() == original_markets
    assert (out_dir / "prices_latest.json").read_bytes() == original_prices


def test_forbidden_field_rejected_by_validator(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    markets_payload = {
        "schema_version": "1.0",
        "record_count": 1,
        "markets": [{"market_key": "k1", "market_id": 123}],
    }
    prices_payload = {
        "schema_version": "1.0",
        "arrival_date": None,
        "record_count": 0,
        "prices": [],
    }
    m_bytes = exporter.serialize_deterministic_json(markets_payload)
    p_bytes = exporter.serialize_deterministic_json(prices_payload)
    manifest = exporter.build_manifest_payload(
        markets_bytes=m_bytes,
        prices_latest_bytes=p_bytes,
        markets_count=1,
        prices_total_count=0,
        prices_latest_count=0,
        min_arrival_date=None,
        max_arrival_date=None,
    )
    (staging / "markets.json").write_bytes(m_bytes)
    (staging / "prices_latest.json").write_bytes(p_bytes)
    (staging / "manifest.json").write_bytes(exporter.serialize_deterministic_json(manifest))

    with pytest.raises(ValueError, match="Forbidden field 'market_id'"):
        exporter.validate_staged_snapshot(str(staging))


def test_migration_003_least_privilege_static_checks():
    migration_path = Path(__file__).resolve().parent / "migrations" / "003_add_public_exporter_role.sql"
    sql = migration_path.read_text(encoding="utf-8")

    lower = sql.lower()
    assert "create role crop_public_exporter" in lower
    assert "grant usage on schema public to crop_public_exporter" in lower
    assert "grant select (" in lower
    assert "password" not in re.sub(r"--.*", "", lower)
    assert "grant select on table public.schema_migrations" not in lower
    assert "grant usage, select on sequence" not in lower
    assert "grant usage on sequence" not in lower
    assert "information_schema.role_column_grants" in lower
    assert "pg_catalog.pg_roles" in lower
    assert "pg_catalog.pg_auth_members" in lower
    assert "has_sequence_privilege('crop_public_exporter', 'public.markets_market_id_seq', 'select')" in lower
    assert "has_sequence_privilege('crop_public_exporter', 'public.markets_market_id_seq', 'update')" in lower
    assert "has_sequence_privilege('crop_public_exporter', 'public.prices_price_id_seq', 'select')" in lower
    assert "has_sequence_privilege('crop_public_exporter', 'public.prices_price_id_seq', 'update')" in lower


def test_backup_restored_when_second_replace_fails_and_cleaned_on_success(tmp_path):
    parent = tmp_path / "build"
    out_dir = parent / "data"

    # Publish initial snapshot
    good_cur = FakeCursor(
        market_rows=_sample_market_rows(),
        price_stats=(date(2026, 11, 15), date(2026, 11, 15), 2),
        price_rows=_sample_price_rows(date(2026, 11, 15)),
    )
    exporter.export_snapshot(
        FakeConn(good_cur, host=TEST_HOST),
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
        generated_at=datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc),
        reference_date=date(2026, 12, 19),
    )
    original_manifest = (out_dir / "manifest.json").read_bytes()
    original_markets = (out_dir / "markets.json").read_bytes()
    original_prices = (out_dir / "prices_latest.json").read_bytes()

    # Fail on the second os.replace(staging_dir, abs_output) and verify backup is restored
    real_replace = exporter.os.replace
    calls: list[tuple[str, str]] = []

    def fail_second_replace(src, dst):
        calls.append((src, dst))
        if len(calls) == 2:
            raise OSError("Simulated replace failure during swap")
        return real_replace(src, dst)

    with patch.object(exporter.os, "replace", side_effect=fail_second_replace):
        with pytest.raises(OSError, match="Simulated replace failure during swap"):
            exporter.export_snapshot(
                FakeConn(FakeCursor(market_rows=[], price_stats=(None, None, 0), price_rows=[]), host=TEST_HOST),
                expected_host=TEST_HOST,
                output_dir=str(out_dir),
            )

    assert len(calls) == 3  # backup, failed swap, restore
    assert (out_dir / "manifest.json").read_bytes() == original_manifest
    assert (out_dir / "markets.json").read_bytes() == original_markets
    assert (out_dir / "prices_latest.json").read_bytes() == original_prices
    assert [p for p in os.listdir(parent) if p.startswith(".export_backup_")] == []
    assert [p for p in os.listdir(parent) if p.startswith(".export_staging_")] == []

    # Successful overwrite removes backup and staging directories
    exporter.export_snapshot(
        FakeConn(FakeCursor(market_rows=[], price_stats=(None, None, 0), price_rows=[]), host=TEST_HOST),
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
    )
    assert [p for p in os.listdir(parent) if p.startswith(".export_backup_")] == []
    assert [p for p in os.listdir(parent) if p.startswith(".export_staging_")] == []


def test_restore_failure_logs_backup_and_output_paths(tmp_path, caplog):
    parent = tmp_path / "build"
    out_dir = parent / "data"
    out_dir.mkdir(parents=True)
    (out_dir / "manifest.json").write_text("{}", encoding="utf-8")

    staging_dir = parent / "staging"
    staging_dir.mkdir()
    (staging_dir / "manifest.json").write_text("{}", encoding="utf-8")

    real_replace = exporter.os.replace
    calls = 0

    def fail_swap_and_restore(src, dst):
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_replace(src, dst)
        raise OSError(f"Simulated failure #{calls}")

    with patch.object(exporter.os, "replace", side_effect=fail_swap_and_restore):
        with pytest.raises(OSError, match="Simulated failure #2"):
            exporter._publish_staging_directory(str(staging_dir), str(out_dir))

    assert any(".export_backup_" in rec.message and str(out_dir) in rec.message for rec in caplog.records)


def test_markets_without_prices_dataset(tmp_path):
    cur = FakeCursor(
        market_rows=_sample_market_rows(),
        price_stats=(None, None, 0),
        price_rows=[],
    )
    conn = FakeConn(cur, host=TEST_HOST)
    out_dir = tmp_path / "build" / "data"

    manifest = exporter.export_snapshot(
        conn,
        expected_host=TEST_HOST,
        output_dir=str(out_dir),
        generated_at=datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc),
        reference_date=date(2026, 12, 19),
    )

    assert manifest["counts"] == {"markets": 2, "prices_total": 0, "prices_latest": 0}
    assert manifest["freshness"]["is_empty"] is True
    assert manifest["freshness"]["days_since_latest"] is None
    markets_doc = json.loads((out_dir / "markets.json").read_text(encoding="utf-8"))
    prices_doc = json.loads((out_dir / "prices_latest.json").read_text(encoding="utf-8"))
    assert len(markets_doc["markets"]) == 2
    assert prices_doc["arrival_date"] is None
    assert prices_doc["prices"] == []


def test_non_ascii_slug_rejected():
    with pytest.raises(ValueError, match="blank value"):
        exporter.build_market_key("தமிழ்நாடு", "மதுரை", "உழவர் சந்தை")


def test_decimal_nan_modal_price_and_mismatched_arrival_date():
    _, key_index = exporter.build_markets_payload(_sample_market_rows())

    # Decimal NaN in market coordinates
    with pytest.raises(ValueError, match="not finite"):
        exporter.build_markets_payload([("TN", "Chennai", "Koyambedu", "APMC", Decimal("NaN"), Decimal("80.19"))])

    # Decimal NaN in price field
    with pytest.raises(ValueError, match="not finite"):
        exporter.build_prices_latest_payload(
            [
                (
                    "Tamil Nadu",
                    "Madurai",
                    "Madurai (Uzhavar Sandhai)",
                    date(2026, 11, 15),
                    "Tomato",
                    None,
                    None,
                    Decimal("NaN"),
                    Decimal("1800.00"),
                    Decimal("1500.00"),
                    "per_quintal",
                )
            ],
            "2026-11-15",
            key_index,
        )

    # modal_price <= 0
    for bad_modal in (Decimal("0"), Decimal("-5.00")):
        with pytest.raises(ValueError, match="modal_price must be > 0"):
            exporter.build_prices_latest_payload(
                [
                    (
                        "Tamil Nadu",
                        "Madurai",
                        "Madurai (Uzhavar Sandhai)",
                        date(2026, 11, 15),
                        "Tomato",
                        None,
                        None,
                        Decimal("100.00"),
                        Decimal("200.00"),
                        bad_modal,
                        "per_quintal",
                    )
                ],
                "2026-11-15",
                key_index,
            )

    # Mismatched arrival_date
    with pytest.raises(ValueError, match="does not match latest arrival_date"):
        exporter.build_prices_latest_payload(
            _sample_price_rows(arrival=date(2026, 11, 14)),
            "2026-11-15",
            key_index,
        )


def test_main_loads_dotenv_before_reading_env_vars(tmp_path, monkeypatch, caplog):
    env_file = tmp_path / ".env"
    dotenv_host = "ep-dotenv-host.aws.neon.tech"
    dotenv_secret = "dotenv-fake-secret-999"
    dotenv_url = f"postgresql://crop_public_exporter:{dotenv_secret}@{dotenv_host}/neondb?sslmode=verify-full"
    env_file.write_text(
        f"EXPORT_EXPECTED_HOST={dotenv_host}\nEXPORT_DATABASE_URL={dotenv_url}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    fake_conn = FakeConn(FakeCursor(), host=dotenv_host)
    call_order: list[str] = []
    real_load_dotenv = exporter.load_dotenv
    real_get_expected_host = exporter.get_expected_host

    def tracked_load_dotenv(*args, **kwargs):
        call_order.append("load_dotenv")
        assert kwargs.get("override") is False
        return real_load_dotenv(dotenv_path=env_file, override=False)

    def tracked_get_expected_host():
        call_order.append("get_expected_host")
        return real_get_expected_host()

    def tracked_connect(dsn, **kwargs):
        call_order.append("connect")
        assert dsn == dotenv_url
        assert kwargs.get("sslmode") == "verify-full"
        return fake_conn

    fake_manifest = {
        "counts": {"markets": 0, "prices_latest": 0, "prices_total": 0},
        "date_range": {"latest_arrival_date": None},
    }

    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("EXPORT_EXPECTED_HOST", None)
        os.environ.pop("EXPORT_DATABASE_URL", None)
        with (
            patch.object(exporter, "load_dotenv", side_effect=tracked_load_dotenv),
            patch.object(exporter, "get_expected_host", side_effect=tracked_get_expected_host),
            patch.object(exporter.certifi, "where", return_value=__file__),
            patch.object(exporter.psycopg, "connect", side_effect=tracked_connect),
            patch.object(exporter, "export_snapshot", return_value=fake_manifest),
            caplog.at_level("INFO"),
        ):
            rc = exporter.main(["--output-dir", str(tmp_path / "out")])

    assert rc == 0
    assert fake_conn.closed is True
    assert call_order == ["load_dotenv", "get_expected_host", "connect"]
    assert dotenv_secret not in caplog.text
    assert dotenv_url not in caplog.text
    assert dotenv_host not in caplog.text


def test_main_does_not_override_existing_env_vars(tmp_path, monkeypatch, caplog):
    env_file = tmp_path / ".env"
    dotenv_host = "ep-dotenv-should-not-win.aws.neon.tech"
    dotenv_url = f"postgresql://crop_public_exporter:dotenv-pw@{dotenv_host}/neondb?sslmode=verify-full"
    env_file.write_text(
        f"EXPORT_EXPECTED_HOST={dotenv_host}\n"
        f"EXPORT_DATABASE_URL={dotenv_url}\n"
        "UNRELATED_EXISTING_VAR=from_dotenv\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    real_load_dotenv = exporter.load_dotenv
    fake_conn = FakeConn(FakeCursor(), host=TEST_HOST)
    fake_manifest = {
        "counts": {"markets": 0, "prices_latest": 0, "prices_total": 0},
        "date_range": {"latest_arrival_date": None},
    }
    captured_dsn: list[str] = []

    def isolated_load_dotenv(*args, **kwargs):
        assert kwargs.get("override") is False
        return real_load_dotenv(dotenv_path=env_file, override=False)

    def fake_connect(dsn, **kwargs):
        captured_dsn.append(dsn)
        return fake_conn

    preset = {
        "EXPORT_EXPECTED_HOST": TEST_HOST,
        "EXPORT_DATABASE_URL": TEST_URL,
        "UNRELATED_EXISTING_VAR": "from_process",
    }
    with patch.dict(os.environ, preset, clear=False):
        with (
            patch.object(exporter, "load_dotenv", side_effect=isolated_load_dotenv),
            patch.object(exporter.certifi, "where", return_value=__file__),
            patch.object(exporter.psycopg, "connect", side_effect=fake_connect),
            patch.object(exporter, "export_snapshot", return_value=fake_manifest),
            caplog.at_level("INFO"),
        ):
            rc = exporter.main(["--output-dir", str(tmp_path / "out")])

        assert os.environ["EXPORT_EXPECTED_HOST"] == TEST_HOST
        assert os.environ["EXPORT_DATABASE_URL"] == TEST_URL
        assert os.environ["UNRELATED_EXISTING_VAR"] == "from_process"

    assert rc == 0
    assert captured_dsn == [TEST_URL]
    assert "fake-pass" not in caplog.text
    assert TEST_URL not in caplog.text
    assert dotenv_url not in caplog.text


def test_main_missing_expected_host_fails_closed(tmp_path, monkeypatch, caplog):
    env_file = tmp_path / ".env"  # intentionally absent
    monkeypatch.chdir(tmp_path)
    real_load_dotenv = exporter.load_dotenv

    def isolated_load_dotenv(*args, **kwargs):
        assert kwargs.get("override") is False
        return real_load_dotenv(dotenv_path=env_file, override=False)

    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("EXPORT_EXPECTED_HOST", None)
        os.environ.pop("EXPORT_DATABASE_URL", None)
        with (
            patch.object(exporter, "load_dotenv", side_effect=isolated_load_dotenv),
            patch.object(exporter.psycopg, "connect") as mock_connect,
            caplog.at_level("ERROR"),
        ):
            rc = exporter.main(["--output-dir", str(tmp_path / "out")])

    assert rc == 1
    mock_connect.assert_not_called()
    assert "EXPORT_EXPECTED_HOST" in caplog.text


def test_main_missing_export_database_url_fails_closed(tmp_path, monkeypatch, caplog):
    env_file = tmp_path / ".env"
    env_file.write_text(f"EXPORT_EXPECTED_HOST={TEST_HOST}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    real_load_dotenv = exporter.load_dotenv

    def isolated_load_dotenv(*args, **kwargs):
        assert kwargs.get("override") is False
        return real_load_dotenv(dotenv_path=env_file, override=False)

    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("EXPORT_EXPECTED_HOST", None)
        os.environ.pop("EXPORT_DATABASE_URL", None)
        with (
            patch.object(exporter, "load_dotenv", side_effect=isolated_load_dotenv),
            patch.object(exporter.psycopg, "connect") as mock_connect,
            caplog.at_level("ERROR"),
        ):
            rc = exporter.main(["--output-dir", str(tmp_path / "out")])

    assert rc == 1
    mock_connect.assert_not_called()
    assert "EXPORT_DATABASE_URL" in caplog.text
    assert TEST_HOST not in caplog.text
