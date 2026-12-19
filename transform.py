import argparse
import hashlib
import os
import glob
import json
import logging
import pandas as pd
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def load_raw_files(raw_dir="data/raw"):
    """
    Find JSON files under raw_dir, read the 'records' lists,
    and combine them into a pandas DataFrame.
    """
    if not os.path.exists(raw_dir):
        logging.warning(f"Directory {raw_dir} does not exist.")
        return None

    json_files = glob.glob(os.path.join(raw_dir, "*.json"))

    if not json_files:
        logging.warning(f"No JSON files found in {raw_dir}. Processing cannot continue.")
        return None

    all_records = []
    for filepath in json_files:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records = data.get("records", [])
                all_records.extend(records)
        except Exception as e:
            logging.error(f"Failed to read or parse {filepath}: {e}")

    if not all_records:
        logging.warning("No records extracted from the available raw JSON files.")
        return pd.DataFrame()

    return pd.DataFrame(all_records)

def normalize_whitespace(series):
    """Strip leading/trailing whitespace and collapse internal whitespace to single spaces."""
    return series.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)


def clean_data(df):
    """
    Apply Phase 3 data cleaning and transformation steps to the DataFrame.
    """
    if df.empty:
        return df, {}

    # STEP 3 - STANDARDIZE COLUMN NAMES
    df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

    # Ensure required columns are present (allow optional variety and grade)
    required_cols = ["state", "district", "market", "commodity", "arrival_date", "min_price", "max_price", "modal_price"]
    missing_cols = [col for col in required_cols if col not in df.columns]

    if missing_cols:
        logging.error(f"Missing required columns in raw data: {missing_cols}")
        raise ValueError(f"Schema mismatch: missing {missing_cols}")

    # For reporting
    stats = {"input_rows": len(df)}

    # STEP 4 - REMOVE EXACT DUPLICATES
    before_dedup = len(df)
    df = df.drop_duplicates().copy()
    after_dedup = len(df)
    stats["duplicates_removed"] = before_dedup - after_dedup

    # STEP 5 - CLEAN PRICE COLUMNS
    price_cols = ["min_price", "max_price", "modal_price"]
    for col in price_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Remove invalid modal prices
    before_price_filter = len(df)
    df = df.dropna(subset=["modal_price"])
    stats["missing_modal_price_removed"] = before_price_filter - len(df)

    before_zero_filter = len(df)
    df = df[df["modal_price"] > 0]
    stats["invalid_modal_price_removed"] = before_zero_filter - len(df)

    # STEP 6 - NORMALIZE COMMODITY AND VARIETY NAMES
    if "commodity" in df.columns:
        if "source_commodity" not in df.columns:
            df["source_commodity"] = df["commodity"].astype(str)
        df["commodity"] = normalize_whitespace(df["commodity"]).str.title()
    if "variety" in df.columns:
        if "source_variety" not in df.columns:
            df["source_variety"] = df["variety"].astype(str)
        df["variety"] = normalize_whitespace(df["variety"])

    # STEP 7 - NORMALIZE MARKET NAMES
    if "market" in df.columns:
        df["market"] = df["market"].astype(str).str.strip().str.title()

    # STEP 8 - HANDLE STATE AND DISTRICT
    if "state" in df.columns:
        df["state"] = df["state"].astype(str).str.strip().str.title()
    if "district" in df.columns:
        df["district"] = df["district"].astype(str).str.strip().str.title()

    # STEP 9 - PARSE ARRIVAL DATE (dayfirst=True because DD/MM/YYYY)
    if "arrival_date" in df.columns:
        df["arrival_date"] = pd.to_datetime(df["arrival_date"], dayfirst=True, errors="coerce")

        # Remove invalid dates
        before_date_filter = len(df)
        df = df.dropna(subset=["arrival_date"])
        stats["invalid_dates_removed"] = before_date_filter - len(df)

    # Convert date to string for consistent CSV output
    if "arrival_date" in df.columns:
        df["arrival_date"] = df["arrival_date"].dt.strftime('%Y-%m-%d')

    stats["output_rows"] = len(df)
    return df, stats

