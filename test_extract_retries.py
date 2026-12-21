"""CI-safe mocked unit tests for extract.fetch_prices() retry, backoff, diagnostics, and redaction."""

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
