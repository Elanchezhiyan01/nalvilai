"""
Schedule Eligibility Gate for the Tamil Nadu Crop Price Transparency Pipeline.

Runs as the first job (`schedule-gate`) in `.github/workflows/etl_and_export.yml`:
- For `workflow_dispatch`: passes through manual inputs without calling the GitHub API.
- For `schedule`: queries the GitHub Actions REST API (using built-in GITHUB_TOKEN
  with `actions: read`) using UTC-aware datetime calculations to enforce:
    * Alignment on or after `SCHEDULE_ANCHOR_UTC` (default `2026-12-24T00:30:00Z`).
    * A genuine minimum of `SCHEDULE_INTERVAL_HOURS` (72 elapsed hours) since the
      `completed_at` timestamp of the previous successful `Load Dry-Run (Rollback Guaranteed)` job.
    * A `SCHEDULE_RETRY_COOLDOWN_HOURS` (6-hour) cooldown after failed scheduled runs.
    * Duplicate and overlapping scheduled-run prevention.
    * Fail-closed behaviour on missing tokens, API failures, pagination truncation,
      or missing/invalid completion timestamps.
    * Forced `load_mode=dry-run` and unique UTC timestamp batch IDs
      (`tamil_nadu_YYYYMMDDTHHMMZ_sched`).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_ANCHOR_UTC = "2026-12-24T00:30:00Z"
DEFAULT_INTERVAL_HOURS = 72
DEFAULT_RETRY_COOLDOWN_HOURS = 6
SCAN_BUFFER_HOURS = 24
DEFAULT_STATE = "Tamil Nadu"
DEFAULT_WORKFLOW_FILE = "etl_and_export.yml"
DRY_RUN_JOB_NAME = "Load Dry-Run (Rollback Guaranteed)"
MAX_RUN_PAGES = 5
PAGE_SIZE = 100
API_TIMEOUT_SECONDS = 20

FAILURE_CONCLUSIONS = frozenset({
    "failure",
    "timed_out",
    "cancelled",
    "startup_failure",
    "action_required",
})

BATCH_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def validate_batch_id(batch_id: str) -> str:
    """Validate batch ID matches repository safety rules (no path traversal or newlines)."""
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id must be a non-empty string.")
    cleaned = batch_id.strip()
    if (
        "\n" in cleaned
        or "\r" in cleaned
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or not BATCH_ID_RE.match(cleaned)
    ):
        raise ValueError(
            f"Unsafe batch_id '{batch_id}': only [A-Za-z0-9_-] allowed (no path traversal)."
        )
    return cleaned


def _reject_control_chars(value: str, field_name: str) -> str:
    cleaned = (value or "").strip()
    if "\n" in cleaned or "\r" in cleaned:
        raise ValueError(f"Field '{field_name}' must not contain newline characters.")
    return cleaned


def parse_iso_utc(timestamp: Any, *, field_name: str = "timestamp") -> datetime:
    """Parse an ISO-8601 timestamp with explicit timezone and convert to UTC-aware datetime."""
    if not isinstance(timestamp, str) or not timestamp.strip():
        raise ValueError(f"Missing or empty {field_name}: {timestamp!r}")
    normalized = timestamp.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {timestamp!r}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Timezone-naive {field_name} is not permitted: {timestamp!r}")
    return dt.astimezone(timezone.utc)


def _require_aware_utc(dt: datetime, field_name: str) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware.")
    return dt.astimezone(timezone.utc)


def build_scheduled_batch_id(run_time_utc: datetime, state: str = DEFAULT_STATE) -> str:
    """Build unique UTC timestamp-based batch ID: `<state>_YYYYMMDDTHHMMZ_sched`."""
    ts_utc = _require_aware_utc(run_time_utc, "run_time_utc")
    slug = re.sub(r"[^a-z0-9]+", "_", state.strip().lower()).strip("_")
    if not slug:
        raise ValueError(f"Cannot build batch ID slug from blank state: {state!r}")
    batch_id = f"{slug}_{ts_utc.strftime('%Y%m%dT%H%MZ')}_sched"
    return validate_batch_id(batch_id)


def _github_get_json(url: str, token: str, timeout: int = API_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Perform an authenticated GET request to the GitHub REST API without exposing token."""
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "crop-pipeline-schedule-gate",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                raise RuntimeError(f"GitHub API returned HTTP {status} for {url}")
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API HTTP {exc.code} while querying workflow state.") from None
    except urllib.error.URLError as exc:
        safe_reason = str(exc.reason).replace(token, "<REDACTED>") if token else str(exc.reason)
        raise RuntimeError(f"GitHub API request failed: {safe_reason}") from None

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"GitHub API returned invalid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise RuntimeError("GitHub API returned unexpected non-object JSON payload.")
    return payload