def validate_data(df, stats):
    """
    Log data quality report.
    """
    logging.info("--- Data Quality Report ---")
    logging.info(f"Input row count: {stats.get('input_rows', 0)}")
    logging.info(f"Output row count: {stats.get('output_rows', 0)}")
    logging.info(f"Exact duplicates removed: {stats.get('duplicates_removed', 0)}")
    logging.info(f"Rows removed (missing modal_price): {stats.get('missing_modal_price_removed', 0)}")
    logging.info(f"Rows removed (modal_price <= 0): {stats.get('invalid_modal_price_removed', 0)}")
    logging.info(f"Rows removed (invalid dates): {stats.get('invalid_dates_removed', 0)}")

    if not df.empty:
        logging.info("Missing values by column:")
        missing_counts = df.isnull().sum()
        for col, count in missing_counts.items():
            logging.info(f"  {col}: {count}")

        logging.info(f"Number of unique commodities: {df['commodity'].nunique()}")
        logging.info(f"Number of unique markets: {df['market'].nunique()}")
        logging.info(f"Min arrival_date: {df['arrival_date'].min()}")
        logging.info(f"Max arrival_date: {df['arrival_date'].max()}")

def save_processed_data(df, output_path="data/processed_prices.csv", allow_empty=False):
    """
    Save the cleaned DataFrame to CSV atomically.
    """
    if df.empty and not allow_empty:
        logging.warning("DataFrame is empty. Nothing to save.")
        return None

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    tmp_path = f"{output_path}.tmp"
    df.to_csv(tmp_path, index=False)
    os.replace(tmp_path, output_path)
    logging.info(f"Processed data saved to {output_path}")
    return output_path


