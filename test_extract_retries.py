"""CI-safe mocked unit tests for extract.fetch_prices() retry, backoff, diagnostics, and redaction."""

import json
import logging
import urllib.parse
from unittest.mock import MagicMock, patch

import pytest
import requests

import extract


def _make_response(status_code=200, payload=None, headers=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = headers or {}
    resp.text = text
    resp.json.return_value = payload if payload is not None else {"total": 1, "records": [{"state": "Tamil Nadu"}]}
    if status_code >= 400:
        resp.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status_code} Error for url: https://api.data.gov.in/resource/test?api-key=RAW_KEY"
        )
    return resp


def test_timeout_retry_exhaustion_and_no_final_sleep(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_KEY_TEST_123")
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch("extract.requests.get", side_effect=requests.exceptions.ReadTimeout("timed out reading")) as mock_get, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="Max retries exceeded"):
            extract.fetch_prices(state="Tamil Nadu", limit=50, offset=950)

    assert mock_get.call_count == 1 + extract.MAX_RETRIES
    assert sleep_calls == [2, 4, 8, 16, 32]
    assert "6/5" not in caplog.text
    for retry_num in range(1, extract.MAX_RETRIES + 1):
        assert f"Retry {retry_num}/{extract.MAX_RETRIES}" in caplog.text
    assert "ReadTimeout" in caplog.text
    assert "limit=50" in caplog.text
    assert "offset=950" in caplog.text
    assert "attempt=6/6" in caplog.text
    assert "classification=TIMEOUT" in caplog.text
    assert "after " in caplog.text and "s (" in caplog.text
    assert "Max retries exhausted (5/5 retries, 6 attempts)" in caplog.text
    for call in mock_get.call_args_list:
        assert call.kwargs["timeout"] == extract.REQUEST_TIMEOUT


def test_transient_timeout_recovers_and_returns_expected_tuple(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_KEY_TEST_123")
    expected_payload = {"total": 100, "records": [{"state": "Tamil Nadu", "market": "Chennai"}]}
    sleep_calls = []

    with caplog.at_level(logging.INFO), \
         patch(
             "extract.requests.get",
             side_effect=[
                 requests.exceptions.ConnectTimeout("connect timed out"),
                 requests.exceptions.ReadTimeout("read timed out"),
                 _make_response(200, payload=expected_payload),
             ],
         ) as mock_get, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        result = extract.fetch_prices(state="Tamil Nadu", limit=50, offset=150)

    assert isinstance(result, tuple) and len(result) == 3
    data, retries, elapsed = result
    assert data == expected_payload
    assert retries == 2
    assert isinstance(elapsed, float) and elapsed >= 0
    assert mock_get.call_count == 3
    assert sleep_calls == [2, 4]
    assert "ConnectTimeout" in caplog.text
    assert "ReadTimeout" in caplog.text
    assert "offset=150" in caplog.text
    assert "limit=50" in caplog.text


def test_secret_redaction_in_connection_error_timeout_and_http_error(monkeypatch, caplog):
    raw_secret = "MY+SECRET/API=KEY_999"
    encoded_secret = urllib.parse.quote(raw_secret, safe="")
    monkeypatch.setenv("AGMARKNET_API_KEY", raw_secret)

    # 1. ConnectionError & Timeout carrying both raw and URL-encoded secret
    with caplog.at_level(logging.WARNING), \
         patch(
             "extract.requests.get",
             side_effect=[
                 requests.exceptions.ConnectionError(f"failed url api-key={raw_secret}"),
                 requests.exceptions.ReadTimeout(f"timeout url api-key={encoded_secret}"),
                 _make_response(200),
             ],
         ), \
         patch("extract.time.sleep"):
        extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20)

    assert raw_secret not in caplog.text
    assert encoded_secret not in caplog.text
    assert "<REDACTED>" in caplog.text

    # 2. Exhausted exception message must also redact secret
    caplog.clear()
    with caplog.at_level(logging.WARNING), \
         patch(
             "extract.requests.get",
             side_effect=requests.exceptions.ReadTimeout(f"timeout url api-key={encoded_secret}"),
         ), \
         patch("extract.time.sleep"):
        with pytest.raises(RuntimeError) as exc_info:
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20)

    assert raw_secret not in str(exc_info.value)
    assert encoded_secret not in str(exc_info.value)
    assert raw_secret not in caplog.text
    assert encoded_secret not in caplog.text
    assert exc_info.value.__cause__ is None

    # 3. HTTP 403 response body redaction
    caplog.clear()
    with caplog.at_level(logging.ERROR), \
         patch(
             "extract.requests.get",
             return_value=_make_response(403, text=f"Invalid api-key {raw_secret}"),
         ):
        with pytest.raises(requests.exceptions.HTTPError, match="HTTP 403"):
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20)

    assert raw_secret not in caplog.text
    assert "<REDACTED>" in caplog.text

    # 4. Other non-200 HTTP error (e.g. 404) redacts URL containing secret
    caplog.clear()
    resp_404 = _make_response(404)
    resp_404.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"404 Client Error for url: https://api.data.gov.in/resource/x?api-key={encoded_secret}"
    )
    with caplog.at_level(logging.ERROR), patch("extract.requests.get", return_value=resp_404):
        with pytest.raises(requests.exceptions.HTTPError) as exc_404:
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20)

    assert encoded_secret not in caplog.text
    assert encoded_secret not in str(exc_404.value)
    assert "<REDACTED>" in caplog.text