def _inspect_run_outcome(
    run_payload: dict[str, Any],
    jobs_payload: dict[str, Any],
    dry_run_job_name: str = DRY_RUN_JOB_NAME,
) -> tuple[str, datetime | None]:
    """
    Inspect a completed scheduled run's jobs payload and return `(outcome, completed_at_utc)`.

    Outcomes:
    - `("success", completed_at_utc)`: `dry_run_job_name` succeeded. Fails closed if
      status is not completed or `completed_at` is missing/invalid.
    - `("failure", completed_at_utc)`: `dry_run_job_name` or an earlier job failed.
    - `("skipped", None)`: run was cleanly skipped by `schedule-gate`.
    """
    jobs = jobs_payload.get("jobs")
    if not isinstance(jobs, list):
        raise RuntimeError("GitHub API jobs payload missing 'jobs' list.")

    latest_failure_at: datetime | None = None
    run_id = run_payload.get("id")

    for job in jobs:
        if not isinstance(job, dict):
            continue
        name = job.get("name")
        conclusion = (job.get("conclusion") or "").strip().lower()
        status = (job.get("status") or "").strip().lower()

        if name == dry_run_job_name and conclusion == "success":
            if status != "completed":
                raise RuntimeError(
                    f"ABORT: Succeeded dry-run job in run {run_id} has missing or non-completed status '{status}'."
                )
            try:
                completed_at = parse_iso_utc(job.get("completed_at"), field_name="completed_at")
            except ValueError as exc:
                raise RuntimeError(
                    f"ABORT: Succeeded dry-run job in run {run_id} has missing/invalid completed_at: {exc}"
                ) from exc
            return "success", completed_at

        if conclusion in FAILURE_CONCLUSIONS:
            try:
                failed_at = parse_iso_utc(job.get("completed_at"), field_name="completed_at")
            except ValueError as exc:
                raise RuntimeError(
                    f"ABORT: Failed job '{name}' in run {run_id} has missing/invalid completed_at: {exc}"
                ) from exc
            if latest_failure_at is None or failed_at > latest_failure_at:
                latest_failure_at = failed_at

    if latest_failure_at is not None:
        return "failure", latest_failure_at

    # Fallback if the workflow itself recorded a failure conclusion with no matching failed job.
    run_conclusion = (run_payload.get("conclusion") or "").strip().lower()
    if run_conclusion in FAILURE_CONCLUSIONS:
        fallback_ts = run_payload.get("updated_at") or run_payload.get("created_at")
        try:
            failed_at = parse_iso_utc(fallback_ts, field_name="updated_at/created_at")
        except ValueError as exc:
            raise RuntimeError(
                f"ABORT: Failed scheduled run {run_id} has missing/invalid completion timestamp: {exc}"
            ) from exc
        return "failure", failed_at

    return "skipped", None


