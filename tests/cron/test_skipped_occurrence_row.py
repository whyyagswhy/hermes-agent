"""An occurrence skipped as already-running must leave a ledger note (#127723).

The tick advances ``next_run_at`` before dispatch (at-most-once), and the guard
skips with "already running" when a prior run is still in flight. A stuck run
therefore silently consumes later occurrences: ``next_run_at`` moved on and no
row was written. The skip path now books the occurrence as one ``missed`` note —
"one row books every occurrence the scheduler skipped past" — without pretending
a run failed: ``latest_execution`` and the stale-claim sweep ignore ``missed``
notes, and ``completed_occurrence`` honours only completed rows.
"""

from __future__ import annotations

import concurrent.futures
import time
from datetime import UTC, datetime, timedelta

import pytest


def _guard_job():
    return {
        "id": "skip-row-job",
        "name": "skip-row-test",
        "prompt": "test",
        "schedule": "every 5m",
        "enabled": True,
        "next_run_at": "2020-01-01T00:00:00",
        "deliver": "local",
        "_scheduled_instant": "2020-01-01T00:00:00+00:00",
    }


def _submit_skipped(sched, job):
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        return sched._submit_with_guard(job, pool, lambda j: True)
    finally:
        pool.shutdown(wait=False)


def test_skip_writes_missed_occurrence_note(tmp_path, monkeypatch):
    """RED (#127723): the skip path must book the consumed occurrence."""
    import cron.scheduler as sched
    from cron import executions as E
    from cron.occurrences import scheduled_instant

    monkeypatch.setattr(E, "EXECUTIONS_FILE", tmp_path / "executions.db")
    sched._running_job_ids.clear()
    job = _guard_job()
    sched._running_job_ids.add(sched._inflight_key(job["id"]))

    try:
        assert _submit_skipped(sched, job) is None
    finally:
        sched._running_job_ids.discard(sched._inflight_key(job["id"]))

    rows = E.list_executions(job_id=job["id"])
    assert [r["status"] for r in rows] == ["missed"]
    assert rows[0]["scheduled_instant"] == scheduled_instant(job["_scheduled_instant"])
    assert "already running" in str(rows[0]["error"])


def test_manual_fire_skip_books_no_scheduled_occurrence(tmp_path, monkeypatch):
    """A queued Run-now refused by the guard is not a scheduled occurrence."""
    import cron.scheduler as sched
    from cron import executions as E

    monkeypatch.setattr(E, "EXECUTIONS_FILE", tmp_path / "executions.db")
    sched._running_job_ids.clear()
    job = _guard_job()
    job["_scheduled_instant"] = None
    sched._running_job_ids.add(sched._inflight_key(job["id"]))

    try:
        assert _submit_skipped(sched, job) is None
    finally:
        sched._running_job_ids.discard(sched._inflight_key(job["id"]))

    assert E.list_executions(job_id=job["id"]) == []


def test_skip_note_does_not_hide_latest_execution_as_missed(tmp_path, monkeypatch):
    """A missed note is not an attempt: latest_execution must ignore it."""
    from cron import executions as E

    monkeypatch.setattr(E, "EXECUTIONS_FILE", tmp_path / "executions.db")
    record = E.create_execution("job-1", source="test")
    E.finish_execution(record["id"], success=True)
    E.record_missed_occurrences(
        "job-1", count=1, first_instant="2020-01-01T00:00:00", detail="skipped"
    )

    assert [r["status"] for r in E.list_executions(job_id="job-1")] == ["missed", "completed"]
    assert E.latest_execution("job-1")["id"] == record["id"]
    assert E.latest_executions(["job-1"])["job-1"]["id"] == record["id"]


def test_skip_note_failure_never_breaks_tick(monkeypatch):
    """A degraded ledger must not turn a skip into a tick crash."""
    import cron.executions as E
    import cron.scheduler as sched

    sched._running_job_ids.clear()
    job = _guard_job()
    sched._running_job_ids.add(sched._inflight_key(job["id"]))

    def _boom(*_a, **_kw):
        raise OSError("ledger unavailable")

    monkeypatch.setattr(E, "record_missed_occurrences", _boom)

    try:
        assert _submit_skipped(sched, job) is None
    finally:
        sched._running_job_ids.discard(sched._inflight_key(job["id"]))


