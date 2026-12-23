"""CI-safe tests for UTC elapsed-time schedule_gate.py and workflow safety invariants."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

import pytest

import schedule_gate as sg

WORKFLOW_PATH = Path(".github/workflows/etl_and_export.yml")
ANCHOR_UTC = datetime(2026, 12, 24, 0, 30, 0, tzinfo=timezone.utc)  # 2026-12-24 06:00 IST


def _make_run(
    run_id: int,
    created_at: str,
    *,
    event: str = "schedule",
    status: str = "completed",
    conclusion: str = "success",
    updated_at: str | None = None,
) -> dict:
    payload = {
        "id": run_id,
        "event": event,
        "status": status,
        "conclusion": conclusion,
        "created_at": created_at,
    }
    if updated_at is not None:
        payload["updated_at"] = updated_at
    return payload


def _make_jobs(*jobs: tuple[str, str, str | None, str]) -> dict:
    """Build `/jobs` payload from tuples `(name, conclusion, completed_at, status)`."""
    return {
        "jobs": [
            {
                "name": name,
                "status": status,
                "conclusion": conclusion,
                "completed_at": completed_at,
            }
            for name, conclusion, completed_at, status in jobs
        ]
    }


def _dry_run_job(conclusion: str, completed_at: str | None, status: str = "completed") -> tuple[str, str, str | None, str]:
    return (sg.DRY_RUN_JOB_NAME, conclusion, completed_at, status)


def test_before_anchor_utc_is_skipped():
    now_utc = datetime(2026, 12, 24, 0, 29, 59, tzinfo=timezone.utc)
    result = sg.evaluate_schedule_eligibility(
        now_utc=now_utc,
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=100,
        list_runs_fn=lambda page: pytest.fail("Should not query runs before anchor_utc"),
        list_jobs_fn=lambda run_id: pytest.fail("Should not query jobs before anchor_utc"),
    )
    assert result["should_run"] is False
    assert result["load_mode"] == "dry-run"
    assert "before_anchor_utc" in result["reason"]


def test_first_run_on_anchor_utc_is_eligible():
    result = sg.evaluate_schedule_eligibility(
        now_utc=ANCHOR_UTC,
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=101,
        list_runs_fn=lambda page: {"workflow_runs": []},
        list_jobs_fn=lambda run_id: {"jobs": []},
    )
    assert result["should_run"] is True
    assert result["is_scheduled"] is True
    assert result["load_mode"] == "dry-run"
    assert result["state"] == "Tamil Nadu"
    assert result["batch_id"] == "tamil_nadu_20261224T0030Z_sched"


def test_68_hour_interval_is_skipped():
    # Previous dry-run completed Dec 24, 10:00 AM IST (04:30 UTC)
    # Next check Dec 27, 06:00 AM IST (00:30 UTC) -> only 68h elapsed
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]
    jobs_map = {100: _make_jobs(_dry_run_job("success", "2026-12-24T04:30:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is False
    assert "interval_not_elapsed" in result["reason"]
    assert "elapsed_hours=68.00" in result["reason"]
    assert "next_eligible_utc=2026-12-27T04:30:00Z" in result["reason"]


def test_71h_40m_interval_is_skipped():
    # Previous completed Dec 24 00:50 UTC (06:20 IST)
    # Check Dec 27 00:30 UTC (06:00 IST) -> 71h 40m elapsed -> SKIP
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]
    jobs_map = {100: _make_jobs(_dry_run_job("success", "2026-12-24T00:50:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is False
    assert "interval_not_elapsed" in result["reason"]


def test_72_hours_exactly_runs():
    runs = [_make_run(100, "2026-12-24T00:00:00Z")]
    jobs_map = {100: _make_jobs(_dry_run_job("success", "2026-12-24T00:30:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is True
    assert result["load_mode"] == "dry-run"
    assert result["batch_id"] == "tamil_nadu_20261227T0030Z_sched"


def test_72h_40m_interval_runs():
    # Previous completed Dec 24 00:50 UTC; check Dec 27 01:30 UTC -> 72h 40m elapsed -> RUN
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]
    jobs_map = {100: _make_jobs(_dry_run_job("success", "2026-12-24T00:50:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 27, 1, 30, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is True
    assert result["batch_id"] == "tamil_nadu_20261227T0130Z_sched"


@pytest.mark.parametrize("bad_completed_at", [None, "", "   ", "not-a-timestamp", "2026-12-24T00:30:00"])
def test_missing_or_invalid_completed_at_fails_closed(bad_completed_at):
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]
    jobs_map = {100: _make_jobs(_dry_run_job("success", bad_completed_at))}
    with pytest.raises(RuntimeError, match="missing/invalid completed_at"):
        sg.evaluate_schedule_eligibility(
            now_utc=datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc),
            anchor_utc=ANCHOR_UTC,
            interval_hours=72,
            retry_cooldown_hours=6,
            current_run_id=200,
            list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
            list_jobs_fn=lambda run_id: jobs_map[run_id],
        )


def test_delayed_workflow_completion_before_cutoff_is_still_detected():
    # Created 75 hours ago (before 72h threshold), completed 70 hours ago (inside 72h window)
    now_utc = datetime(2026, 12, 27, 3, 30, 0, tzinfo=timezone.utc)
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]  # 75h ago
    jobs_map = {100: _make_jobs(_dry_run_job("success", "2026-12-24T05:30:00Z"))}  # 70h ago
    result = sg.evaluate_schedule_eligibility(
        now_utc=now_utc,
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is False
    assert "interval_not_elapsed" in result["reason"]
    assert "elapsed_hours=70.00" in result["reason"]


@pytest.mark.parametrize(
    ("check_time", "expected_should_run"),
    [
        # 3h after failure -> SKIP
        (datetime(2026, 12, 24, 4, 0, 0, tzinfo=timezone.utc), False),
        # 5h 59m 59s after failure -> SKIP
        (datetime(2026, 12, 24, 6, 59, 59, tzinfo=timezone.utc), False),
        # 6h 00m 00s after failure -> RUN
        (datetime(2026, 12, 24, 7, 0, 0, tzinfo=timezone.utc), True),
    ],
)
def test_failed_dry_run_6_hour_cooldown(check_time, expected_should_run):
    runs = [_make_run(100, "2026-12-24T00:30:00Z", conclusion="failure")]
    jobs_map = {100: _make_jobs(_dry_run_job("failure", "2026-12-24T01:00:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=check_time,
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is expected_should_run
    if not expected_should_run:
        assert "retry_cooldown_active" in result["reason"]


def test_earlier_job_failure_triggers_6_hour_cooldown():
    runs = [_make_run(100, "2026-12-24T00:30:00Z", conclusion="failure")]
    jobs_map = {
        100: _make_jobs(
            ("Extract, Transform & Validate Batch", "failure", "2026-12-24T00:45:00Z", "completed"),
            _dry_run_job("skipped", "2026-12-24T00:45:00Z"),
        )
    }
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 24, 3, 30, 0, tzinfo=timezone.utc),  # 2h 45m later
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is False
    assert "retry_cooldown_active" in result["reason"]


def test_older_failure_does_not_override_newer_success_when_cooldown_exceeds_interval():
    # Misconfiguration case: retry_cooldown_hours (6) > interval_hours (2)
    # Run 100 failed at 01:00Z, Run 101 succeeded later at 02:00Z.
    # At 04:00Z (2h after success, only 3h after older failure), older failure must NOT block.
    runs = [
        _make_run(101, "2026-12-24T01:30:00Z", conclusion="success"),
        _make_run(100, "2026-12-24T00:30:00Z", conclusion="failure"),
    ]
    jobs_map = {
        101: _make_jobs(_dry_run_job("success", "2026-12-24T02:00:00Z")),
        100: _make_jobs(_dry_run_job("failure", "2026-12-24T01:00:00Z")),
    }
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 24, 4, 0, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=2,
        retry_cooldown_hours=6,
        current_run_id=200,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is True
    assert result["batch_id"] == "tamil_nadu_20261224T0400Z_sched"


@pytest.mark.parametrize("bad_status", [None, "", "   ", "in_progress"])
def test_missing_empty_or_non_completed_status_on_succeeded_dry_run_fails_closed(bad_status):
    job = {
        "name": sg.DRY_RUN_JOB_NAME,
        "conclusion": "success",
        "completed_at": "2026-12-24T00:30:00Z",
    }
    if bad_status is not None:
        job["status"] = bad_status
    runs = [_make_run(100, "2026-12-24T00:30:00Z")]
    jobs_map = {100: {"jobs": [job]}}
    with pytest.raises(RuntimeError, match="missing or non-completed status"):
        sg.evaluate_schedule_eligibility(
            now_utc=datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc),
            anchor_utc=ANCHOR_UTC,
            interval_hours=72,
            retry_cooldown_hours=6,
            current_run_id=200,
            list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
            list_jobs_fn=lambda run_id: jobs_map[run_id],
        )


def test_duplicate_scheduled_run_is_blocked():
    # Succeeded 1 hour earlier -> duplicate run blocked
    runs = [_make_run(101, "2026-12-24T00:30:00Z")]
    jobs_map = {101: _make_jobs(_dry_run_job("success", "2026-12-24T01:00:00Z"))}
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 24, 2, 0, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=102,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: jobs_map[run_id],
    )
    assert result["should_run"] is False
    assert "interval_not_elapsed" in result["reason"]


def test_overlapping_active_scheduled_run_is_blocked():
    runs = [_make_run(150, "2026-12-27T00:30:00Z", status="in_progress", conclusion=None)]
    result = sg.evaluate_schedule_eligibility(
        now_utc=datetime(2026, 12, 27, 0, 35, 0, tzinfo=timezone.utc),
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=151,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: pytest.fail("Active run should block before querying jobs"),
    )
    assert result["should_run"] is False
    assert "overlapping_active_scheduled_run" in result["reason"]


def test_manual_runs_remain_independent_of_schedule():
    runs = [_make_run(99, "2026-12-23T20:00:00Z", event="workflow_dispatch")]
    result = sg.evaluate_schedule_eligibility(
        now_utc=ANCHOR_UTC,
        anchor_utc=ANCHOR_UTC,
        interval_hours=72,
        retry_cooldown_hours=6,
        current_run_id=101,
        list_runs_fn=lambda page: {"workflow_runs": runs if page == 1 else []},
        list_jobs_fn=lambda run_id: pytest.fail("Manual runs must be ignored"),
    )
    assert result["should_run"] is True
    assert result["batch_id"] == "tamil_nadu_20261224T0030Z_sched"

    manual = sg.evaluate_manual_dispatch(
        batch_id="tamil_nadu_20261225_manual_01",
        state="Tamil Nadu",
        load_mode="commit",
    )
    assert manual["should_run"] is True
    assert manual["is_scheduled"] is False
    assert manual["load_mode"] == "commit"

    with pytest.raises(ValueError, match="Unsafe batch_id"):
        sg.evaluate_manual_dispatch(batch_id="../bad", state="Tamil Nadu", load_mode="dry-run")

    with pytest.raises(ValueError, match="Invalid manual load_mode"):
        sg.evaluate_manual_dispatch(batch_id="valid_01", state="Tamil Nadu", load_mode="invalid")


def test_unique_utc_timestamp_batch_ids():
    b1 = sg.build_scheduled_batch_id(datetime(2026, 12, 24, 0, 30, tzinfo=timezone.utc))
    b2 = sg.build_scheduled_batch_id(datetime(2026, 12, 24, 6, 30, tzinfo=timezone.utc))
    assert b1 == "tamil_nadu_20261224T0030Z_sched"
    assert b2 == "tamil_nadu_20261224T0630Z_sched"
    assert b1 != b2
    assert sg.BATCH_ID_RE.match(b1)
    assert sg.BATCH_ID_RE.match(b2)

    with pytest.raises(ValueError, match="timezone-aware"):
        sg.build_scheduled_batch_id(datetime(2026, 12, 24, 0, 30))


def test_pagination_cap_fails_closed():
    now_utc = datetime(2026, 12, 27, 0, 30, 0, tzinfo=timezone.utc)
    full_page = [_make_run(1000 + i, "2026-12-27T00:01:00Z") for i in range(sg.PAGE_SIZE)]
    with pytest.raises(RuntimeError, match="Failing closed"):
        sg.evaluate_schedule_eligibility(
            now_utc=now_utc,
            anchor_utc=ANCHOR_UTC,
            interval_hours=72,
            retry_cooldown_hours=6,
            current_run_id=9999,
            list_runs_fn=lambda page: {"workflow_runs": full_page},
            list_jobs_fn=lambda run_id: _make_jobs(_dry_run_job("skipped", None)),
            max_pages=2,
        )


def test_write_github_outputs_rejects_newlines(tmp_path):
    out_file = tmp_path / "github_output.txt"
    with pytest.raises(ValueError, match="newline"):
        sg.write_github_outputs(
            {
                "should_run": True,
                "is_scheduled": True,
                "batch_id": "ok_01\nevil=true",
                "state": "Tamil Nadu",
                "load_mode": "dry-run",
                "reason": "test",
            },
            str(out_file),
        )


def test_workflow_schedule_and_production_safety_invariants():
    text = WORKFLOW_PATH.read_text(encoding="utf-8")

    # 3-hour cron + workflow_dispatch preserved + UTC elapsed-time variables
    assert '- cron: "30 */3 * * *"' in text
    assert "workflow_dispatch:" in text
    assert 'SCHEDULE_ANCHOR_UTC: "2026-12-24T00:30:00Z"' in text
    assert 'SCHEDULE_INTERVAL_HOURS: "72"' in text
    assert 'SCHEDULE_RETRY_COOLDOWN_HOURS: "6"' in text
    assert "SCHEDULE_ANCHOR_DATE" not in text
    assert "SCHEDULE_INTERVAL_DAYS" not in text
    assert "cancel-in-progress: false" in text

    # Dry-run job name matches schedule_gate constant
    match = re.search(r"load-dry-run:\s*\n\s*name:\s*(.+)", text)
    assert match is not None
    assert match.group(1).strip() == sg.DRY_RUN_JOB_NAME

    # Extract job blocks to check permissions, conditions, and secret isolation
    jobs_section = text.split("\njobs:\n", 1)[1]
    blocks = re.split(r"\n  (?=[a-z0-9-]+:\n)", "\n" + jobs_section)
    job_map = {}
    for blk in blocks:
        blk = blk.lstrip("\n")
        if ":" in blk:
            name = blk.split(":", 1)[0].strip()
            job_map[name] = blk

    assert {
        "schedule-gate",
        "validate-and-test",
        "extract-and-transform",
        "load-dry-run",
        "load-production",
        "export-public-json",
    } <= set(job_map)

    # schedule-gate has actions: read and zero repository secrets
    gate = job_map["schedule-gate"]
    assert "actions: read" in gate
    assert "secrets." not in gate

    # Downstream jobs wait for schedule-gate and have no actions: read
    assert "needs: schedule-gate" in job_map["validate-and-test"]
    assert "needs.schedule-gate.outputs.should_run == 'true'" in job_map["validate-and-test"]
    for jname in (
        "validate-and-test",
        "extract-and-transform",
        "load-dry-run",
        "load-production",
        "export-public-json",
    ):
        assert "actions: read" not in job_map[jname]

    # load-dry-run never passes --commit to load.py
    dry_run_block = job_map["load-dry-run"]
    for line in dry_run_block.splitlines():
        stripped = line.strip()
        if stripped.startswith(("name:", "- name:", "#")):
            continue
        assert "--commit" not in stripped, f"Unexpected --commit in load-dry-run: {line!r}"

    # load-production strictly requires workflow_dispatch + commit + COMMIT_PRODUCTION + production-load env
    prod = job_map["load-production"]
    assert "github.event_name == 'workflow_dispatch'" in prod
    assert "inputs.load_mode == 'commit'" in prod
    assert "inputs.confirm_production_commit == 'COMMIT_PRODUCTION'" in prod
    assert "environment: production-load" in prod
    assert 'if [ "${EVENT_NAME}" != "workflow_dispatch" ]; then' in prod

    # export-public-json strictly requires workflow_dispatch
    exp = job_map["export-public-json"]
    assert "github.event_name == 'workflow_dispatch'" in exp

    # Scheduled runs are blocked from non-dry-run mode in validate-and-test
    assert "Scheduled runs are strictly limited to load_mode='dry-run'" in job_map["validate-and-test"]

    # No GitHub Pages deployment introduced
    assert "deploy-pages" not in text
    assert "pages: write" not in text
