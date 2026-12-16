import json
import os
from collections import Counter

import pandas as pd
import pytest

from transform import compute_file_sha256, transform_batch

V2_RAW_DIR = "data/raw/tamil_nadu_20261209_refresh_01"
V2_MAPPING_PATH = "data/mappings/tamil_nadu_20261209_refresh_01_scenario_a_v2.json"
V2_PROCESSED_PATH = "data/processed/tamil_nadu_20261209_refresh_01_scenario_a_v2.csv"
V2_QUARANTINE_PATH = "data/quarantine/tamil_nadu_20261209_refresh_01_scenario_a_v2_unresolved.csv"
V2_MANIFEST_PATH = "data/manifests/tamil_nadu_20261209_refresh_01_scenario_a_v2.json"
V1_LOCAL_ARTIFACTS = [
    "data/processed_prices.csv",
    "data/processed/tamil_nadu_20261209_refresh_01.csv",
    "data/quarantine/tamil_nadu_20261209_refresh_01_unresolved.csv",
]


def test_v2_mapping_counts_and_exclusions():
    with open(V2_MAPPING_PATH, "r", encoding="utf-8") as f:
        mapping = json.load(f)

    assert mapping["mapping_version"] == "tamil_nadu_20261209_refresh_01_scenario_a_v2"
    assert mapping["accepted_count"] == 164
    assert mapping["exact_match_count"] == 126
    assert mapping["verified_variant_count"] == 38
    assert len(mapping["mappings"]) == 164

    class_counts = Counter(m["classification"] for m in mapping["mappings"])
    assert class_counts["EXACT_MATCH"] == 126
    assert class_counts["VERIFIED_SPELLING_VARIANT"] == 38

    target_ids = {m["target_market_id"] for m in mapping["mappings"]}
    assert 366 not in target_ids
    assert 400 not in target_ids

    q_reasons = mapping["quarantine_reasons"]
    assert len(q_reasons) == 30
    q_counts = Counter(q_reasons.values())
    assert q_counts["NEEDS_REVIEW"] == 20
    assert q_counts["ADMIN_BOUNDARY_EXCLUDED"] == 2
    assert q_counts["UNMATCHED"] == 8

    key_366 = "Tamil Nadu|Thiruppur|Tiruppur (North) (Uzhavar Sandhai )"
    key_400 = "Tamil Nadu|Vellore|Perampet(Uzhavar Sandhai)"
    assert q_reasons[key_366] == "NEEDS_REVIEW"
    assert q_reasons[key_400] == "NEEDS_REVIEW"

    # Excluded source keys must not appear in accepted mappings
    accepted_keys = {
        f"{m['source_state'].strip()}|{m['source_district'].strip()}|{m['source_market'].strip()}"
        for m in mapping["mappings"]
    }
    assert key_366 not in accepted_keys
    assert key_400 not in accepted_keys


@pytest.mark.skipif(
    not (os.path.exists(V2_PROCESSED_PATH) and os.path.exists(V2_QUARANTINE_PATH)),
    reason="Requires local gitignored artifacts in data/processed/ and data/quarantine/",
)
def test_v2_outputs_reconciliation_and_no_excluded_markets():
    df_proc = pd.read_csv(V2_PROCESSED_PATH)
    df_quar = pd.read_csv(V2_QUARANTINE_PATH)

    assert len(df_proc) == 5927
    assert len(df_quar) == 912

    # All 164 accepted market IDs represented, neither 366 nor 400 present
    proc_ids = set(df_proc["target_market_id"].unique())
    assert len(proc_ids) == 164
    assert 366 not in proc_ids
    assert 400 not in proc_ids

    # No duplicate production natural keys
    nk_cols = ["arrival_date", "target_market_id", "commodity", "variety", "grade"]
    assert not df_proc.duplicated(subset=nk_cols).any()

    # Quarantine reason counts and duplicate preservation
    q_counts = df_quar["quarantine_reason"].value_counts().to_dict()
    assert q_counts == {
        "NEEDS_REVIEW": 775,
        "UNMATCHED": 75,
        "ADMIN_BOUNDARY_EXCLUDED": 62,
    }
    q_unique = len(df_quar.drop(columns=["quarantine_reason"]).drop_duplicates())
    assert q_unique == 846
    assert len(df_quar) - q_unique == 66

    # Excluded markets appear in quarantine as NEEDS_REVIEW with no target_market_id
    assert "target_market_id" not in df_quar.columns
    tiruppur_rows = df_quar[
        (df_quar["district"].str.strip() == "Thiruppur")
        & (df_quar["market"].str.strip() == "Tiruppur (North) (Uzhavar Sandhai )")
    ]
    vellore_rows = df_quar[
        (df_quar["district"].str.strip() == "Vellore")
        & (df_quar["market"].str.strip() == "Perampet(Uzhavar Sandhai)")
    ]
    assert len(tiruppur_rows) > 0
    assert len(vellore_rows) > 0
    assert (tiruppur_rows["quarantine_reason"] == "NEEDS_REVIEW").all()
    assert (vellore_rows["quarantine_reason"] == "NEEDS_REVIEW").all()


