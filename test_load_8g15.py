import hashlib
import json
from contextlib import nullcontext
import pandas as pd
import pytest
from psycopg.pq import TransactionStatus

import load


class FakeCursor:
    def __init__(self, market_rows=None, insert_rowcount=1):
        self.market_rows = market_rows if market_rows is not None else []
        self.insert_rowcount = insert_rowcount
        self.executed = []
        self.executemany_calls = []
        self._last_rows = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        s = " ".join(sql.split()).lower()
        if "select current_database" in s:
            self._last_rows = [("neondb",)]
        elif "select session_user" in s:
            self._last_rows = [("crop_pipeline_app", "crop_pipeline_app") + (False,) * 10]
        elif "from public.markets" in s:
            self._last_rows = self.market_rows
        else:
            self._last_rows = []

    def fetchone(self):
        return self._last_rows[0] if self._last_rows else None

    def fetchall(self):
        return self._last_rows

    def executemany(self, sql, seq, returning=False):
        self.executemany_calls.append((sql, list(seq)))
        self.rowcount = self.insert_rowcount


class FakeConn:
    def __init__(self, cur):
        self._cur = cur
        self.autocommit = False
        self.info = type("Info", (), {"transaction_status": TransactionStatus.IDLE})()

    def transaction(self, force_rollback=True):
        self.info.transaction_status = TransactionStatus.INTRANS
        return nullcontext()

    def cursor(self):
        return self._cur


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _write_mapped_csv_and_manifest(tmp_path, rows, batch_id="batch_test_01", manifest_overrides=None):
    csv_path = tmp_path / f"{batch_id}.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    manifest_path = tmp_path / f"{batch_id}.json"
    manifest = {
        "batch_id": batch_id,
        "complete": True,
        "transformation_complete": True,
        "processed_record_count": len(rows),
        "processed_file_sha256": _sha256(csv_path),
    }
    if manifest_overrides:
        manifest.update(manifest_overrides)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    return str(csv_path), str(manifest_path)


def _sample_mapped_row(**overrides):
    row = {
        "state": "Tamil Nadu",
        "district": "Chengalpet",
        "market": "Pallavaram(Uzhavar Sandhai )",
        "commodity": "Tomato",
        "variety": "Local",
        "grade": "FAQ",
        "arrival_date": "2026-12-09",
        "min_price": 100,
        "max_price": 200,
        "modal_price": 150,
        "source_state": "Tamil Nadu",
        "source_district": "Chengalpet",
        "source_market": "Pallavaram(Uzhavar Sandhai )",
        "source_commodity": "Tomato",
        "source_variety": "Local",
        "batch_id": "batch_test_01",
        "target_state": "Tamil Nadu",
        "target_district": "Chengalpattu",
        "target_market": "Pallavaram(Uzhavar Sandhai )",
        "target_market_id": 101,
        "mapping_classification": "VERIFIED_SPELLING_VARIANT",
    }
    row.update(overrides)
    return row


def test_mapped_batch_success_and_accounting(tmp_path):
    csv_path, manifest_path = _write_mapped_csv_and_manifest(
        tmp_path,
        [_sample_mapped_row(), _sample_mapped_row(commodity="Onion")],
    )
    cur = FakeCursor(
        market_rows=[(101, "Tamil Nadu", "Chengalpattu", "Pallavaram(Uzhavar Sandhai )", "verified", 12.96, 80.15)],
        insert_rowcount=1,
    )
    conn = FakeConn(cur)
    metrics = load.load_data(conn, prices_csv=csv_path, batch_id="batch_test_01", test_mode=True, manifest_path=manifest_path)
    assert metrics["total_input_records"] == 2
    assert metrics["inserted_records"] == 1
    assert metrics["skipped_records"] == 1
    assert metrics["rejected_records"] == 0
    assert metrics["total_input_records"] == metrics["inserted_records"] + metrics["skipped_records"] + metrics["rejected_records"]
    assert cur.executemany_calls[0][1][0]["market_id"] == 101
    assert cur.executemany_calls[0][1][0]["source_batch"] == "batch_test_01"


