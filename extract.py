import argparse
import os
import json
import logging
import re
import time
import requests
import urllib.parse
from datetime import datetime, timezone
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

load_dotenv()

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
BASE_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
REQUEST_DELAY_SECONDS = 5
MAX_RETRIES = 5
MAX_RETRY_WAIT_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 30
MAX_PAGE_ANOMALY_RETRIES = 2
PAGE_ANOMALY_BACKOFF_SECONDS = (2, 4)
_NON_NEG_INT_RE = re.compile(r"^[0-9]+$")


def _redact_secret(text, secret):
    """Redact raw and URL-encoded secret occurrences from log and error messages."""
    sanitized = str(text)
    if secret:
        sanitized = sanitized.replace(secret, "<REDACTED>")
        encoded = urllib.parse.quote(secret, safe="")
        if encoded != secret:
            sanitized = sanitized.replace(encoded, "<REDACTED>")
    return sanitized


def _parse_retry_after(header_value, default_wait, max_wait=MAX_RETRY_WAIT_SECONDS):
    """Safely parse Retry-After as non-negative integer seconds, capped at max_wait."""
    fallback = min(default_wait, max_wait)
    if header_value is None:
        return fallback
    raw = str(header_value).strip()
    if not raw:
        return fallback
    try:
        parsed = int(raw)
    except ValueError:
        return fallback
    if parsed < 0:
        return fallback
    return min(parsed, max_wait)