@pytest.mark.skipif(
    not (os.path.exists(V2_PROCESSED_PATH) and os.path.exists(V2_QUARANTINE_PATH)),
    reason="Requires local gitignored artifacts in data/processed/ and data/quarantine/",
)
def test_v2_manifest_integrity_and_reconciliation():
    with open(V2_MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["batch_id"] == "tamil_nadu_20261209_refresh_01"
    assert manifest["complete"] is True
    assert manifest["transformation_complete"] is True
    assert manifest["mapping_version"] == "tamil_nadu_20261209_refresh_01_scenario_a_v2"
    assert manifest["mapping_file_sha256"] == compute_file_sha256(V2_MAPPING_PATH)
    assert manifest["processed_record_count"] == 5927
    assert manifest["processed_input_record_count"] == 6161
    assert manifest["processed_duplicates_removed"] == 234
    assert manifest["processed_file_sha256"] == compute_file_sha256(V2_PROCESSED_PATH)
    assert manifest["quarantine_record_count"] == 912
    assert manifest["quarantine_unique_record_count"] == 846
    assert manifest["quarantine_file_sha256"] == compute_file_sha256(V2_QUARANTINE_PATH)
    assert manifest["quarantine_reason_counts"] == {
        "NEEDS_REVIEW": 775,
        "UNMATCHED": 75,
        "ADMIN_BOUNDARY_EXCLUDED": 62,
    }
    assert (
        manifest["processed_record_count"]
        + manifest["processed_duplicates_removed"]
        + manifest["quarantine_record_count"]
        == manifest["fetched_records"]
        == 7073
    )


@pytest.mark.skipif(
    not (
        os.path.isdir(V2_RAW_DIR)
        and os.path.exists(V2_PROCESSED_PATH)
        and os.path.exists(V2_QUARANTINE_PATH)
    ),
    reason="Requires local gitignored artifacts in data/raw/, data/processed/, and data/quarantine/",
)
def test_versioned_output_overwrite_prevention():
    with pytest.raises(FileExistsError):
        transform_batch(
            V2_RAW_DIR,
            V2_PROCESSED_PATH,
            mapping_path=V2_MAPPING_PATH,
            quarantine_csv=V2_QUARANTINE_PATH,
        )

    with pytest.raises(ValueError, match="Refusing to overwrite historical data/processed_prices.csv"):
        transform_batch(
            V2_RAW_DIR,
            os.path.join("data", "processed_prices.csv"),
        )


def test_normalization_collision_rejection(tmp_path):
    raw_dir = tmp_path / "raw" / "batch_collision"
    raw_dir.mkdir(parents=True)
    records = [
        {"state": "Tamil Nadu", "district": "Ariyalur", "market": "Ariyalur(Uzhavar Sandhai)", "commodity": "Tomato", "variety": "Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "10", "max_price": "20", "modal_price": "15"},
        {"state": "Tamil Nadu", "district": "Ariyalur", "market": "Ariyalur(Uzhavar Sandhai)", "commodity": "tomato ", "variety": " Local", "grade": "FAQ", "arrival_date": "09/12/2026", "min_price": "12", "max_price": "22", "modal_price": "18"},
    ]
    with open(raw_dir / "page_0001.json", "w", encoding="utf-8") as f:
        json.dump({"records": records}, f)

    out_csv = tmp_path / "out.csv"
    q_csv = tmp_path / "q.csv"
    with pytest.raises(ValueError, match="Normalization collision gate failed"):
        transform_batch(str(raw_dir), str(out_csv), mapping_path=V2_MAPPING_PATH, quarantine_csv=str(q_csv))
    assert not out_csv.exists()


@pytest.mark.skipif(
    not all(os.path.exists(p) for p in V1_LOCAL_ARTIFACTS),
    reason="Requires local gitignored artifacts in data/processed/ and data/quarantine/",
)
def test_historical_baseline_and_v1_preserved():
    assert compute_file_sha256("data/processed_prices.csv").upper() == "32F73694B4B3E8305F513F4D02A4A98A3FC38509234BA336EFDD8BE50B00CD69"
    assert compute_file_sha256("data/market_coordinates.json").upper() == "4ADB47813535EE72425CABA21DFAF3DD8A3C981FDBD93B68E988D2AD33EC7AD3"
    assert compute_file_sha256("data/processed/tamil_nadu_20261209_refresh_01.csv").upper() == "B9CE1CA72A09BE425781A7C4720334CE5599AB5DFBC3C0DEBDB2D5F66D3A896F"
    assert compute_file_sha256("data/quarantine/tamil_nadu_20261209_refresh_01_unresolved.csv").upper() == "740252A73976E2BD867BD70F04E1AF260C80034F4E615257E0DF9649A20633C5"
    assert compute_file_sha256("data/mappings/tamil_nadu_20261209_refresh_01_scenario_a.json").upper() == "2937C2C74DB6E151AF224FAAB4A3CD085B34BCBBA564E7E74D620EAAA63BBB38"
    assert compute_file_sha256("data/manifests/tamil_nadu_20261209_refresh_01.json").upper() == "F0E5B72E0AE39512A71D16BA7A955F5391DDCA7686ACF740FC37C6A2C410B7D0"