@pytest.mark.parametrize(
    "header_value,default_wait,expected",
    [
        (None, 2, 2),
        ("", 4, 4),
        ("15", 2, 15),
        ("0", 8, 0),
        ("120", 2, 60),
        ("-5", 8, 8),
        ("Wed, 21 Oct 2026 07:28:00 GMT", 4, 4),
        ("not-a-number", 16, 16),
        (None, 128, 60),
    ],
)
def test_parse_retry_after(header_value, default_wait, expected):
    assert extract._parse_retry_after(header_value, default_wait) == expected


def test_http_429_respects_capped_retry_after_and_no_final_sleep(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_KEY_TEST_123")
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch(
             "extract.requests.get",
             side_effect=[
                 _make_response(429, headers={"Retry-After": "999"}),
                 _make_response(429, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}),
                 _make_response(429, headers={"Retry-After": "5"}),
                 _make_response(429, headers={"Retry-After": "-10"}),
                 _make_response(429, headers={}),
                 _make_response(429, headers={"Retry-After": "999"}),
             ],
         ) as mock_get, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="Max retries exceeded"):
            extract.fetch_prices(state="Tamil Nadu", limit=50, offset=100)

    assert mock_get.call_count == 6
    assert sleep_calls == [60, 4, 5, 16, 32]
    assert "6/5" not in caplog.text


def test_http_500_exhaustion_no_final_sleep(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_KEY_TEST_123")
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch("extract.requests.get", return_value=_make_response(503)) as mock_get, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="Max retries exceeded"):
            extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0)

    assert mock_get.call_count == 6
    assert sleep_calls == [2, 4, 8, 16, 32]
    assert "HTTP 503 Server Error" in caplog.text
    assert "6/5" not in caplog.text


def _make_record(market="Chennai", commodity="Tomato", arrival_date="21/12/2026"):
    return {
        "state": "Tamil Nadu",
        "district": "Chennai",
        "market": market,
        "commodity": commodity,
        "variety": "Local",
        "grade": "FAQ",
        "arrival_date": arrival_date,
        "min_price": 1000,
        "max_price": 1500,
        "modal_price": 1200,
    }


DEFAULT_UPDATED = 1796821603
DEFAULT_UPDATED_DATE = "2026-12-09T13:06:43Z"


_OMIT = object()


def _make_page(
    total=4,
    records=None,
    status="ok",
    count=None,
    limit="2",
    offset="0",
    message="Resource lists",
    updated=DEFAULT_UPDATED,
    updated_date=DEFAULT_UPDATED_DATE,
):
    recs = records if records is not None else [_make_record(market=f"M{i}") for i in range(2)]
    payload = {"total": total, "records": recs}
    if status is not None:
        payload["status"] = status
    if message is not None:
        payload["message"] = message
    payload["count"] = len(recs) if count is None else count
    if limit is not None:
        payload["limit"] = limit
    if offset is not None:
        payload["offset"] = offset
    if updated is not _OMIT:
        payload["updated"] = updated
    if updated_date is not _OMIT:
        payload["updated_date"] = updated_date
    return payload


def test_validate_page_payload_accepts_valid_full_and_minimal_pages():
    full = _make_page(total=7082, records=[_make_record()], count=1, limit="50", offset="100")
    recs, total = extract._validate_page_payload(
        full,
        expected_limit=50,
        expected_offset=100,
        api_total=7082,
        expected_updated=DEFAULT_UPDATED,
        expected_updated_date=DEFAULT_UPDATED_DATE,
    )
    assert len(recs) == 1
    assert total == 7082

    minimal = {
        "total": "7082",
        "records": [_make_record()],
        "updated": DEFAULT_UPDATED,
        "updated_date": DEFAULT_UPDATED_DATE,
    }
    recs_m, total_m = extract._validate_page_payload(minimal, expected_limit=50, expected_offset=0, api_total=None)
    assert len(recs_m) == 1
    assert total_m == 7082