def fetch_prices(
    state=None,
    district=None,
    market=None,
    commodity=None,
    variety=None,
    grade=None,
    limit=50,
    offset=0
):
    """
    Fetch a single batch of prices from the Agmarknet API via data.gov.in.
    """
    api_key = os.getenv("AGMARKNET_API_KEY")
    if not api_key:
        raise ValueError("API key not found. Please set AGMARKNET_API_KEY in .env")

    params = {
        "api-key": api_key,
        "format": "json",
        "limit": limit,
        "offset": offset
    }

    # Add filters if provided
    if state:
        params["filters[state.keyword]"] = state
    if district:
        params["filters[district]"] = district
    if market:
        params["filters[market]"] = market
    if commodity:
        params["filters[commodity]"] = commodity
    if variety:
        params["filters[variety]"] = variety
    if grade:
        params["filters[grade]"] = grade

    query_string = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    full_url = f"{BASE_URL}?{query_string}"

    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

    retries = 0
    backoff = 2
    while True:
        retry_reason = None
        wait_time = None
        start_time = time.perf_counter()
        try:
            response = requests.get(full_url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
            elapsed = time.perf_counter() - start_time

            if response.status_code == 200:
                logging.info(f"HTTP 200: {elapsed:.4f}s")
                data = response.json()
                if "records" not in data:
                    logging.warning("Unexpected API response structure: 'records' key missing.")
                return data, retries, elapsed
            elif response.status_code == 429:
                wait_time = _parse_retry_after(response.headers.get("Retry-After"), backoff)
                retry_reason = (
                    f"HTTP 429 Too Many Requests after {elapsed:.2f}s "
                    f"(limit={limit}, offset={offset})"
                )
            elif response.status_code in [400, 401, 403]:
                safe_body = _redact_secret(response.text, api_key)
                logging.error(
                    f"HTTP {response.status_code} Error (limit={limit}, offset={offset}): {safe_body}"
                )
                raise requests.exceptions.HTTPError(f"HTTP {response.status_code}")
            elif response.status_code >= 500:
                wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
                retry_reason = (
                    f"HTTP {response.status_code} Server Error after {elapsed:.2f}s "
                    f"(limit={limit}, offset={offset})"
                )
            else:
                try:
                    response.raise_for_status()
                except requests.exceptions.HTTPError as e:
                    safe_err = _redact_secret(e, api_key)
                    logging.error(
                        f"HTTP {response.status_code} Error (limit={limit}, offset={offset}): {safe_err}"
                    )
                    raise requests.exceptions.HTTPError(safe_err) from None

        except requests.exceptions.Timeout as e:
            elapsed = time.perf_counter() - start_time
            safe_err = _redact_secret(e, api_key)
            wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
            retry_reason = (
                f"Request timeout ({type(e).__name__}) after {elapsed:.2f}s "
                f"(limit={limit}, offset={offset}): {safe_err}"
            )
        except requests.exceptions.ConnectionError as e:
            elapsed = time.perf_counter() - start_time
            safe_err = _redact_secret(e, api_key)
            wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
            retry_reason = (
                f"Connection error ({type(e).__name__}) after {elapsed:.2f}s "
                f"(limit={limit}, offset={offset}): {safe_err}"
            )
        except json.JSONDecodeError as e:
            logging.error(
                f"JSON Decode Error (limit={limit}, offset={offset}): {_redact_secret(e, api_key)}"
            )
            raise

        if retries >= MAX_RETRIES:
            logging.error(
                f"{retry_reason}. Max retries exhausted ({retries}/{MAX_RETRIES} retries, "
                f"{retries + 1} attempts)."
            )
            raise RuntimeError(
                f"Max retries exceeded ({MAX_RETRIES} retries after {retries + 1} attempts): "
                f"{retry_reason}"
            ) from None

        retries += 1
        logging.warning(f"{retry_reason}. Retrying in {wait_time}s... (Retry {retries}/{MAX_RETRIES})")
        time.sleep(wait_time)
        backoff = min(backoff * 2, MAX_RETRY_WAIT_SECONDS)


def atomic_write_json(filepath, payload):
    """Write JSON atomically using a temporary file and os.replace()."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    tmp_path = f"{filepath}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp_path, filepath)


def _parse_arrival_iso(val):
    if not val:
        return None
    s = str(val).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


BATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def validate_batch_id(batch_id):
    """Reject empty, path-traversal, or unsafe batch IDs."""
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id must be a non-empty string.")
    cleaned = batch_id.strip()
    if ".." in cleaned or "/" in cleaned or "\\" in cleaned or not BATCH_ID_RE.match(cleaned):
        raise ValueError(f"Unsafe batch_id '{batch_id}': only [A-Za-z0-9_-] allowed (no path traversal).")
    return cleaned


def _parse_strict_int(value, *, allow_zero=False):
    """Parse an exact integer (or ASCII digit string), rejecting bool and float."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        cleaned = value.strip()
        if not _NON_NEG_INT_RE.match(cleaned):
            return None
        parsed = int(cleaned)
    else:
        return None
    if parsed < 0 or (parsed == 0 and not allow_zero):
        return None
    return parsed


def _format_page_metadata(data, expected_limit, expected_offset, api_total, api_key=None):
    """Format sanitized pagination/status metadata without exposing records or secrets."""
    if not isinstance(data, dict):
        return (
            f"payload_type={type(data).__name__}, "
            f"requested_limit={expected_limit}, requested_offset={expected_offset}, "
            f"expected_total={api_total}"
        )
    raw_records = data.get("records")
    records_info = len(raw_records) if isinstance(raw_records, list) else f"invalid({type(raw_records).__name__})"
    raw_total = data.get("total")
    raw_message = data.get("message")
    msg_str = repr(raw_message[:200]) if isinstance(raw_message, str) else repr(raw_message)
    parts = (
        f"requested_limit={expected_limit}, requested_offset={expected_offset}, "
        f"expected_total={api_total}, status={data.get('status')!r}, "
        f"message={msg_str}, total={raw_total!r} ({type(raw_total).__name__}), "
        f"count={data.get('count')!r}, records_len={records_info}, "
        f"echoed_limit={data.get('limit')!r}, echoed_offset={data.get('offset')!r}"
    )
    return _redact_secret(parts, api_key)


def _validate_page_payload(data, expected_limit, expected_offset, api_total, api_key=None):
    """Validate HTTP 200 page payload metadata and records list; raise RuntimeError on anomaly."""
    meta = _format_page_metadata(data, expected_limit, expected_offset, api_total, api_key=api_key)
    if not isinstance(data, dict):
        raise RuntimeError(f"API response is not a JSON object at offset {expected_offset} [{meta}].")

    records = data.get("records")
    if not isinstance(records, list):
        raise RuntimeError(f"API response missing 'records' list at offset {expected_offset} [{meta}].")

    if "status" in data and data.get("status") != "ok":
        raise RuntimeError(f"API response status is not 'ok' at offset {expected_offset} [{meta}].")

    if "total" not in data:
        raise RuntimeError(f"API response missing 'total' at offset {expected_offset} [{meta}].")

    page_total = _parse_strict_int(data.get("total"), allow_zero=False)
    if page_total is None:
        raise RuntimeError(f"Invalid API total at offset {expected_offset} [{meta}].")

    if api_total is not None and page_total != api_total:
        raise RuntimeError(
            f"Inconsistent API total across pages: expected {api_total}, got {page_total} "
            f"at offset {expected_offset} [{meta}]."
        )

    if "count" in data:
        count_val = _parse_strict_int(data.get("count"), allow_zero=True)
        if count_val is None or count_val != len(records):
            raise RuntimeError(
                f"API count mismatch at offset {expected_offset}: "
                f"count={data.get('count')!r}, len(records)={len(records)} [{meta}]."
            )

    if "offset" in data:
        echoed_offset = _parse_strict_int(data.get("offset"), allow_zero=True)
        if echoed_offset is None or echoed_offset != expected_offset:
            raise RuntimeError(
                f"API offset mismatch at offset {expected_offset}: "
                f"echoed_offset={data.get('offset')!r} [{meta}]."
            )

    if "limit" in data:
        echoed_limit = _parse_strict_int(data.get("limit"), allow_zero=False)
        if echoed_limit is None or echoed_limit != expected_limit:
            raise RuntimeError(
                f"API limit mismatch at offset {expected_offset}: "
                f"echoed_limit={data.get('limit')!r}, expected_limit={expected_limit} [{meta}]."
            )

    return records, page_total


def extract_batch(
    batch_id,
    state="Tamil Nadu",
    district=None,
    market=None,
    commodity=None,
    variety=None,
    grade=None,
    batch_size=50,
    max_records=None,
    raw_root="data/raw",
    manifests_root="data/manifests",
):
    """
    Extract paginated records into data/raw/<batch_id>/offset_<NNNNN>.json
    and write a validated manifest to data/manifests/<batch_id>.json.
    """
    batch_id = validate_batch_id(batch_id)

    batch_raw_dir = os.path.join(raw_root, batch_id)
    manifest_path = os.path.join(manifests_root, f"{batch_id}.json")
    if os.path.exists(batch_raw_dir):
        raise FileExistsError(f"Batch raw directory already exists (cannot reuse): {batch_raw_dir}")
    if os.path.exists(manifest_path):
        raise FileExistsError(f"Batch manifest already exists (cannot overwrite): {manifest_path}")
    os.makedirs(batch_raw_dir, exist_ok=False)

    retrieved_at_utc = datetime.now(timezone.utc).isoformat()
    api_key = os.getenv("AGMARKNET_API_KEY")
    offset = 0
    fetched_records = 0
    api_total = None
    page_offsets = []
    seen_obs = set()
    duplicate_records = 0
    arrival_dates = []
    complete = False

    manifest = {
        "batch_id": batch_id,
        "resource_id": RESOURCE_ID,
        "state_filter": state,
        "retrieved_at_utc": retrieved_at_utc,
        "api_total": None,
        "fetched_records": 0,
        "unique_records": 0,
        "duplicate_records": 0,
        "page_count": 0,
        "page_offsets": [],
        "complete": False,
        "min_arrival_date": None,
        "max_arrival_date": None,
        "processed_record_count": None,
        "processed_file_sha256": None,
    }

    try:
        while True:
            current_limit = batch_size
            if max_records is not None:
                remaining = max_records - fetched_records
                if remaining <= 0:
                    break
                current_limit = min(batch_size, remaining)

            anomaly_retries = 0
            while True:
                data, _, _ = fetch_prices(
                    state=state,
                    district=district,
                    market=market,
                    commodity=commodity,
                    variety=variety,
                    grade=grade,
                    limit=current_limit,
                    offset=offset,
                )
                try:
                    records, page_total = _validate_page_payload(
                        data,
                        expected_limit=current_limit,
                        expected_offset=offset,
                        api_total=api_total,
                        api_key=api_key,
                    )
                    break
                except RuntimeError as exc:
                    if anomaly_retries >= MAX_PAGE_ANOMALY_RETRIES:
                        logging.error(
                            f"Anomalous HTTP 200 payload persisted after "
                            f"{anomaly_retries}/{MAX_PAGE_ANOMALY_RETRIES} retries "
                            f"at offset {offset}: {exc}"
                        )
                        raise
                    wait_time = PAGE_ANOMALY_BACKOFF_SECONDS[anomaly_retries]
                    anomaly_retries += 1
                    logging.warning(
                        f"Anomalous HTTP 200 payload at offset {offset}: {exc} "
                        f"Retrying same offset in {wait_time}s... "
                        f"(Anomaly retry {anomaly_retries}/{MAX_PAGE_ANOMALY_RETRIES})"
                    )
                    time.sleep(wait_time)

            if api_total is None:
                api_total = page_total

            if offset == 0 and len(records) == 0:
                raise RuntimeError("Empty API response on initial page (offset 0).")
            if len(records) == 0:
                break

            page_path = os.path.join(batch_raw_dir, f"offset_{offset:05d}.json")
            atomic_write_json(page_path, data)
            page_offsets.append(offset)
            fetched_records += len(records)

            for rec in records:
                obs_key = (
                    rec.get("state"),
                    rec.get("district"),
                    rec.get("market"),
                    rec.get("commodity"),
                    rec.get("variety"),
                    rec.get("grade"),
                    rec.get("arrival_date"),
                    rec.get("min_price"),
                    rec.get("max_price"),
                    rec.get("modal_price"),
                )
                if obs_key in seen_obs:
                    duplicate_records += 1
                else:
                    seen_obs.add(obs_key)
                iso_d = _parse_arrival_iso(rec.get("arrival_date"))
                if iso_d:
                    arrival_dates.append(iso_d)

            if len(records) < current_limit:
                break
            if max_records is not None and fetched_records >= max_records:
                break

            offset += batch_size
            time.sleep(REQUEST_DELAY_SECONDS)

        if max_records is None and api_total is not None and fetched_records != api_total:
            raise RuntimeError(
                f"Incomplete extraction: fetched {fetched_records} records, expected api_total={api_total}."
            )

        complete = True
        manifest.update(
            {
                "api_total": api_total,
                "fetched_records": fetched_records,
                "unique_records": len(seen_obs),
                "duplicate_records": duplicate_records,
                "page_count": len(page_offsets),
                "page_offsets": page_offsets,
                "complete": True,
                "min_arrival_date": min(arrival_dates) if arrival_dates else None,
                "max_arrival_date": max(arrival_dates) if arrival_dates else None,
            }
        )
        atomic_write_json(manifest_path, manifest)
        return manifest
    except Exception:
        manifest.update(
            {
                "api_total": api_total,
                "fetched_records": fetched_records,
                "unique_records": len(seen_obs),
                "duplicate_records": duplicate_records,
                "page_count": len(page_offsets),
                "page_offsets": page_offsets,
                "complete": False,
                "min_arrival_date": min(arrival_dates) if arrival_dates else None,
                "max_arrival_date": max(arrival_dates) if arrival_dates else None,
            }
        )
        atomic_write_json(manifest_path, manifest)
        raise


def extract_and_save(
    state="Tamil Nadu",
    district=None,
    market=None,
    commodity=None,
    variety=None,
    grade=None,
    batch_size=50,
    max_records=None
):
    """
    Extract data with pagination and save the raw responses to data/raw/.
    If max_records is provided, stops after fetching that many records.
    """
    # Create output directory
    raw_dir = os.path.join("data", "raw")
    os.makedirs(raw_dir, exist_ok=True)

    # Generate filename prefix
    date_str = datetime.now().strftime("%Y-%m-%d")
    state_slug = state.lower().replace(" ", "_") if state else "all_states"

    offset = 0
    total_fetched = 0
    batch_num = 1
    total_retries = 0

    while True:
        filename = f"{state_slug}_{date_str}_offset_{offset:05d}.json"
        filepath = os.path.join(raw_dir, filename)

        if os.path.exists(filepath):
            is_valid = False
            records_in_file = 0
            api_total = None
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    existing_data = json.load(f)
                    records = existing_data.get("records")
                    if isinstance(records, list) and len(records) > 0:
                        all_state = True
                        if state:
                            all_state = all(r.get('state') == state for r in records if 'state' in r)
                        if all_state:
                            is_valid = True
                            records_in_file = len(records)
                            api_total = existing_data.get("total")
            except Exception as e:
                pass

            if is_valid:
                logging.info(f"Existing batch validated: offset={offset}, records={records_in_file}")
                total_fetched += records_in_file

                if records_in_file < batch_size:
                    logging.info("Extraction already complete; no API request required (fewer records than limit).")
                    break

                if max_records and total_fetched >= max_records:
                    logging.info("Extraction already complete; no API request required (reached requested maximum).")
                    break

                if api_total is not None and (offset + records_in_file) >= int(api_total):
                    logging.info(f"Extraction already complete; no API request required (reached total {api_total}).")
                    break

                offset += batch_size
                batch_num += 1
                continue
            else:
                corrupt_path = f"{filepath}.corrupt_{int(time.time())}"
                try:
                    os.rename(filepath, corrupt_path)
                    logging.warning(f"Existing batch invalid: offset={offset}; refetching. Moved to {corrupt_path}")
                except Exception as rename_err:
                    logging.warning(f"Existing batch invalid: offset={offset}; refetching. Failed to rename file: {rename_err}")
                # Fall through to fetching this offset

        logging.info(f"Fetching batch {batch_num} (limit={batch_size}, offset={offset})...")
        try:
            data, retries, elapsed = fetch_prices(
                state=state,
                district=district,
                market=market,
                commodity=commodity,
                variety=variety,
                grade=grade,
                limit=batch_size,
                offset=offset
            )
            total_retries += retries
        except Exception as e:
            logging.error(f"Extraction stopped due to error: {e}")
            break

        # Validation
        records = data.get("records", [])
        num_records = len(records)
        api_total = data.get("total")

        # Verify Tamil Nadu
        if state and records:
            all_state = all(r.get('state') == state for r in records if 'state' in r)
            if not all_state:
                logging.error(f"Validation failed: Not all records belong to {state}.")
                break

        logging.info(f"Records returned: {num_records} / Total reported: {api_total}")

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)

        logging.info(f"Saved raw batch to {filepath}")

        total_fetched += num_records

        # Stop conditions
        if num_records < batch_size:
            logging.info("Reached end of available records (fewer records than limit).")
            break

        if max_records and total_fetched >= max_records:
            logging.info(f"Reached requested maximum of {max_records} records.")
            break

        if api_total is not None and (offset + num_records) >= int(api_total):
            logging.info(f"Reached total available records reported by API ({api_total}).")
            break

        offset += batch_size
        batch_num += 1

        logging.info(f"Waiting {REQUEST_DELAY_SECONDS} seconds before next request...")
        time.sleep(REQUEST_DELAY_SECONDS)

    logging.info("--- EXTRACTION SUMMARY ---")
    logging.info(f"Total records fetched: {total_fetched}")
    logging.info(f"Number of batches saved: {batch_num - 1}")
    logging.info(f"First offset: 0")
    logging.info(f"Final offset: {offset if total_fetched > 0 else 0}")
    logging.info(f"Extraction date: {date_str}")
    logging.info(f"Raw output directory: {raw_dir}")
    logging.info(f"Number of retries: {total_retries}")
    logging.info("Status: Completed")

    return total_fetched

if __name__ == "__main__":
    print("--- Running Controlled Validation Extraction (Limit 50, Tamil Nadu, 1 Request) ---")
    try:
        extract_and_save(
            state="Tamil Nadu",
            batch_size=50,
            max_records=50
        )
    except Exception as e:
        print(f"Validation Failed: {e}")