def compute_file_sha256(filepath):
    """Return SHA-256 hex digest for a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def transform_batch(input_dir, output_csv, manifest_path=None, mapping_path=None, quarantine_csv=None):
    """Transform only the specified batch directory, optionally applying explicit market mapping and quarantine."""
    if not input_dir or not os.path.isdir(input_dir):
        raise FileNotFoundError(f"Input batch directory not found: {input_dir}")
    if os.path.abspath(output_csv) == os.path.abspath(os.path.join("data", "processed_prices.csv")):
        raise ValueError("Refusing to overwrite historical data/processed_prices.csv.")
    if os.path.exists(output_csv):
        raise FileExistsError(f"Refusing to overwrite existing output file: {output_csv}")
    if quarantine_csv and os.path.exists(quarantine_csv):
        raise FileExistsError(f"Refusing to overwrite existing quarantine file: {quarantine_csv}")

    manifest = None
    dir_batch = os.path.basename(os.path.normpath(input_dir))
    if manifest_path:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        if manifest.get("complete") is not True:
            raise ValueError("Cannot transform incomplete extraction manifest (complete != True).")
        if manifest.get("batch_id") != dir_batch:
            raise ValueError(
                f"Manifest batch_id '{manifest.get('batch_id')}' does not match input directory '{dir_batch}'."
            )
        manifest["transformation_complete"] = False

    df_raw = load_raw_files(raw_dir=input_dir)
    if df_raw is None or df_raw.empty:
        raise ValueError(f"No records found in batch directory: {input_dir}")

    if not mapping_path:
        df_clean, stats = clean_data(df_raw)
        validate_data(df_clean, stats)
        if df_clean.empty:
            raise ValueError("Transformation produced 0 valid rows.")
        save_processed_data(df_clean, output_path=output_csv)
        sha256_hex = compute_file_sha256(output_csv)
        processed_count = len(df_clean)
        if manifest_path and manifest is not None:
            manifest["transformation_complete"] = True
            manifest["processed_record_count"] = processed_count
            manifest["processed_file_sha256"] = sha256_hex
            tmp_m = f"{manifest_path}.tmp"
            with open(tmp_m, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
            os.replace(tmp_m, manifest_path)
        return {"processed_record_count": processed_count, "processed_file_sha256": sha256_hex, "stats": stats}

    # Explicit mapping & quarantine mode
    with open(mapping_path, "r", encoding="utf-8") as f:
        mapping_doc = json.load(f)
    mapping_sha256 = compute_file_sha256(mapping_path)
    mapping_version = mapping_doc.get("mapping_version", "unknown")

    exact_map = {}
    for m in mapping_doc.get("mappings", []):
        k = (m["source_state"].strip(), m["source_district"].strip(), m["source_market"].strip())
        exact_map[k] = m
    q_reasons_lookup = mapping_doc.get("quarantine_reasons", {})

    df_work = df_raw.copy()
    df_work.columns = df_work.columns.str.strip().str.lower().str.replace(" ", "_")

    mapped_indices = []
    quarantine_indices = []
    quarantine_reasons = []

    for idx, row in df_work.iterrows():
        sk = (str(row.get("state", "")).strip(), str(row.get("district", "")).strip(), str(row.get("market", "")).strip())
        if sk in exact_map:
            mapped_indices.append(idx)
        else:
            quarantine_indices.append(idx)
            q_key = f"{sk[0]}|{sk[1]}|{sk[2]}"
            quarantine_reasons.append(q_reasons_lookup.get(q_key, "UNMATCHED"))

    df_mapped_raw = df_work.loc[mapped_indices].copy()
    df_quarantine = df_work.loc[quarantine_indices].copy()
    df_quarantine["batch_id"] = dir_batch
    df_quarantine["quarantine_reason"] = quarantine_reasons

    # Preserve original source values on mapped rows
    df_mapped_raw["source_state"] = df_mapped_raw["state"].astype(str)
    df_mapped_raw["source_district"] = df_mapped_raw["district"].astype(str)
    df_mapped_raw["source_market"] = df_mapped_raw["market"].astype(str)
    df_mapped_raw["source_commodity"] = df_mapped_raw["commodity"].astype(str)
    df_mapped_raw["source_variety"] = df_mapped_raw["variety"].astype(str)
    df_mapped_raw["batch_id"] = dir_batch

    processed_input_count = len(df_mapped_raw)
    df_clean, stats = clean_data(df_mapped_raw)
    validate_data(df_clean, stats)
    if df_clean.empty:
        raise ValueError("Transformation produced 0 valid rows.")

    # Apply explicit target market mapping
    target_states, target_districts, target_markets, target_ids, map_classes = [], [], [], [], []
    for _, row in df_clean.iterrows():
        sk = (row["source_state"].strip(), row["source_district"].strip(), row["source_market"].strip())
        m = exact_map[sk]
        target_states.append(m["target_state"])
        target_districts.append(m["target_district"])
        target_markets.append(m["target_market"])
        target_ids.append(m["target_market_id"])
        map_classes.append(m["classification"])

    df_clean["target_state"] = target_states
    df_clean["target_district"] = target_districts
    df_clean["target_market"] = target_markets
    df_clean["target_market_id"] = target_ids
    df_clean["mapping_classification"] = map_classes

    # Normalization Collision Gate
    nk_cols = ["arrival_date", "target_market_id", "commodity", "variety", "grade"]
    dup_mask = df_clean.duplicated(subset=nk_cols, keep=False)
    if dup_mask.any():
        collisions = df_clean.loc[dup_mask, nk_cols + ["source_commodity", "source_variety", "source_district", "source_market", "min_price", "max_price", "modal_price"]]
        raise ValueError(f"Normalization collision gate failed with {dup_mask.sum()} colliding rows:\n{collisions.to_string()}")

    # Write outputs
    save_processed_data(df_clean, output_path=output_csv)
    processed_sha256 = compute_file_sha256(output_csv)
    processed_count = len(df_clean)

    quarantine_sha256 = None
    q_count = len(df_quarantine)
    q_unique_count = len(df_quarantine.drop(columns=["quarantine_reason"]).drop_duplicates()) if q_count > 0 else 0
    q_reason_counts = df_quarantine["quarantine_reason"].value_counts().to_dict() if q_count > 0 else {}
    if quarantine_csv:
        save_processed_data(df_quarantine, output_path=quarantine_csv, allow_empty=True)
        quarantine_sha256 = compute_file_sha256(quarantine_csv)

    if manifest_path and manifest is not None:
        manifest["processed_record_count"] = processed_count
        manifest["processed_input_record_count"] = processed_input_count
        manifest["processed_duplicates_removed"] = stats["duplicates_removed"]
        manifest["processed_file_sha256"] = processed_sha256
        manifest["processed_file_path"] = output_csv.replace("\\", "/")
        manifest["quarantine_record_count"] = q_count
        manifest["quarantine_unique_record_count"] = q_unique_count
        manifest["quarantine_reason_counts"] = q_reason_counts
        manifest["quarantine_file_sha256"] = quarantine_sha256
        manifest["quarantine_file_path"] = quarantine_csv.replace("\\", "/") if quarantine_csv else None
        manifest["mapping_version"] = mapping_version
        manifest["mapping_file_sha256"] = mapping_sha256
        manifest["transformation_complete"] = True
        tmp_m = f"{manifest_path}.tmp"
        with open(tmp_m, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        os.replace(tmp_m, manifest_path)

    return {
        "processed_record_count": processed_count,
        "processed_input_record_count": processed_input_count,
        "processed_duplicates_removed": stats["duplicates_removed"],
        "processed_file_sha256": processed_sha256,
        "quarantine_record_count": q_count,
        "quarantine_unique_record_count": q_unique_count,
        "quarantine_reason_counts": q_reason_counts,
        "quarantine_file_sha256": quarantine_sha256,
    }

def run_synthetic_tests():
    """
    Since Phase 2 API calls timed out and generated no real data,
    we validate the transformations via a synthetic unit test.
    """
    logging.info("--- RUNNING SYNTHETIC IN-MEMORY TESTS ---")

    mock_data = [
        {
            "State ": " PUNJAB",
            "District": "amritsar ",
            "Market": "Amritsar",
            "Commodity": "tomato",
            "Variety": "Local",
            "Grade": "FAQ",
            "Arrival_Date": "20/08/2026",
            "Min_Price": "1500",
            "Max_Price": "2000",
            "Modal_Price": "1800"
        },
        # Duplicate
        {
            "State ": " PUNJAB",
            "District": "amritsar ",
            "Market": "Amritsar",
            "Commodity": "tomato",
            "Variety": "Local",
            "Grade": "FAQ",
            "Arrival_Date": "20/08/2026",
            "Min_Price": "1500",
            "Max_Price": "2000",
            "Modal_Price": "1800"
        },
        # Invalid Modal Price
        {
            "State ": "Punjab",
            "District": "Amritsar",
            "Market": "Amritsar",
            "Commodity": "Potato",
            "Variety": "Local",
            "Grade": "FAQ",
            "Arrival_Date": "20/08/2026",
            "Min_Price": "1000",
            "Max_Price": "1200",
            "Modal_Price": "0"
        },
        # Invalid Date
        {
            "State ": "Punjab",
            "District": "Amritsar",
            "Market": "Amritsar",
            "Commodity": "Onion",
            "Variety": "Local",
            "Grade": "FAQ",
            "Arrival_Date": "32/13/2026", # Bad date
            "Min_Price": "1000",
            "Max_Price": "1200",
            "Modal_Price": "1100"
        }
    ]

    df_raw = pd.DataFrame(mock_data)
    logging.info("Synthetic raw input DataFrame shape: " + str(df_raw.shape))

    df_clean, stats = clean_data(df_raw)
    validate_data(df_clean, stats)

    # Save to a test artifact to prove it works, NOT processed_prices.csv
    test_path = "data/synthetic_test_processed.csv"
    save_processed_data(df_clean, test_path)
    logging.info("Synthetic tests complete. Output saved to test artifact: " + test_path)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Transform batch-isolated AGMARKNET raw JSON files.")
    parser.add_argument("--input-dir", required=True, help="Batch raw directory (e.g. data/raw/<batch_id>).")
    parser.add_argument("--output-csv", required=True, help="Batch processed CSV path (e.g. data/processed/<batch_id>.csv).")
    parser.add_argument("--manifest", default=None, help="Optional batch manifest JSON to update.")
    parser.add_argument("--mapping", default=None, help="Optional explicit market mapping JSON.")
    parser.add_argument("--quarantine-csv", default=None, help="Optional quarantine CSV output path.")
    args = parser.parse_args()
    transform_batch(
        args.input_dir,
        args.output_csv,
        manifest_path=args.manifest,
        mapping_path=args.mapping,
        quarantine_csv=args.quarantine_csv,
    )
