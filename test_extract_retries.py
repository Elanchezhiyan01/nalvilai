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
    assert "after " in caplog.text and "s (" in caplog.text
    assert "Max retries exhausted (5/5 retries, 6 attempts)" in caplog.text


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


def _make_page(total=4, records=None, status="ok", count=None, limit="2", offset="0", message="Resource lists"):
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
    return payload


def test_validate_page_payload_accepts_valid_full_and_minimal_pages():
    full = _make_page(total=7082, records=[_make_record()], count=1, limit="50", offset="100")
    recs, total = extract._validate_page_payload(full, expected_limit=50, expected_offset=100, api_total=7082)
    assert len(recs) == 1
    assert total == 7082

    minimal = {"total": "7082", "records": [_make_record()]}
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