@pytest.fixture
def cron_env(tmp_path, monkeypatch):
    """Isolated cron env + a recurring no_agent interval job, due NOW."""
    hermes_home = tmp_path / ".hermes"
    hermes_home.mkdir()
    (hermes_home / "cron").mkdir()
    (hermes_home / "cron" / "output").mkdir()
    (hermes_home / "scripts").mkdir()
    monkeypatch.setenv("HERMES_HOME", str(hermes_home))

    import cron.jobs as jobs_mod
    monkeypatch.setattr(jobs_mod, "HERMES_DIR", hermes_home)
    monkeypatch.setattr(jobs_mod, "CRON_DIR", hermes_home / "cron")
    monkeypatch.setattr(jobs_mod, "JOBS_FILE", hermes_home / "cron" / "jobs.json")
    monkeypatch.setattr(jobs_mod, "OUTPUT_DIR", hermes_home / "cron" / "output")

    job = jobs_mod.create_job(
        prompt="probe",
        schedule="every 10m",
        no_agent=True,
        script="probe.py",
    )
    now = datetime.now(UTC)
    jobs_mod.update_job(job["id"], {"next_run_at": (now - timedelta(minutes=1)).isoformat()})

    script = hermes_home / "scripts" / "probe.py"
    script.write_text("print('ok')\n")

    return {"home": hermes_home, "job_id": job["id"]}


def test_real_tick_books_skipped_occurrence(cron_env, monkeypatch):
    """End-to-end #127723: a stuck in-flight run consumes a tick with a ledger note."""
    import cron.executions as E
    import cron.jobs as J
    import cron.scheduler as S
    from cron.occurrences import scheduled_instant

    env = cron_env
    monkeypatch.setattr(E, "EXECUTIONS_FILE", env["home"] / "cron" / "executions.db")
    monkeypatch.setattr(S, "_hermes_home", env["home"])
    S._running_job_ids.clear()
    S._running_since.clear()
    S._running_futures.clear()
    try:
        job_id = env["job_id"]
        stored = J.get_job(job_id)
        assert stored is not None
        slot = stored["next_run_at"]
        S._running_job_ids.add(S._inflight_key(job_id))
        S._running_since[S._inflight_key(job_id)] = time.time()

        assert S.tick(verbose=False, sync=True) == 0

        rows = E.list_executions(job_id=job_id)
        assert [r["status"] for r in rows] == ["missed"]
        assert rows[0]["scheduled_instant"] == scheduled_instant(slot)
        assert "already running" in str(rows[0]["error"])
        assert E.latest_execution(job_id) is None
        # The consumed slot must not later be restored and fired as well.
        assert "pending_slot" not in J.get_job(job_id)
    finally:
        S._running_job_ids.clear()
        S._running_since.clear()
        S._running_futures.clear()


def test_skipped_occurrence_keeps_successful_run_as_latest(cron_env, monkeypatch):
    """A skip after a successful run must not replace its latest_execution."""
    import cron.executions as E
    import cron.jobs as J
    import cron.scheduler as S

    env = cron_env
    monkeypatch.setattr(E, "EXECUTIONS_FILE", env["home"] / "cron" / "executions.db")
    monkeypatch.setattr(S, "_hermes_home", env["home"])
    S._running_job_ids.clear()
    S._running_since.clear()
    S._running_futures.clear()
    try:
        job_id = env["job_id"]
        assert S.tick(verbose=False, sync=True) == 1
        completed = E.latest_execution(job_id)
        assert completed is not None and completed["status"] == "completed"

        J.update_job(job_id, {"next_run_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()})
        S._running_job_ids.add(S._inflight_key(job_id))
        S._running_since[S._inflight_key(job_id)] = time.time()
        assert S.tick(verbose=False, sync=True) == 0

        assert E.latest_execution(job_id)["id"] == completed["id"]
        assert [r["status"] for r in E.list_executions(job_id=job_id)] == ["missed", "completed"]
    finally:
        S._running_job_ids.clear()
        S._running_since.clear()
        S._running_futures.clear()
