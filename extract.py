import argparse
import os
import json
import logging
import math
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
CONNECT_TIMEOUT_SECONDS = 15
READ_TIMEOUT_SECONDS = 30
REQUEST_TIMEOUT_SECONDS = READ_TIMEOUT_SECONDS
REQUEST_TIMEOUT = (CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS)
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
    offset=0,
    session=None,
):
    """
    Fetch a single batch of prices from the Agmarknet API via data.gov.in.

    When a requests.Session is supplied via `session`, requests reuse that
    session and reset its pooled connections before retrying connection/timeout
    failures. When omitted, requests.get() is used for each attempt.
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
    request_fn = session.get if session is not None else requests.get

    retries = 0
    backoff = 2
    max_attempts = MAX_RETRIES + 1
    while True:
        retry_reason = None
        failure_class = None
        wait_time = None
        attempt_num = retries + 1
        start_time = time.perf_counter()
        response = None
        try:
            response = request_fn(full_url, headers=headers, timeout=REQUEST_TIMEOUT)
            elapsed = time.perf_counter() - start_time

            if response.status_code == 200:
                logging.info(f"HTTP 200: {elapsed:.4f}s")
                data = response.json()
                if "records" not in data:
                    logging.warning("Unexpected API response structure: 'records' key missing.")
                return data, retries, elapsed
            elif response.status_code == 429:
                wait_time = _parse_retry_after(response.headers.get("Retry-After"), backoff)
                failure_class = "HTTP_429"
                retry_reason = (
                    f"HTTP 429 Too Many Requests after {elapsed:.2f}s "
                    f"(limit={limit}, offset={offset}, attempt={attempt_num}/{max_attempts})"
                )
            elif response.status_code in [400, 401, 403]:
                safe_body = _redact_secret(response.text, api_key)
                logging.error(
                    f"HTTP {response.status_code} Error [classification=HTTP_CLIENT_ERROR] "
                    f"(limit={limit}, offset={offset}, attempt={attempt_num}/{max_attempts}): {safe_body}"
                )
                raise requests.exceptions.HTTPError(f"HTTP {response.status_code}")
            elif response.status_code >= 500:
                wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
                failure_class = "HTTP_SERVER_ERROR"
                retry_reason = (
                    f"HTTP {response.status_code} Server Error after {elapsed:.2f}s "
                    f"(limit={limit}, offset={offset}, attempt={attempt_num}/{max_attempts})"
                )
            else:
                try:
                    response.raise_for_status()
                except requests.exceptions.HTTPError as e:
                    safe_err = _redact_secret(e, api_key)
                    logging.error(
                        f"HTTP {response.status_code} Error [classification=HTTP_ERROR] "
                        f"(limit={limit}, offset={offset}, attempt={attempt_num}/{max_attempts}): {safe_err}"
                    )
                    raise requests.exceptions.HTTPError(safe_err) from None

        except requests.exceptions.Timeout as e:
            elapsed = time.perf_counter() - start_time
            safe_err = _redact_secret(e, api_key)
            wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
            failure_class = "TIMEOUT"
            retry_reason = (
                f"Request timeout ({type(e).__name__}) after {elapsed:.2f}s "
                f"(timeout={REQUEST_TIMEOUT}, limit={limit}, offset={offset}, "
                f"attempt={attempt_num}/{max_attempts}): {safe_err}"
            )
        except (requests.exceptions.ConnectionError, requests.exceptions.ChunkedEncodingError) as e:
            elapsed = time.perf_counter() - start_time
            safe_err = _redact_secret(e, api_key)
            wait_time = min(backoff, MAX_RETRY_WAIT_SECONDS)
            failure_class = "CONNECTION_ERROR"
            retry_reason = (
                f"Connection error ({type(e).__name__}) after {elapsed:.2f}s "
                f"(timeout={REQUEST_TIMEOUT}, limit={limit}, offset={offset}, "
                f"attempt={attempt_num}/{max_attempts}): {safe_err}"
            )
        except json.JSONDecodeError as e:
            logging.error(
                f"JSON Decode Error [classification=INVALID_JSON] "
                f"(limit={limit}, offset={offset}, attempt={attempt_num}/{max_attempts}): "
                f"{_redact_secret(e, api_key)}"
            )
            raise
        finally:
            if response is not None:
                response.close()

        if retries >= MAX_RETRIES:
            logging.error(
                f"{retry_reason} [classification={failure_class}]. "
                f"Max retries exhausted ({retries}/{MAX_RETRIES} retries, {attempt_num} attempts)."
            )
            raise RuntimeError(
                f"Max retries exceeded ({MAX_RETRIES} retries after {attempt_num} attempts) "
                f"[classification={failure_class}]: {retry_reason}"
            ) from None

        retries += 1
        if session is not None and failure_class in ("CONNECTION_ERROR", "TIMEOUT"):
            logging.warning(
                f"Resetting HTTP session pool after {failure_class} "
                f"(limit={limit}, offset={offset}, retry={retries}/{MAX_RETRIES})."
            )
            session.close()
        logging.warning(
            f"{retry_reason} [classification={failure_class}]. "
            f"Retrying in {wait_time}s... (Retry {retries}/{MAX_RETRIES})"
        )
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


def _parse_iso_utc_timestamp(value):
    """Parse a timezone-aware ISO-8601 timestamp string into canonical UTC form, else None."""
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.astimezone(timezone.utc)


def _format_utc_z(dt):
    """Format a timezone-aware datetime as canonical ISO-8601 UTC string ending in Z."""
    dt_utc = dt.astimezone(timezone.utc)
    if dt_utc.microsecond:
        return dt_utc.isoformat().replace("+00:00", "Z")
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def _format_page_metadata(data, expected_limit, expected_offset, api_total, api_key=None):
    """Format sanitized pagination/status/snapshot metadata without exposing records or secrets."""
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
        f"echoed_limit={data.get('limit')!r}, echoed_offset={data.get('offset')!r}, "
        f"updated={data.get('updated')!r}, updated_date={data.get('updated_date')!r}"
    )
    return _redact_secret(parts, api_key)


def _validate_snapshot_metadata(
    data,
    expected_offset,
    meta,
    *,
    expected_updated=None,
    expected_updated_date=None,
):
    """
    Validate required AGMARKNET snapshot metadata ('updated' and 'updated_date').

    Fails closed when either field is missing, invalid, or changes across pages.
    Returns `(page_updated_int, canonical_updated_date_utc_str)`.
    """
    if "updated" not in data:
        raise RuntimeError(
            f"API response missing required snapshot metadata 'updated' at offset {expected_offset} "
            f"[classification=INVALID_SNAPSHOT_METADATA] [{meta}]."
        )
    page_updated = _parse_strict_int(data.get("updated"), allow_zero=False)
    if page_updated is None:
        raise RuntimeError(
            f"Invalid snapshot metadata 'updated' at offset {expected_offset} "
            f"[classification=INVALID_SNAPSHOT_METADATA] [{meta}]."
        )

    if "updated_date" not in data:
        raise RuntimeError(
            f"API response missing required snapshot metadata 'updated_date' at offset {expected_offset} "
            f"[classification=INVALID_SNAPSHOT_METADATA] [{meta}]."
        )
    parsed_updated_dt = _parse_iso_utc_timestamp(data.get("updated_date"))
    if parsed_updated_dt is None:
        raise RuntimeError(
            f"Invalid snapshot metadata 'updated_date' at offset {expected_offset} "
            f"[classification=INVALID_SNAPSHOT_METADATA] [{meta}]."
        )
    page_updated_date = _format_utc_z(parsed_updated_dt)

    if expected_updated is not None and page_updated != expected_updated:
        raise RuntimeError(
            f"Snapshot metadata mismatch for 'updated' across pages: expected {expected_updated}, "
            f"got {page_updated} at offset {expected_offset} "
            f"[classification=SNAPSHOT_MISMATCH] [{meta}]."
        )

    if expected_updated_date is not None:
        expected_dt = _parse_iso_utc_timestamp(expected_updated_date)
        if expected_dt is None or parsed_updated_dt != expected_dt:
            raise RuntimeError(
                f"Snapshot metadata mismatch for 'updated_date' across pages: "
                f"expected {expected_updated_date!r}, got {page_updated_date!r} "
                f"at offset {expected_offset} "
                f"[classification=SNAPSHOT_MISMATCH] [{meta}]."
            )

    return page_updated, page_updated_date


def _validate_page_payload(
    data,
    expected_limit,
    expected_offset,
    api_total,
    api_key=None,
    *,
    expected_updated=None,
    expected_updated_date=None,
):
    """Validate HTTP 200 page payload metadata, snapshot fields, and records list; raise RuntimeError on anomaly."""
    meta = _format_page_metadata(data, expected_limit, expected_offset, api_total, api_key=api_key)
    if not isinstance(data, dict):
        raise RuntimeError(
            f"API response is not a JSON object at offset {expected_offset} "
            f"[classification=INVALID_PAYLOAD] [{meta}]."
        )

    records = data.get("records")
    if not isinstance(records, list):
        raise RuntimeError(
            f"API response missing 'records' list at offset {expected_offset} "
            f"[classification=INVALID_PAYLOAD] [{meta}]."
        )

    if "status" in data and data.get("status") != "ok":
        raise RuntimeError(
            f"API response status is not 'ok' at offset {expected_offset} "
            f"[classification=INVALID_PAYLOAD] [{meta}]."
        )

    if "total" not in data:
        raise RuntimeError(
            f"API response missing 'total' at offset {expected_offset} "
            f"[classification=INVALID_PAYLOAD] [{meta}]."
        )

    page_total = _parse_strict_int(data.get("total"), allow_zero=False)
    if page_total is None:
        raw_total = data.get("total")
        is_zero_empty = (
            len(records) == 0
            and not isinstance(raw_total, bool)
            and (raw_total == 0 or (isinstance(raw_total, str) and raw_total.strip() == "0"))
        )
        if is_zero_empty:
            classification = (
                "EMPTY_API_RESPONSE_INITIAL" if expected_offset == 0 else "EMPTY_API_RESPONSE"
            )
            raise RuntimeError(
                f"Invalid API total at offset {expected_offset} "
                f"[classification={classification}] [{meta}]."
            )
        raise RuntimeError(
            f"Invalid API total at offset {expected_offset} "
            f"[classification=INVALID_PAYLOAD] [{meta}]."
        )

    if api_total is not None and page_total != api_total:
        raise RuntimeError(
            f"Inconsistent API total across pages: expected {api_total}, got {page_total} "
            f"at offset {expected_offset} [classification=TOTAL_MISMATCH] [{meta}]."
        )

    if "count" in data:
        count_val = _parse_strict_int(data.get("count"), allow_zero=True)
        if count_val is None or count_val != len(records):
            raise RuntimeError(
                f"API count mismatch at offset {expected_offset}: "
                f"count={data.get('count')!r}, len(records)={len(records)} "
                f"[classification=INVALID_PAYLOAD] [{meta}]."
            )

    if "offset" in data:
        echoed_offset = _parse_strict_int(data.get("offset"), allow_zero=True)
        if echoed_offset is None or echoed_offset != expected_offset:
            raise RuntimeError(
                f"API offset mismatch at offset {expected_offset}: "
                f"echoed_offset={data.get('offset')!r} "
                f"[classification=INVALID_PAYLOAD] [{meta}]."
            )

    if "limit" in data:
        echoed_limit = _parse_strict_int(data.get("limit"), allow_zero=False)
        if echoed_limit is None or echoed_limit != expected_limit:
            raise RuntimeError(
                f"API limit mismatch at offset {expected_offset}: "
                f"echoed_limit={data.get('limit')!r}, expected_limit={expected_limit} "
                f"[classification=INVALID_PAYLOAD] [{meta}]."
            )

    _validate_snapshot_metadata(
        data,
        expected_offset,
        meta,
        expected_updated=expected_updated,
        expected_updated_date=expected_updated_date,
    )

    return records, page_total


def _validate_pagination_integrity(
    page_offsets,
    fetched_records,
    api_total,
    batch_size,
    *,
    max_records=None,
):
    """
    Validate contiguous offset-based pagination integrity before marking a batch complete.

    Checks:
    - batch_size is positive.
    - At least one page was fetched and starts at offset 0.
    - No duplicate offsets exist.
    - Expected offset sequence matches `api_total` (or `min(api_total, max_records)` if bounded)
      and `batch_size` with no missing or unexpected offsets.
    - `fetched_records` matches expected total record count.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size <= 0:
        raise ValueError(f"batch_size must be a positive integer, got {batch_size!r}.")

    if not page_offsets:
        raise RuntimeError(
            "Pagination integrity failed: no pages fetched [classification=PAGINATION_INTEGRITY]."
        )

    if page_offsets[0] != 0:
        raise RuntimeError(
            f"Pagination integrity failed: first page offset must be 0, got {page_offsets[0]} "
            f"[classification=PAGINATION_INTEGRITY]."
        )

    seen = set()
    duplicates = []
    for off in page_offsets:
        if off in seen:
            duplicates.append(off)
        seen.add(off)
    if duplicates:
        raise RuntimeError(
            f"Pagination integrity failed: duplicate page offsets detected {sorted(set(duplicates))} "
            f"[classification=PAGINATION_INTEGRITY]."
        )

    if max_records is None:
        if api_total is None or api_total <= 0:
            raise RuntimeError(
                f"Pagination integrity failed: invalid api_total={api_total!r} "
                f"[classification=PAGINATION_INTEGRITY]."
            )
        expected_target = api_total
    else:
        if max_records <= 0:
            raise RuntimeError(
                f"Pagination integrity failed: invalid max_records={max_records!r} "
                f"[classification=PAGINATION_INTEGRITY]."
            )
        expected_target = min(api_total, max_records) if api_total is not None else max_records

    expected_page_count = math.ceil(expected_target / batch_size)
    expected_offsets = [idx * batch_size for idx in range(expected_page_count)]

    if page_offsets != expected_offsets:
        expected_set = set(expected_offsets)
        actual_set = set(page_offsets)
        missing = sorted(expected_set - actual_set)
        unexpected = sorted(actual_set - expected_set)
        raise RuntimeError(
            f"Pagination integrity failed: offset sequence mismatch "
            f"(missing={missing}, unexpected={unexpected}, "
            f"expected_count={len(expected_offsets)}, actual_count={len(page_offsets)}, "
            f"batch_size={batch_size}, expected_target={expected_target}) "
            f"[classification=PAGINATION_INTEGRITY]."
        )

    if fetched_records != expected_target:
        if max_records is None:
            raise RuntimeError(
                f"Incomplete extraction: fetched {fetched_records} records, "
                f"expected api_total={api_total} [classification=PAGINATION_INTEGRITY]."
            )
        raise RuntimeError(
            f"Incomplete bounded extraction: fetched {fetched_records} records, "
            f"expected {expected_target} [classification=PAGINATION_INTEGRITY]."
        )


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
    source_updated = None
    source_updated_date = None
    page_offsets = []
    seen_offsets = set()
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
        "source_updated": None,
        "source_updated_date": None,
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

    session = requests.Session()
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
                    session=session,
                )
                try:
                    records, page_total = _validate_page_payload(
                        data,
                        expected_limit=current_limit,
                        expected_offset=offset,
                        api_total=api_total,
                        api_key=api_key,
                        expected_updated=source_updated,
                        expected_updated_date=source_updated_date,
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

            page_meta = _format_page_metadata(
                data, current_limit, offset, api_total, api_key=api_key
            )
            page_updated, page_updated_date = _validate_snapshot_metadata(
                data,
                offset,
                page_meta,
                expected_updated=source_updated,
                expected_updated_date=source_updated_date,
            )

            if api_total is None:
                api_total = page_total
            if source_updated is None:
                source_updated = page_updated
            if source_updated_date is None:
                source_updated_date = page_updated_date

            if offset == 0 and len(records) == 0:
                raise RuntimeError(
                    f"Empty API response on initial page (offset 0) "
                    f"[classification=EMPTY_API_RESPONSE_INITIAL] [{page_meta}]."
                )
            if len(records) == 0:
                raise RuntimeError(
                    f"Empty intermediate API page at offset {offset} "
                    f"(fetched {fetched_records}/{api_total} records) "
                    f"[classification=EMPTY_INTERMEDIATE_PAGE] [{page_meta}]."
                )

            if offset in seen_offsets:
                raise RuntimeError(
                    f"Pagination integrity failed: duplicate page offset {offset} "
                    f"[classification=PAGINATION_INTEGRITY]."
                )

            page_path = os.path.join(batch_raw_dir, f"offset_{offset:05d}.json")
            atomic_write_json(page_path, data)
            seen_offsets.add(offset)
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

        _validate_pagination_integrity(
            page_offsets=page_offsets,
            fetched_records=fetched_records,
            api_total=api_total,
            batch_size=batch_size,
            max_records=max_records,
        )

        complete = True
        manifest.update(
            {
                "api_total": api_total,
                "source_updated": source_updated,
                "source_updated_date": source_updated_date,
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
                "source_updated": source_updated,
                "source_updated_date": source_updated_date,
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
    finally:
        session.close()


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