def evaluate_schedule_eligibility(
    *,
    now_utc: datetime,
    anchor_utc: datetime,
    interval_hours: int = DEFAULT_INTERVAL_HOURS,
    retry_cooldown_hours: int = DEFAULT_RETRY_COOLDOWN_HOURS,
    current_run_id: int,
    list_runs_fn: Callable[[int], dict[str, Any]],
    list_jobs_fn: Callable[[int], dict[str, Any]],
    state: str = DEFAULT_STATE,
    dry_run_job_name: str = DRY_RUN_JOB_NAME,
    max_pages: int = MAX_RUN_PAGES,
    scan_buffer_hours: int = SCAN_BUFFER_HOURS,
) -> dict[str, Any]:
    """
    Evaluate whether a scheduled run is eligible using genuine elapsed UTC hours.

    Eligibility rules:
    1. `now_utc < anchor_utc`: skip (before approved UTC anchor timestamp).
    2. Any *other* `schedule` run with `status != "completed"`: skip (overlap/duplicate guard).
    3. Any *other* completed `schedule` run whose `created_at >= now_utc - (interval_hours + scan_buffer_hours)`
       is inspected via `/jobs`:
       - If any `Load Dry-Run (Rollback Guaranteed)` job succeeded and
         `(now_utc - completed_at) < interval_hours`: skip.
       - If any scheduled run failed and
         `(now_utc - failed_completed_at) < retry_cooldown_hours`: skip.
    4. Fail closed if `max_pages` is exhausted before passing `cutoff_utc`, or if a
       succeeded/failed job is missing a valid timezone-aware `completed_at`.
    5. Otherwise: eligible with `load_mode="dry-run"` and unique UTC timestamp batch ID.
    """
    if interval_hours < 1:
        raise ValueError(f"interval_hours must be >= 1 (got {interval_hours}).")
    if retry_cooldown_hours < 0:
        raise ValueError(f"retry_cooldown_hours must be >= 0 (got {retry_cooldown_hours}).")
    if scan_buffer_hours < 0:
        raise ValueError(f"scan_buffer_hours must be >= 0 (got {scan_buffer_hours}).")

    now_utc = _require_aware_utc(now_utc, "now_utc")
    anchor_utc = _require_aware_utc(anchor_utc, "anchor_utc")
    state_clean = _reject_control_chars(state, "state") or DEFAULT_STATE

    if now_utc < anchor_utc:
        return {
            "should_run": False,
            "is_scheduled": True,
            "batch_id": "",
            "state": state_clean,
            "load_mode": "dry-run",
            "reason": (
                f"before_anchor_utc (now_utc={now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')} "
                f"< anchor_utc={anchor_utc.strftime('%Y-%m-%dT%H:%M:%SZ')})"
            ),
            "last_success_completed_utc": None,
            "last_failure_completed_utc": None,
        }

    cutoff_utc = now_utc - timedelta(hours=interval_hours + scan_buffer_hours)
    latest_success_at: datetime | None = None
    latest_success_run_id: int | None = None
    latest_failure_at: datetime | None = None
    latest_failure_run_id: int | None = None
    reached_older_than_cutoff = False
    exhausted_history = False

    for page in range(1, max_pages + 1):
        payload = list_runs_fn(page)
        runs = payload.get("workflow_runs")
        if not isinstance(runs, list):
            raise RuntimeError("GitHub API workflow runs payload missing 'workflow_runs' list.")

        if not runs:
            exhausted_history = True
            break

        for run in runs:
            if not isinstance(run, dict):
                continue
            if run.get("event") != "schedule":
                continue

            raw_id = run.get("id")
            if raw_id is None:
                raise RuntimeError("GitHub API workflow run missing 'id'.")
            run_id = int(raw_id)
            if run_id == current_run_id:
                continue

            status = (run.get("status") or "").strip().lower()
            if status != "completed":
                return {
                    "should_run": False,
                    "is_scheduled": True,
                    "batch_id": "",
                    "state": state_clean,
                    "load_mode": "dry-run",
                    "reason": f"overlapping_active_scheduled_run (run_id={run_id}, status={status or 'unknown'})",
                    "last_success_completed_utc": None,
                    "last_failure_completed_utc": None,
                }

            run_created_utc = parse_iso_utc(run.get("created_at"), field_name="created_at")
            if run_created_utc < cutoff_utc:
                reached_older_than_cutoff = True
                continue

            jobs_payload = list_jobs_fn(run_id)
            outcome, completed_at = _inspect_run_outcome(
                run,
                jobs_payload,
                dry_run_job_name=dry_run_job_name,
            )
            if outcome == "success" and completed_at is not None:
                if latest_success_at is None or completed_at > latest_success_at:
                    latest_success_at = completed_at
                    latest_success_run_id = run_id
            elif outcome == "failure" and completed_at is not None:
                if latest_failure_at is None or completed_at > latest_failure_at:
                    latest_failure_at = completed_at
                    latest_failure_run_id = run_id

        if len(runs) < PAGE_SIZE:
            exhausted_history = True
            break
        if reached_older_than_cutoff:
            break

    if not reached_older_than_cutoff and not exhausted_history:
        raise RuntimeError(
            f"ABORT: Scheduled run history scan reached max_pages={max_pages} "
            f"without passing cutoff_utc={cutoff_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}. Failing closed."
        )

    min_interval = timedelta(hours=interval_hours)
    if latest_success_at is not None:
        elapsed = now_utc - latest_success_at
        if elapsed < min_interval:
            next_eligible_utc = latest_success_at + min_interval
            elapsed_hours = elapsed.total_seconds() / 3600.0
            return {
                "should_run": False,
                "is_scheduled": True,
                "batch_id": "",
                "state": state_clean,
                "load_mode": "dry-run",
                "reason": (
                    f"interval_not_elapsed (last_success_run_id={latest_success_run_id}, "
                    f"last_completed_utc={latest_success_at.strftime('%Y-%m-%dT%H:%M:%SZ')}, "
                    f"elapsed_hours={elapsed_hours:.2f}, required_hours={interval_hours}, "
                    f"next_eligible_utc={next_eligible_utc.strftime('%Y-%m-%dT%H:%M:%SZ')})"
                ),
                "last_success_completed_utc": latest_success_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "last_failure_completed_utc": (
                    latest_failure_at.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_failure_at else None
                ),
            }

    if (
        retry_cooldown_hours > 0
        and latest_failure_at is not None
        and (latest_success_at is None or latest_failure_at > latest_success_at)
    ):
        failure_elapsed = now_utc - latest_failure_at
        cooldown = timedelta(hours=retry_cooldown_hours)
        if failure_elapsed < cooldown:
            next_retry_utc = latest_failure_at + cooldown
            failed_hours = failure_elapsed.total_seconds() / 3600.0
            return {
                "should_run": False,
                "is_scheduled": True,
                "batch_id": "",
                "state": state_clean,
                "load_mode": "dry-run",
                "reason": (
                    f"retry_cooldown_active (last_failure_run_id={latest_failure_run_id}, "
                    f"last_failed_utc={latest_failure_at.strftime('%Y-%m-%dT%H:%M:%SZ')}, "
                    f"elapsed_hours={failed_hours:.2f}, cooldown_hours={retry_cooldown_hours}, "
                    f"next_retry_utc={next_retry_utc.strftime('%Y-%m-%dT%H:%M:%SZ')})"
                ),
                "last_success_completed_utc": (
                    latest_success_at.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_success_at else None
                ),
                "last_failure_completed_utc": latest_failure_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }

    batch_id = build_scheduled_batch_id(now_utc, state=state_clean)
    return {
        "should_run": True,
        "is_scheduled": True,
        "batch_id": batch_id,
        "state": state_clean,
        "load_mode": "dry-run",
        "reason": (
            f"eligible (now_utc={now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}, "
            f"anchor_utc={anchor_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}, "
            f"interval_hours={interval_hours})"
        ),
        "last_success_completed_utc": (
            latest_success_at.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_success_at else None
        ),
        "last_failure_completed_utc": (
            latest_failure_at.strftime("%Y-%m-%dT%H:%M:%SZ") if latest_failure_at else None
        ),
    }