@pytest.mark.parametrize(
    "bad_payload,expected_match",
    [
        ({"status": "ok", "total": 0, "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": "0", "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": 0.0, "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "count": 0, "limit": "50", "offset": "100", "records": []}, "missing 'total'"),
        ({"status": "ok", "total": None, "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": "", "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": "abc", "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": -10, "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": True, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "Invalid API total"),
        ({"status": "ok", "total": False, "count": 0, "limit": "50", "offset": "100", "records": []}, "Invalid API total"),
        ({"status": "ok", "total": 7082.0, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "Invalid API total"),
        ({"status": "ok", "total": 7082.5, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "Invalid API total"),
        ({"status": "error", "total": 7082, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "status is not 'ok'"),
        ({"status": None, "total": 7082, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "status is not 'ok'"),
        ({"status": "ok", "total": 7082, "count": 1, "limit": "50", "offset": "100", "records": "not-a-list"}, "missing 'records' list"),
        ({"status": "ok", "total": 7085, "count": 1, "limit": "50", "offset": "100", "records": [_make_record()]}, "Inconsistent API total across pages: expected 7082, got 7085"),
        ({"status": "ok", "total": 7082, "count": 2, "limit": "50", "offset": "100", "records": [_make_record()]}, "count mismatch"),
        ({"status": "ok", "total": 7082, "count": None, "limit": "50", "offset": "100", "records": [_make_record()]}, "count mismatch"),
        ({"status": "ok", "total": 7082, "count": True, "limit": "50", "offset": "100", "records": [_make_record()]}, "count mismatch"),
        ({"status": "ok", "total": 7082, "count": 1, "limit": "50", "offset": "50", "records": [_make_record()]}, "offset mismatch"),
        ({"status": "ok", "total": 7082, "count": 1, "limit": "50", "offset": False, "records": [_make_record()]}, "offset mismatch"),
        ({"status": "ok", "total": 7082, "count": 1, "limit": "25", "offset": "100", "records": [_make_record()]}, "limit mismatch"),
        ({"status": "ok", "total": 7082, "count": 1, "limit": 50.0, "offset": "100", "records": [_make_record()]}, "limit mismatch"),
        (["not", "a", "dict"], "not a JSON object"),
    ],
)
def test_validate_page_payload_rejects_anomalies(bad_payload, expected_match):
    with pytest.raises(RuntimeError, match=expected_match):
        extract._validate_page_payload(bad_payload, expected_limit=50, expected_offset=100, api_total=7082)


def test_extract_batch_recovers_from_transient_total_zero(tmp_path, caplog):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=3, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    bad_page_2 = _make_page(total=0, records=[], count=0, limit="2", offset="2", message="transient glitch")
    good_page_2 = _make_page(total=3, records=[_make_record(market="C")], limit="2", offset="2")
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch(
             "extract.fetch_prices",
             side_effect=[(page_0, 0, 0.1), (bad_page_2, 0, 0.1), (good_page_2, 0, 0.1)],
         ) as mock_fetch, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        manifest = extract.extract_batch(
            "batch_recover_01",
            batch_size=2,
            raw_root=raw_root,
            manifests_root=man_root,
        )

    assert mock_fetch.call_count == 3
    assert [call.kwargs["offset"] for call in mock_fetch.call_args_list] == [0, 2, 2]
    assert sleep_calls == [extract.REQUEST_DELAY_SECONDS, 2]
    assert manifest["complete"] is True
    assert manifest["api_total"] == 3
    assert manifest["fetched_records"] == 3
    assert manifest["page_offsets"] == [0, 2]
    assert "Anomaly retry 1/2" in caplog.text

    saved_page_2 = json.load(open(tmp_path / "raw" / "batch_recover_01" / "offset_00002.json", encoding="utf-8"))
    assert saved_page_2["total"] == 3
    assert len(saved_page_2["records"]) == 1


def test_extract_batch_exhausts_anomaly_retries_without_writing_bad_page_or_leaking_secrets(
    tmp_path, monkeypatch, caplog
):
    secret = "SECRET_BATCH_KEY_456"
    record_marker = "PRIVATE_RECORD_MARKER_DO_NOT_LOG"
    monkeypatch.setenv("AGMARKNET_API_KEY", secret)
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")

    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    bad_page_2 = _make_page(
        total=0,
        records=[_make_record(market=record_marker)],
        count=1,
        limit="2",
        offset="2",
        message=f"upstream error for key {secret}",
    )
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch(
             "extract.fetch_prices",
             side_effect=[(page_0, 0, 0.1), (bad_page_2, 0, 0.1), (bad_page_2, 0, 0.1), (bad_page_2, 0, 0.1)],
         ) as mock_fetch, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="Invalid API total") as exc_info:
            extract.extract_batch(
                "batch_bad_01",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    assert mock_fetch.call_count == 1 + (1 + extract.MAX_PAGE_ANOMALY_RETRIES)
    assert [call.kwargs["offset"] for call in mock_fetch.call_args_list] == [0, 2, 2, 2]
    assert sleep_calls == [extract.REQUEST_DELAY_SECONDS, 2, 4]
    assert not (tmp_path / "raw" / "batch_bad_01" / "offset_00002.json").exists()

    manifest = json.load(open(tmp_path / "manifests" / "batch_bad_01.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["api_total"] == 4
    assert manifest["fetched_records"] == 2
    assert manifest["page_offsets"] == [0]

    err_msg = str(exc_info.value)
    assert "total=0 (int)" in err_msg
    assert "records_len=1" in err_msg
    assert "status='ok'" in err_msg
    assert "<REDACTED>" in err_msg
    assert secret not in err_msg
    assert secret not in caplog.text
    assert record_marker not in err_msg
    assert record_marker not in caplog.text


# ---------------------------------------------------------------------------
# Phase 1: Snapshot metadata consistency, pagination integrity, empty pages
# ---------------------------------------------------------------------------

def test_extract_batch_multipage_success_records_snapshot_metadata(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(
        total=3,
        records=[_make_record(market="A"), _make_record(market="B")],
        limit="2",
        offset="0",
        updated=DEFAULT_UPDATED,
        updated_date=DEFAULT_UPDATED_DATE,
    )
    page_2 = _make_page(
        total=3,
        records=[_make_record(market="C")],
        limit="2",
        offset="2",
        updated=DEFAULT_UPDATED,
        updated_date="2026-12-09T13:06:43+00:00",  # Same instant, normalized to Z
    )

    with patch("extract.fetch_prices", side_effect=[(page_0, 0, 0.1), (page_2, 0, 0.1)]), \
         patch("extract.time.sleep"):
        manifest = extract.extract_batch(
            "batch_phase1_ok",
            batch_size=2,
            raw_root=raw_root,
            manifests_root=man_root,
        )

    assert manifest["complete"] is True
    assert manifest["api_total"] == 3
    assert manifest["fetched_records"] == 3
    assert manifest["unique_records"] == 3
    assert manifest["duplicate_records"] == 0
    assert manifest["page_count"] == 2
    assert manifest["page_offsets"] == [0, 2]
    assert manifest["source_updated"] == DEFAULT_UPDATED
    assert manifest["source_updated_date"] == DEFAULT_UPDATED_DATE
    assert (tmp_path / "raw" / "batch_phase1_ok" / "offset_00000.json").is_file()
    assert (tmp_path / "raw" / "batch_phase1_ok" / "offset_00002.json").is_file()

    disk_manifest = json.load(open(tmp_path / "manifests" / "batch_phase1_ok.json", encoding="utf-8"))
    assert disk_manifest["complete"] is True
    assert disk_manifest["source_updated"] == DEFAULT_UPDATED
    assert disk_manifest["source_updated_date"] == DEFAULT_UPDATED_DATE


def test_extract_batch_rejects_updated_date_mismatch_across_pages(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    page_2_stale = _make_page(
        total=4,
        records=[_make_record(market="C"), _make_record(market="D")],
        limit="2",
        offset="2",
        updated_date="2026-12-09T14:00:00Z",
    )

    with patch(
        "extract.fetch_prices",
        side_effect=[(page_0, 0, 0.1), (page_2_stale, 0, 0.1), (page_2_stale, 0, 0.1), (page_2_stale, 0, 0.1)],
    ), patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match=r"Snapshot metadata mismatch for 'updated_date'.*SNAPSHOT_MISMATCH"):
            extract.extract_batch(
                "batch_bad_updated_date",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    assert not (tmp_path / "raw" / "batch_bad_updated_date" / "offset_00002.json").exists()
    manifest = json.load(open(tmp_path / "manifests" / "batch_bad_updated_date.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["source_updated"] == DEFAULT_UPDATED
    assert manifest["source_updated_date"] == DEFAULT_UPDATED_DATE
    assert manifest["page_offsets"] == [0]


def test_extract_batch_rejects_updated_mismatch_across_pages(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    page_2_changed = _make_page(
        total=4,
        records=[_make_record(market="C"), _make_record(market="D")],
        limit="2",
        offset="2",
        updated=DEFAULT_UPDATED + 60,
    )

    with patch(
        "extract.fetch_prices",
        side_effect=[(page_0, 0, 0.1), (page_2_changed, 0, 0.1), (page_2_changed, 0, 0.1), (page_2_changed, 0, 0.1)],
    ), patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match=r"Snapshot metadata mismatch for 'updated'.*SNAPSHOT_MISMATCH"):
            extract.extract_batch(
                "batch_bad_updated",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    assert not (tmp_path / "raw" / "batch_bad_updated" / "offset_00002.json").exists()
    manifest = json.load(open(tmp_path / "manifests" / "batch_bad_updated.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["source_updated"] == DEFAULT_UPDATED
    assert manifest["source_updated_date"] == DEFAULT_UPDATED_DATE


@pytest.mark.parametrize(
    "overrides,expected_match",
    [
        ({"updated": None}, "Invalid snapshot metadata 'updated'"),
        ({"updated": 0}, "Invalid snapshot metadata 'updated'"),
        ({"updated": -5}, "Invalid snapshot metadata 'updated'"),
        ({"updated": True}, "Invalid snapshot metadata 'updated'"),
        ({"updated": 1796821603.5}, "Invalid snapshot metadata 'updated'"),
        ({"updated": "not-an-int"}, "Invalid snapshot metadata 'updated'"),
        ({"updated_date": None}, "Invalid snapshot metadata 'updated_date'"),
        ({"updated_date": ""}, "Invalid snapshot metadata 'updated_date'"),
        ({"updated_date": "2026-12-09T13:06:43"}, "Invalid snapshot metadata 'updated_date'"),
        ({"updated_date": "not-a-date"}, "Invalid snapshot metadata 'updated_date'"),
    ],
)
def test_validate_page_payload_rejects_invalid_snapshot_metadata(overrides, expected_match):
    bad = _make_page(total=2, records=[_make_record()], count=1, limit="2", offset="0", **overrides)
    with pytest.raises(RuntimeError, match=expected_match):
        extract._validate_page_payload(bad, expected_limit=2, expected_offset=0, api_total=None)


def test_validate_page_payload_rejects_missing_snapshot_fields():
    no_updated = _make_page(total=2, records=[_make_record()], count=1, limit="2", offset="0")
    del no_updated["updated"]
    with pytest.raises(RuntimeError, match="missing required snapshot metadata 'updated'"):
        extract._validate_page_payload(no_updated, expected_limit=2, expected_offset=0, api_total=None)

    no_updated_date = _make_page(total=2, records=[_make_record()], count=1, limit="2", offset="0")
    del no_updated_date["updated_date"]
    with pytest.raises(RuntimeError, match="missing required snapshot metadata 'updated_date'"):
        extract._validate_page_payload(no_updated_date, expected_limit=2, expected_offset=0, api_total=None)


def test_extract_batch_rejects_inconsistent_api_total_and_writes_incomplete_manifest(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    page_2_bad_total = _make_page(total=6, records=[_make_record(market="C"), _make_record(market="D")], limit="2", offset="2")

    with patch(
        "extract.fetch_prices",
        side_effect=[
            (page_0, 0, 0.1),
            (page_2_bad_total, 0, 0.1),
            (page_2_bad_total, 0, 0.1),
            (page_2_bad_total, 0, 0.1),
        ],
    ), patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match=r"Inconsistent API total across pages.*TOTAL_MISMATCH"):
            extract.extract_batch(
                "batch_bad_total_phase1",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    manifest = json.load(open(tmp_path / "manifests" / "batch_bad_total_phase1.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["api_total"] == 4
    assert manifest["fetched_records"] == 2
    assert manifest["page_offsets"] == [0]


def test_validate_pagination_integrity_valid_and_invalid_sequences():
    # Valid full extraction
    extract._validate_pagination_integrity([0, 100, 200], fetched_records=250, api_total=250, batch_size=100)
    # Valid bounded extraction
    extract._validate_pagination_integrity([0, 100], fetched_records=150, api_total=500, batch_size=100, max_records=150)

    # Empty page list
    with pytest.raises(RuntimeError, match="no pages fetched"):
        extract._validate_pagination_integrity([], fetched_records=0, api_total=100, batch_size=100)

    # Does not start at offset 0
    with pytest.raises(RuntimeError, match="first page offset must be 0"):
        extract._validate_pagination_integrity([100, 200], fetched_records=200, api_total=200, batch_size=100)

    # Duplicate offset
    with pytest.raises(RuntimeError, match="duplicate page offsets"):
        extract._validate_pagination_integrity([0, 100, 100], fetched_records=250, api_total=250, batch_size=100)

    # Missing intermediate page
    with pytest.raises(RuntimeError, match=r"missing=\[100\]"):
        extract._validate_pagination_integrity([0, 200], fetched_records=250, api_total=250, batch_size=100)

    # Unexpected offset
    with pytest.raises(RuntimeError, match=r"unexpected=\[300\]"):
        extract._validate_pagination_integrity([0, 100, 300], fetched_records=250, api_total=250, batch_size=100)

    # Out-of-order offsets
    with pytest.raises(RuntimeError, match="offset sequence mismatch"):
        extract._validate_pagination_integrity([0, 200, 100], fetched_records=250, api_total=250, batch_size=100)

    # Count mismatch even with valid offsets
    with pytest.raises(RuntimeError, match="Incomplete extraction: fetched 249 records, expected api_total=250"):
        extract._validate_pagination_integrity([0, 100, 200], fetched_records=249, api_total=250, batch_size=100)


def test_extract_batch_empty_initial_http_200_fails_with_classification(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    empty_page = _make_page(
        total=0,
        records=[],
        status="ok",
        count=0,
        limit="100",
        offset="0",
        message="Resource lists",
    )

    with patch(
        "extract.fetch_prices",
        side_effect=[(empty_page, 0, 0.1), (empty_page, 0, 0.1), (empty_page, 0, 0.1)],
    ), patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match=r"Invalid API total.*EMPTY_API_RESPONSE_INITIAL"):
            extract.extract_batch(
                "batch_empty_initial",
                batch_size=100,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    assert not (tmp_path / "raw" / "batch_empty_initial" / "offset_00000.json").exists()
    manifest = json.load(open(tmp_path / "manifests" / "batch_empty_initial.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["fetched_records"] == 0
    assert manifest["page_offsets"] == []


def test_extract_batch_empty_intermediate_page_fails_and_writes_incomplete_manifest(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    empty_mid = _make_page(total=4, records=[], count=0, limit="2", offset="2")

    with patch("extract.fetch_prices", side_effect=[(page_0, 0, 0.1), (empty_mid, 0, 0.1)]), \
         patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match=r"Empty intermediate API page.*EMPTY_INTERMEDIATE_PAGE"):
            extract.extract_batch(
                "batch_empty_mid",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    assert not (tmp_path / "raw" / "batch_empty_mid" / "offset_00002.json").exists()
    manifest = json.load(open(tmp_path / "manifests" / "batch_empty_mid.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["api_total"] == 4
    assert manifest["fetched_records"] == 2
    assert manifest["page_offsets"] == [0]


def test_extract_batch_does_not_mark_complete_if_pagination_integrity_fails(tmp_path):
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")
    page_0 = _make_page(total=2, records=[_make_record(market="A")], limit="2", offset="0")

    with patch("extract.fetch_prices", return_value=(page_0, 0, 0.1)), \
         patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match="Incomplete extraction: fetched 1 records, expected api_total=2"):
            extract.extract_batch(
                "batch_short_page",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    manifest = json.load(open(tmp_path / "manifests" / "batch_short_page.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["api_total"] == 2
    assert manifest["fetched_records"] == 1


def test_snapshot_mismatch_redacts_secret_in_error(monkeypatch):
    secret = "SNAPSHOT_SECRET_XYZ_789"
    monkeypatch.setenv("AGMARKNET_API_KEY", secret)
    bad = _make_page(
        total=4,
        records=[_make_record()],
        count=1,
        limit="2",
        offset="2",
        updated=DEFAULT_UPDATED + 1,
        message=f"error key={secret}",
    )
    with pytest.raises(RuntimeError) as exc_info:
        extract._validate_page_payload(
            bad,
            expected_limit=2,
            expected_offset=2,
            api_total=4,
            api_key=secret,
            expected_updated=DEFAULT_UPDATED,
            expected_updated_date=DEFAULT_UPDATED_DATE,
        )
    msg = str(exc_info.value)
    assert secret not in msg
    assert "<REDACTED>" in msg
    assert "SNAPSHOT_MISMATCH" in msg


# ---------------------------------------------------------------------------
# Managed HTTP session reuse and response/session lifecycle
# ---------------------------------------------------------------------------

def test_fetch_prices_without_session_uses_requests_get_and_closes_response(monkeypatch):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_STANDALONE_KEY")
    payload = {"total": 1, "records": [{"state": "Tamil Nadu"}]}
    resp = _make_response(200, payload=payload)

    with patch("extract.requests.get", return_value=resp) as mock_get:
        data, retries, elapsed = extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0)

    assert data == payload
    assert retries == 0
    assert isinstance(elapsed, float) and elapsed >= 0
    mock_get.assert_called_once()
    assert mock_get.call_args.kwargs["timeout"] == (15, 30)
    resp.close.assert_called_once()


def test_extract_batch_reuses_single_session_across_pages_and_closes_on_success(tmp_path, monkeypatch):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_SESSION_KEY")
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")

    page_0 = _make_page(total=5, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    page_2 = _make_page(total=5, records=[_make_record(market="C"), _make_record(market="D")], limit="2", offset="2")
    page_4 = _make_page(total=5, records=[_make_record(market="E")], limit="2", offset="4")
    responses = [_make_response(200, payload=p) for p in (page_0, page_2, page_4)]

    mock_session = MagicMock()
    mock_session.get.side_effect = responses

    with patch("extract.requests.Session", return_value=mock_session) as mock_session_cls, \
         patch("extract.requests.get") as mock_requests_get, \
         patch("extract.time.sleep") as mock_sleep:
        manifest = extract.extract_batch(
            "batch_session_ok",
            batch_size=2,
            raw_root=raw_root,
            manifests_root=man_root,
        )

    mock_session_cls.assert_called_once()
    mock_requests_get.assert_not_called()
    assert mock_session.get.call_count == 3
    for call in mock_session.get.call_args_list:
        assert call.kwargs["timeout"] == (15, 30)
    for resp in responses:
        resp.close.assert_called_once()
    mock_session.close.assert_called_once()
    assert mock_sleep.call_count == 2

    assert manifest["complete"] is True
    assert manifest["api_total"] == 5
    assert manifest["fetched_records"] == 5
    assert manifest["page_offsets"] == [0, 2, 4]
    assert (tmp_path / "raw" / "batch_session_ok" / "offset_00000.json").is_file()
    assert (tmp_path / "raw" / "batch_session_ok" / "offset_00002.json").is_file()
    assert (tmp_path / "raw" / "batch_session_ok" / "offset_00004.json").is_file()


def test_extract_batch_closes_session_on_payload_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_SESSION_KEY")
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")

    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    bad_page_2 = _make_page(total=4, records=[], count=0, limit="2", offset="2")
    responses = [_make_response(200, payload=page_0), _make_response(200, payload=bad_page_2)]

    mock_session = MagicMock()
    mock_session.get.side_effect = responses

    with patch("extract.requests.Session", return_value=mock_session) as mock_session_cls, \
         patch("extract.requests.get") as mock_requests_get, \
         patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match="EMPTY_INTERMEDIATE_PAGE"):
            extract.extract_batch(
                "batch_session_fail_payload",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    mock_session_cls.assert_called_once()
    mock_requests_get.assert_not_called()
    for resp in responses:
        resp.close.assert_called_once()
    mock_session.close.assert_called_once()

    manifest = json.load(open(tmp_path / "manifests" / "batch_session_fail_payload.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["page_offsets"] == [0]


def test_extract_batch_closes_session_on_exhausted_connection_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_SESSION_KEY")
    raw_root = str(tmp_path / "raw")
    man_root = str(tmp_path / "manifests")

    page_0 = _make_page(total=4, records=[_make_record(market="A"), _make_record(market="B")], limit="2", offset="0")
    resp_0 = _make_response(200, payload=page_0)
    mock_session = MagicMock()
    mock_session.get.side_effect = [resp_0] + [requests.exceptions.ConnectionError("reset")] * (
        1 + extract.MAX_RETRIES
    )

    with patch("extract.requests.Session", return_value=mock_session) as mock_session_cls, \
         patch("extract.requests.get") as mock_requests_get, \
         patch("extract.time.sleep"):
        with pytest.raises(RuntimeError, match="classification=CONNECTION_ERROR"):
            extract.extract_batch(
                "batch_session_fail_conn",
                batch_size=2,
                raw_root=raw_root,
                manifests_root=man_root,
            )

    mock_session_cls.assert_called_once()
    mock_requests_get.assert_not_called()
    assert mock_session.get.call_count == 1 + (1 + extract.MAX_RETRIES)
    resp_0.close.assert_called_once()
    # MAX_RETRIES resets during retry recovery + 1 final close in extract_batch finally
    assert mock_session.close.call_count == extract.MAX_RETRIES + 1

    manifest = json.load(open(tmp_path / "manifests" / "batch_session_fail_conn.json", encoding="utf-8"))
    assert manifest["complete"] is False
    assert manifest["page_offsets"] == [0]


def test_fetch_prices_closes_responses_on_retries_and_errors(monkeypatch):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_CLOSE_KEY")
    mock_session = MagicMock()

    # 1. Retry sequence: 503 -> 429 -> 200
    r_503 = _make_response(503)
    r_429 = _make_response(429, headers={"Retry-After": "1"})
    r_200 = _make_response(200)
    mock_session.get.side_effect = [r_503, r_429, r_200]
    with patch("extract.time.sleep"):
        data, retries, _ = extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0, session=mock_session)
    assert retries == 2
    assert "records" in data
    r_503.close.assert_called_once()
    r_429.close.assert_called_once()
    r_200.close.assert_called_once()
    # HTTP 429/503 responses come over working connections, so pool is not reset
    mock_session.close.assert_not_called()

    # 2. HTTP 403 client error closes response
    r_403 = _make_response(403, text="forbidden")
    mock_session.get.side_effect = [r_403]
    with pytest.raises(requests.exceptions.HTTPError, match="HTTP 403"):
        extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0, session=mock_session)
    r_403.close.assert_called_once()

    # 3. Other HTTP error (404) closes response
    r_404 = _make_response(404)
    mock_session.get.side_effect = [r_404]
    with pytest.raises(requests.exceptions.HTTPError):
        extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0, session=mock_session)
    r_404.close.assert_called_once()

    # 4. JSON decode error closes response
    r_bad_json = _make_response(200)
    r_bad_json.json.side_effect = json.JSONDecodeError("Expecting value", "", 0)
    mock_session.get.side_effect = [r_bad_json]
    with pytest.raises(json.JSONDecodeError):
        extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0, session=mock_session)
    r_bad_json.close.assert_called_once()

    # 5. Mid-body ChunkedEncodingError (subclass of ConnectionError) closes response and resets pool
    r_chunked = _make_response(200)
    r_chunked.json.side_effect = requests.exceptions.ChunkedEncodingError("connection broken")
    r_ok = _make_response(200)
    mock_session.get.side_effect = [r_chunked, r_ok]
    with patch("extract.time.sleep"):
        _, retries, _ = extract.fetch_prices(state="Tamil Nadu", limit=50, offset=0, session=mock_session)
    assert retries == 1
    r_chunked.close.assert_called_once()
    r_ok.close.assert_called_once()
    mock_session.close.assert_called_once()


def test_session_connection_timeout_retries_remain_bounded(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_TIMEOUT_KEY")
    mock_session = MagicMock()
    mock_session.get.side_effect = requests.exceptions.ConnectTimeout("connect timed out")
    sleep_calls = []

    with caplog.at_level(logging.WARNING), \
         patch("extract.requests.get") as mock_requests_get, \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="Max retries exceeded"):
            extract.fetch_prices(state="Tamil Nadu", limit=50, offset=200, session=mock_session)

    mock_requests_get.assert_not_called()
    assert mock_session.get.call_count == 1 + extract.MAX_RETRIES
    assert sleep_calls == [2, 4, 8, 16, 32]
    assert mock_session.close.call_count == extract.MAX_RETRIES
    assert "classification=TIMEOUT" in caplog.text
    assert "Max retries exhausted (5/5 retries, 6 attempts)" in caplog.text
    for call in mock_session.get.call_args_list:
        assert call.kwargs["timeout"] == (15, 30)


def test_stale_connection_recovery_resets_session_and_respects_retry_limit(monkeypatch, caplog):
    monkeypatch.setenv("AGMARKNET_API_KEY", "SECRET_STALE_KEY")
    expected_payload = {"total": 2, "records": [{"state": "Tamil Nadu"}]}
    sleep_calls = []

    # 1. Transient stale keep-alive drop recovers on next attempt after clearing session pool
    real_session = requests.Session()
    try:
        https_adapter = real_session.get_adapter("https://")
        resp_ok = _make_response(200, payload=expected_payload)
        with caplog.at_level(logging.WARNING), \
             patch.object(
                 real_session,
                 "get",
                 side_effect=[
                     requests.exceptions.ConnectionError(
                         "('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))"
                     ),
                     resp_ok,
                 ],
             ) as mock_get, \
             patch.object(https_adapter.poolmanager, "clear", wraps=https_adapter.poolmanager.clear) as mock_clear, \
             patch("extract.time.sleep", side_effect=sleep_calls.append):
            data, retries, _ = extract.fetch_prices(state="Tamil Nadu", limit=50, offset=100, session=real_session)

        assert data == expected_payload
        assert retries == 1
        assert mock_get.call_count == 2
        assert sleep_calls == [2]
        mock_clear.assert_called_once()
        resp_ok.close.assert_called_once()
        assert "Resetting HTTP session pool after CONNECTION_ERROR" in caplog.text
        # Adapters stay mounted so the real session remains reusable after reset
        assert "https://" in real_session.adapters
    finally:
        real_session.close()

    # 2. Persistent stale/connection failures remain strictly bounded at MAX_RETRIES
    caplog.clear()
    sleep_calls.clear()
    mock_session = MagicMock()
    mock_session.get.side_effect = requests.exceptions.ConnectionError("Connection reset by peer")
    with caplog.at_level(logging.WARNING), \
         patch("extract.time.sleep", side_effect=sleep_calls.append):
        with pytest.raises(RuntimeError, match="classification=CONNECTION_ERROR"):
            extract.fetch_prices(state="Tamil Nadu", limit=50, offset=100, session=mock_session)

    assert mock_session.get.call_count == 1 + extract.MAX_RETRIES
    assert sleep_calls == [2, 4, 8, 16, 32]
    assert mock_session.close.call_count == extract.MAX_RETRIES
    assert "Max retries exhausted (5/5 retries, 6 attempts)" in caplog.text


def test_session_secret_redaction_on_connection_error_timeout_and_http_error(monkeypatch, caplog):
    raw_secret = "SESSION+SECRET/KEY=42"
    encoded_secret = urllib.parse.quote(raw_secret, safe="")
    monkeypatch.setenv("AGMARKNET_API_KEY", raw_secret)
    mock_session = MagicMock()

    # 1. ConnectionError + ReadTimeout with raw and encoded secrets
    mock_session.get.side_effect = [
        requests.exceptions.ConnectionError(f"stale socket api-key={raw_secret}"),
        requests.exceptions.ReadTimeout(f"read timeout api-key={encoded_secret}"),
        _make_response(200),
    ]
    with caplog.at_level(logging.WARNING), patch("extract.time.sleep"):
        extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20, session=mock_session)
    assert raw_secret not in caplog.text
    assert encoded_secret not in caplog.text
    assert "<REDACTED>" in caplog.text

    # 2. Exhausted RuntimeError message redacts secret and suppresses __cause__
    caplog.clear()
    mock_session.get.side_effect = requests.exceptions.ConnectionError(f"reset api-key={encoded_secret}")
    with caplog.at_level(logging.WARNING), patch("extract.time.sleep"):
        with pytest.raises(RuntimeError) as exc_info:
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20, session=mock_session)
    assert raw_secret not in str(exc_info.value)
    assert encoded_secret not in str(exc_info.value)
    assert raw_secret not in caplog.text
    assert encoded_secret not in caplog.text
    assert exc_info.value.__cause__ is None

    # 3. HTTP 403 body and HTTP 404 URL redaction
    caplog.clear()
    mock_session.get.side_effect = [_make_response(403, text=f"Forbidden key {raw_secret}")]
    with caplog.at_level(logging.ERROR):
        with pytest.raises(requests.exceptions.HTTPError, match="HTTP 403"):
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20, session=mock_session)
    assert raw_secret not in caplog.text
    assert "<REDACTED>" in caplog.text

    caplog.clear()
    resp_404 = _make_response(404)
    resp_404.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"404 Client Error for url: https://api.data.gov.in/resource/x?api-key={encoded_secret}"
    )
    mock_session.get.side_effect = [resp_404]
    with caplog.at_level(logging.ERROR):
        with pytest.raises(requests.exceptions.HTTPError) as exc_404:
            extract.fetch_prices(state="Tamil Nadu", limit=10, offset=20, session=mock_session)
    assert encoded_secret not in caplog.text
    assert encoded_secret not in str(exc_404.value)
    assert "<REDACTED>" in caplog.text
