import json
import os
import pytest
from transform import transform_batch, compute_file_sha256


def _write_batch(tmp_path, batch_id, records):
    raw_dir = tmp_path / "raw" / batch_id
    raw_dir.mkdir(parents=True)
    with open(raw_dir / "page_0001_offset_0.json", "w", encoding="utf-8") as f:
        json.dump({"records": records}, f)

    manifest_path = tmp_path / f"{batch_id}.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"batch_id": batch_id, "complete": True}, f)

    mapping_path = tmp_path / "mapping.json"
    with open(mapping_path, "w", encoding="utf-8") as f:
        json.dump({
            "mapping_version": "test_v1",
            "mappings": [
                {
                    "source_state": "Tamil Nadu",
                    "source_district": "Chengalpet",
                    "source_market": "Pallavaram(Uzhavar Sandhai )",
                    "target_state": "Tamil Nadu",
                    "target_district": "Chengalpattu",
                    "target_market": "Pallavaram(Uzhavar Sandhai )",
                    "target_market_id": 101,
                    "classification": "VERIFIED_SPELLING_VARIANT",
                    "evidence_reference": "test",
                }
            ],
            "quarantine_reasons": {
                "Tamil Nadu|Mayiladuthurai|Sirkali(Uzhavar Sandhai )": "ADMIN_BOUNDARY_EXCLUDED",
                "Tamil Nadu|Vellore|Vellore RM": "NEEDS_REVIEW",
                "Tamil Nadu|Tirunelveli|Valliyur RM": "UNMATCHED",
            },
        }, f)

    return raw_dir, manifest_path, mapping_path


def test_transform_batch_mapping_quarantine_and_manifest(tmp_path):
    records = [
        # Exact duplicate pair
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "  green   gram ", "variety": "  Other  ", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "100", "max_price": "200", "modal_price": "150"},
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "  green   gram ", "variety": "  Other  ", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "100", "max_price": "200", "modal_price": "150"},
        # Quarantined: ADMIN_BOUNDARY_EXCLUDED, NEEDS_REVIEW, UNMATCHED (with duplicate preserved)
        {"state": "Tamil Nadu", "district": "Mayiladuthurai", "market": "Sirkali(Uzhavar Sandhai )", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
        {"state": "Tamil Nadu", "district": "Vellore", "market": "Vellore RM", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
        {"state": "Tamil Nadu", "district": "Tirunelveli", "market": "Valliyur RM", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
        {"state": "Tamil Nadu", "district": "Tirunelveli", "market": "Valliyur RM", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
    ]
    raw_dir, manifest_path, mapping_path = _write_batch(tmp_path, "batch_01", records)
    out_csv = tmp_path / "processed" / "batch_01.csv"
    q_csv = tmp_path / "quarantine" / "batch_01_unresolved.csv"

    res = transform_batch(str(raw_dir), str(out_csv), manifest_path=str(manifest_path), mapping_path=str(mapping_path), quarantine_csv=str(q_csv))
    assert res["processed_record_count"] == 1
    assert res["processed_duplicates_removed"] == 1
    assert res["quarantine_record_count"] == 4
    assert res["quarantine_unique_record_count"] == 3
    assert res["quarantine_reason_counts"] == {"UNMATCHED": 2, "ADMIN_BOUNDARY_EXCLUDED": 1, "NEEDS_REVIEW": 1}

    import pandas as pd
    df_out = pd.read_csv(out_csv)
    assert df_out.loc[0, "commodity"] == "Green Gram"
    assert df_out.loc[0, "variety"] == "Other"
    assert df_out.loc[0, "source_commodity"] == "  green   gram "
    assert df_out.loc[0, "source_variety"] == "  Other  "
    assert df_out.loc[0, "source_district"] == "Chengalpet"
    assert df_out.loc[0, "target_district"] == "Chengalpattu"
    assert df_out.loc[0, "target_market_id"] == 101

    df_q = pd.read_csv(q_csv)
    expected_q_headers = [
        "state", "district", "market", "commodity", "variety", "grade",
        "arrival_date", "min_price", "max_price", "modal_price",
        "batch_id", "quarantine_reason",
    ]
    assert list(df_q.columns) == expected_q_headers
    assert len(df_q) == 4

    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["transformation_complete"] is True
    assert m["processed_file_sha256"] == compute_file_sha256(str(out_csv))
    assert m["quarantine_file_sha256"] == compute_file_sha256(str(q_csv))


def test_transform_batch_zero_quarantine_writes_headers_and_checksum(tmp_path):
    import pandas as pd

    records = [
        # All records map cleanly; includes an exact duplicate pair
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "10/12/2026", "min_price": "100", "max_price": "200", "modal_price": "150"},
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "10/12/2026", "min_price": "100", "max_price": "200", "modal_price": "150"},
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "Onion", "variety": "Local", "grade": "FAQ", "arrival_date": "10/12/2026", "min_price": "200", "max_price": "300", "modal_price": "250"},
    ]
    raw_dir, manifest_path, mapping_path = _write_batch(tmp_path, "batch_zero_q", records)
    out_csv = tmp_path / "processed" / "batch_zero_q.csv"
    q_csv = tmp_path / "quarantine" / "batch_zero_q_unresolved.csv"

    res = transform_batch(
        str(raw_dir),
        str(out_csv),
        manifest_path=str(manifest_path),
        mapping_path=str(mapping_path),
        quarantine_csv=str(q_csv),
    )

    assert res["processed_input_record_count"] == 3
    assert res["processed_record_count"] == 2
    assert res["processed_duplicates_removed"] == 1
    assert res["quarantine_record_count"] == 0
    assert res["quarantine_unique_record_count"] == 0
    assert res["quarantine_reason_counts"] == {}
    assert q_csv.is_file()

    expected_q_headers = [
        "state", "district", "market", "commodity", "variety", "grade",
        "arrival_date", "min_price", "max_price", "modal_price",
        "batch_id", "quarantine_reason",
    ]
    df_q = pd.read_csv(q_csv)
    assert list(df_q.columns) == expected_q_headers
    assert len(df_q) == 0

    expected_q_sha = compute_file_sha256(str(q_csv))
    assert res["quarantine_file_sha256"] == expected_q_sha

    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["transformation_complete"] is True
    assert m["processed_input_record_count"] == 3
    assert m["processed_record_count"] == 2
    assert m["processed_duplicates_removed"] == 1
    assert m["processed_file_sha256"] == compute_file_sha256(str(out_csv))
    assert m["quarantine_record_count"] == 0
    assert m["quarantine_unique_record_count"] == 0
    assert m["quarantine_reason_counts"] == {}
    assert m["quarantine_file_sha256"] == expected_q_sha
    assert m["quarantine_file_path"] == str(q_csv).replace("\\", "/")

    # Existing overwrite prevention must also protect an empty quarantine CSV
    with pytest.raises(FileExistsError):
        transform_batch(
            str(raw_dir),
            str(tmp_path / "processed" / "batch_zero_q_retry.csv"),
            manifest_path=str(manifest_path),
            mapping_path=str(mapping_path),
            quarantine_csv=str(q_csv),
        )