def evaluate_manual_dispatch(
    *,
    batch_id: str,
    state: str,
    load_mode: str,
) -> dict[str, Any]:
    """Validate and pass through manual `workflow_dispatch` inputs."""
    cleaned_batch_id = validate_batch_id(batch_id)
    cleaned_state = _reject_control_chars(state, "state")
    if not cleaned_state:
        raise ValueError("Manual 'state' input must not be empty.")
    cleaned_mode = _reject_control_chars(load_mode, "load_mode")
    if cleaned_mode not in ("dry-run", "commit"):
        raise ValueError(f"Invalid manual load_mode '{cleaned_mode}'.")

    return {
        "should_run": True,
        "is_scheduled": False,
        "batch_id": cleaned_batch_id,
        "state": cleaned_state,
        "load_mode": cleaned_mode,
        "reason": "manual_workflow_dispatch",
        "last_success_completed_utc": None,
        "last_failure_completed_utc": None,
    }


def write_github_outputs(outputs: dict[str, Any], output_path: str | None) -> None:
    """Write validated single-line key=value pairs to GITHUB_OUTPUT when configured."""
    if not output_path:
        return
    lines = []
    for key in ("should_run", "is_scheduled", "batch_id", "state", "load_mode", "reason"):
        raw = outputs.get(key, "")
        if isinstance(raw, bool):
            val = "true" if raw else "false"
        else:
            val = _reject_control_chars(str(raw), key)
        lines.append(f"{key}={val}")
    with open(output_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    event_name = (os.environ.get("GITHUB_EVENT_NAME") or "").strip()
    output_path = os.environ.get("GITHUB_OUTPUT")

    if event_name == "workflow_dispatch":
        result = evaluate_manual_dispatch(
            batch_id=os.environ.get("INPUT_BATCH_ID", ""),
            state=os.environ.get("INPUT_STATE", DEFAULT_STATE),
            load_mode=os.environ.get("INPUT_LOAD_MODE", "dry-run"),
        )
    elif event_name == "schedule":
        token = (os.environ.get("GITHUB_TOKEN") or "").strip()
        if not token:
            raise SystemExit("SECURITY ABORT: GITHUB_TOKEN is required for schedule eligibility check.")
        repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
        if not repo or "/" not in repo:
            raise SystemExit(f"ABORT: Invalid GITHUB_REPOSITORY value: {repo!r}")
        raw_run_id = (os.environ.get("GITHUB_RUN_ID") or "").strip()
        if not raw_run_id.isdigit():
            raise SystemExit(f"ABORT: Invalid GITHUB_RUN_ID value: {raw_run_id!r}")

        api_base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        workflow_file = (os.environ.get("WORKFLOW_FILE") or DEFAULT_WORKFLOW_FILE).strip()
        anchor_str = (os.environ.get("SCHEDULE_ANCHOR_UTC") or DEFAULT_ANCHOR_UTC).strip()
        interval_str = (os.environ.get("SCHEDULE_INTERVAL_HOURS") or str(DEFAULT_INTERVAL_HOURS)).strip()
        cooldown_str = (
            os.environ.get("SCHEDULE_RETRY_COOLDOWN_HOURS") or str(DEFAULT_RETRY_COOLDOWN_HOURS)
        ).strip()
        state = (os.environ.get("SCHEDULE_STATE") or DEFAULT_STATE).strip()

        anchor_utc = parse_iso_utc(anchor_str, field_name="SCHEDULE_ANCHOR_UTC")
        interval_hours = int(interval_str)
        retry_cooldown_hours = int(cooldown_str)
        current_run_id = int(raw_run_id)
        now_utc = datetime.now(timezone.utc)

        encoded_wf = urllib.parse.quote(workflow_file, safe="")

        def list_runs_fn(page: int) -> dict[str, Any]:
            url = (
                f"{api_base}/repos/{repo}/actions/workflows/{encoded_wf}/runs"
                f"?event=schedule&per_page={PAGE_SIZE}&page={page}"
            )
            return _github_get_json(url, token)

        def list_jobs_fn(run_id: int) -> dict[str, Any]:
            url = f"{api_base}/repos/{repo}/actions/runs/{run_id}/jobs?per_page={PAGE_SIZE}"
            return _github_get_json(url, token)

        result = evaluate_schedule_eligibility(
            now_utc=now_utc,
            anchor_utc=anchor_utc,
            interval_hours=interval_hours,
            retry_cooldown_hours=retry_cooldown_hours,
            current_run_id=current_run_id,
            list_runs_fn=list_runs_fn,
            list_jobs_fn=list_jobs_fn,
            state=state,
        )
    else:
        raise SystemExit(f"ABORT: Unsupported GITHUB_EVENT_NAME '{event_name}'.")

    write_github_outputs(result, output_path)
    print(
        f"Schedule gate result: event={event_name} should_run={result['should_run']} "
        f"batch_id={result['batch_id'] or '<none>'} state={result['state']} "
        f"load_mode={result['load_mode']} reason={result['reason']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