@pytest.mark.parametrize(
    "market_rows,err_match",
    [
        ([], "does not exist"),
        ([(101, "Kerala", "Chengalpattu", "Pallavaram(Uzhavar Sandhai )", "verified", 12.96, 80.15)], "state mismatch"),
        ([(101, "Tamil Nadu", "OtherDist", "Pallavaram(Uzhavar Sandhai )", "verified", 12.96, 80.15)], "district mismatch"),
        ([(101, "Tamil Nadu", "Chengalpattu", "OtherMkt", "verified", 12.96, 80.15)], "market_name mismatch"),
        ([(101, "Tamil Nadu", "Chengalpattu", "Pallavaram(Uzhavar Sandhai )", "NEEDS_REVIEW", 12.96, 80.15)], "not verified"),
        ([(101, "Tamil Nadu", "Chengalpattu", "Pallavaram(Uzhavar Sandhai )", "verified", None, 80.15)], "missing coordinates"),
    ],
)
def test_mapped_target_validation_failures_abort_before_insert(tmp_path, market_rows, err_match):
    csv_path, manifest_path = _write_mapped_csv_and_manifest(tmp_path, [_sample_mapped_row()])
    cur = FakeCursor(market_rows=market_rows)
    conn = FakeConn(cur)
    with pytest.raises(ValueError, match=err_match):
        load.load_data(conn, prices_csv=csv_path, batch_id="batch_test_01", test_mode=True, manifest_path=manifest_path)
    assert len(cur.executemany_calls) == 0


def test_partial_mapped_csv_rejected(tmp_path):
    row = _sample_mapped_row()
    del row["target_market_id"]
    csv_path = tmp_path / "partial.csv"
    pd.DataFrame([row]).to_csv(csv_path, index=False)
    with pytest.raises(ValueError, match="Partial mapped CSV rejected"):
        load.prepare_price_records(str(csv_path), "batch_test_01")


def test_historical_baseline_exact_lookup_compatible(tmp_path):
    csv_path = tmp_path / "baseline.csv"
    pd.DataFrame([{
        "state": "Tamil Nadu",
        "district": "Ariyalur",
        "market": "Ariyalur(Uzhavar Sandhai)",
        "commodity": "Tomato",
        "variety": "Local",
        "grade": "FAQ",
        "arrival_date": "2026-09-10",
        "min_price": 100,
        "max_price": 200,
        "modal_price": 150,
    }]).to_csv(csv_path, index=False)
    cur = FakeCursor(market_rows=[("Tamil Nadu", "Ariyalur", "Ariyalur(Uzhavar Sandhai)", 55)], insert_rowcount=1)
    conn = FakeConn(cur)
    metrics = load.load_data(conn, prices_csv=str(csv_path), batch_id="tamil_nadu_20260910_baseline", test_mode=True)
    assert metrics["inserted_records"] == 1
    assert cur.executemany_calls[0][1][0]["market_id"] == 55


def test_manifest_and_batch_id_validation_failures(tmp_path):
    # CSV batch_id mismatch
    csv_path, manifest_path = _write_mapped_csv_and_manifest(tmp_path, [_sample_mapped_row(batch_id="wrong_batch")])
    with pytest.raises(ValueError, match="CSV batch_id"):
        load.prepare_price_records(csv_path, "batch_test_01")

    # Incomplete manifest
    csv_path, manifest_path = _write_mapped_csv_and_manifest(tmp_path, [_sample_mapped_row()], manifest_overrides={"transformation_complete": False})
    with pytest.raises(ValueError, match="transformation_complete"):
        load.load_data(FakeConn(FakeCursor()), prices_csv=csv_path, batch_id="batch_test_01", test_mode=True, manifest_path=manifest_path)

    # SHA-256 mismatch
    csv_path, manifest_path = _write_mapped_csv_and_manifest(tmp_path, [_sample_mapped_row()], manifest_overrides={"processed_file_sha256": "0" * 64})
    with pytest.raises(ValueError, match="SHA-256 does not match"):
        load.load_data(FakeConn(FakeCursor()), prices_csv=csv_path, batch_id="batch_test_01", test_mode=True, manifest_path=manifest_path)

    # Record count mismatch
    csv_path, manifest_path = _write_mapped_csv_and_manifest(tmp_path, [_sample_mapped_row()], manifest_overrides={"processed_record_count": 999})
    with pytest.raises(ValueError, match="processed_record_count"):
        load.load_data(FakeConn(FakeCursor()), prices_csv=csv_path, batch_id="batch_test_01", test_mode=True, manifest_path=manifest_path)
