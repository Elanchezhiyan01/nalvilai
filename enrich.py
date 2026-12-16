import json
import math
import logging
import pandas as pd
import numpy as np
import os

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

# --- CONFIGURABLE EXAMPLES ---
# These are illustrative reference values from the project guide.
# They do NOT represent the actual location of a real farmer.
FARMER_LOCATION = (12.8406, 80.1534)

# The ₹15/km value is an illustrative assumption, NOT verified real-world pricing.
TRANSPORT_COST_PER_KM = 15
# -----------------------------

def haversine_distance(coord1, coord2):
    """
    Calculate the great circle distance in kilometers between two points
    on the earth (specified in decimal degrees).
    """
    R = 6371.0  # Earth radius in kilometers

    lat1, lon1 = math.radians(coord1[0]), math.radians(coord1[1])
    lat2, lon2 = math.radians(coord2[0]), math.radians(coord2[1])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    distance = R * c
    return round(distance, 1)

def load_market_coords(filepath="data/market_coordinates.json"):
    """
    Safely load verified market coordinates from JSON.
    Only entries with verification_status == 'verified' and non-null numeric
    latitude and longitude are loaded.
    NEEDS_REVIEW markets and markets with missing coordinates are excluded.
    Returns a dict mapping exact market name -> (latitude: float, longitude: float).
    """
    if not os.path.exists(filepath):
        logging.warning(f"Market coordinates file not found at {filepath}. Returning empty coordinate mapping.")
        return {}

    with open(filepath, "r", encoding="utf-8-sig") as f:
        raw_data = json.load(f)

    coords = {}
    for market_name, data in raw_data.items():
        if not isinstance(data, dict):
            continue
        # Exclude unverified or NEEDS_REVIEW entries
        if data.get("verification_status") != "verified":
            continue

        lat = data.get("latitude")
        lon = data.get("longitude")

        if lat is not None and lon is not None:
            try:
                coords[market_name] = (float(lat), float(lon))
            except (ValueError, TypeError):
                continue

    logging.info(f"Loaded {len(coords)} verified market coordinates from {filepath}")
    return coords

def add_distance(df, coords=None, filepath="data/market_coordinates.json"):
    """
    Look up coordinates for each market using exact matching and calculate
    the haversine distance from FARMER_LOCATION.
    Stores the result in 'distance_km'.
    Markets without verified coordinates receive NaN.
    """
    if coords is None:
        coords = load_market_coords(filepath)

    def get_dist(market_name):
        if market_name in coords:
            return haversine_distance(FARMER_LOCATION, coords[market_name])
        return np.nan

    df['distance_km'] = df['market'].apply(get_dist)
    return df

def add_net_price(df, transport_cost_per_km=TRANSPORT_COST_PER_KM):
    """
    Calculate estimated net price after transport cost.
    Formula: net_price = modal_price - (distance_km * transport_cost_per_km)

    If distance_km is unavailable (NaN), net_price is left as NaN.
    Negative net prices are preserved (not clamped) and a warning is logged.
    """
    df['net_price'] = np.where(
        df['distance_km'].notna() & df['modal_price'].notna(),
        df['modal_price'] - (df['distance_km'] * transport_cost_per_km),
        np.nan
    )

    negative_count = (df['net_price'] < 0).sum()
    if negative_count > 0:
        logging.warning(
            f"Found {negative_count} rows with negative net_price values "
            f"(transport cost exceeds modal price). Preserved without clamping."
        )

    return df

def add_trend(df):
    """
    Calculate the 7-day percentage price change grouped by market and commodity.
    Data must be sorted by arrival_date.
    """
    # Ensure arrival_date is a proper datetime
    df['arrival_date'] = pd.to_datetime(df['arrival_date'], errors='coerce')

    # Sort by market, commodity, and arrival_date
    df = df.sort_values(by=['market', 'commodity', 'arrival_date'])

    # Group and calculate pct_change over 7 observations
    # It represents a 7-observation change in the sorted data.
    df['pct_change_7d'] = df.groupby(['market', 'commodity'])['modal_price'].pct_change(periods=7) * 100

    return df