def test_save_processed_data_default_skips_empty(tmp_path):
    import pandas as pd
    from transform import save_processed_data

    empty_df = pd.DataFrame(columns=["state", "district"])
    target = tmp_path / "empty.csv"
    assert save_processed_data(empty_df, str(target)) is None
    assert not target.exists()


def test_normalization_collision_gate_stops(tmp_path):
    records = [
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "Green Gram", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "100", "max_price": "200", "modal_price": "150"},
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "green  gram", "variety": " Local ", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "110", "max_price": "210", "modal_price": "160"},
    ]
    raw_dir, manifest_path, mapping_path = _write_batch(tmp_path, "batch_02", records)
    out_csv = tmp_path / "processed" / "batch_02.csv"
    q_csv = tmp_path / "quarantine" / "batch_02_unresolved.csv"

    with pytest.raises(ValueError, match="Normalization collision gate failed"):
        transform_batch(str(raw_dir), str(out_csv), manifest_path=str(manifest_path), mapping_path=str(mapping_path), quarantine_csv=str(q_csv))
    assert not out_csv.exists()


def test_overwrite_prevention(tmp_path):
    records = [
        {"state": "Tamil Nadu", "district": "Chengalpet", "market": "Pallavaram(Uzhavar Sandhai )", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
    ]
    raw_dir, manifest_path, mapping_path = _write_batch(tmp_path, "batch_03", records)
    out_csv = tmp_path / "processed" / "batch_03.csv"
    out_csv.parent.mkdir(parents=True)
    out_csv.write_text("existing", encoding="utf-8")

    with pytest.raises(FileExistsError):
        transform_batch(str(raw_dir), str(out_csv), manifest_path=str(manifest_path), mapping_path=str(mapping_path))

    with pytest.raises(ValueError, match="Refusing to overwrite historical data/processed_prices.csv"):
        transform_batch(str(raw_dir), os.path.join("data", "processed_prices.csv"))