def validate_input(df):
    """
    Verify required columns exist before enrichment.
    """
    required_cols = ["arrival_date", "market", "commodity", "modal_price"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns for enrichment: {missing}")

def report_quality(df):
    """
    Calculate and report data quality checks before saving.
    """
    logging.info("--- Data Enrichment Quality Report ---")
    logging.info(f"Number of input/output rows: {len(df)}")
    logging.info(f"Number of unique markets: {df['market'].nunique()}")
    logging.info(f"Number of unique commodities: {df['commodity'].nunique()}")

    mapped_markets = df[df['distance_km'].notna()]['market'].nunique()
    unmapped_markets = df[df['distance_km'].isna()]['market'].nunique()
    logging.info(f"Number of markets with coordinates: {mapped_markets}")
    logging.info(f"Number of markets without coordinates: {unmapped_markets}")

    non_null_dist = df['distance_km'].notna().sum()
    non_null_net = df['net_price'].notna().sum()
    non_null_trend = df['pct_change_7d'].notna().sum()
    logging.info(f"Number of non-null distance values: {non_null_dist}")
    logging.info(f"Number of non-null net_price values: {non_null_net}")
    logging.info(f"Number of non-null pct_change_7d values: {non_null_trend}")

    if non_null_dist > 0:
        logging.info(f"Minimum distance: {df['distance_km'].min()}")
        logging.info(f"Maximum distance: {df['distance_km'].max()}")

    if non_null_net > 0:
        logging.info(f"Minimum net price: {df['net_price'].min()}")
        logging.info(f"Maximum net price: {df['net_price'].max()}")

def run_synthetic_tests():
    logging.info("--- RUNNING SYNTHETIC IN-MEMORY TESTS FOR ENRICHMENT ---")

    mock_data = pd.DataFrame({
        "arrival_date": ["2026-08-01", "2026-08-02", "2026-08-03", "2026-08-04",
                         "2026-08-05", "2026-08-06", "2026-08-07", "2026-08-08",
                         "2026-08-01"],
        "market": ["Ariyalur(Uzhavar Sandhai)"] * 8 + ["UnknownMarket"],
        "commodity": ["Tomato"] * 9,
        "modal_price": [1000, 1050, 1100, 1050, 1150, 1200, 1250, 1500, 2000]
    })

    validate_input(mock_data)
    df = add_distance(mock_data)
    df = add_net_price(df)
    df = add_trend(df)

    report_quality(df)

    # Save test artifact
    test_path = "data/synthetic_test_enriched.csv"
    os.makedirs("data", exist_ok=True)
    df.to_csv(test_path, index=False)
    logging.info(f"Synthetic tests complete. Output saved to test artifact: {test_path}")

def main():
    input_path = "data/processed_prices.csv"
    output_path = "data/enriched_prices.csv"

    if not os.path.exists(input_path):
        logging.info(f"{input_path} does not exist. Real-data enrichment is PENDING.")
        run_synthetic_tests()
        return

    logging.info(f"Loading {input_path}...")
    df = pd.read_csv(input_path)

    try:
        validate_input(df)
    except ValueError as e:
        logging.error(e)
        return

    df = add_distance(df)
    df = add_net_price(df)
    df = add_trend(df)

    report_quality(df)

    # Optional: ensure dates are consistently formatted back to strings if desired,
    # though df.to_csv handles datetimes correctly. Let's enforce YYYY-MM-DD.
    df['arrival_date'] = df['arrival_date'].dt.strftime('%Y-%m-%d')

    df.to_csv(output_path, index=False)
    logging.info(f"Enriched data successfully saved to {output_path}")

if __name__ == "__main__":
    main()
