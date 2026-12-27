"""A host suspend is not worker silence.

A laptop that sleeps mid-run freezes the workers with it. The wall clock keeps moving, so the
first dispatcher tick after wake used to reclaim live workers and charge the breaker, and a
worker's budget from its owner ran out during the sleep. The awake clock stops while the host
sleeps, so the dispatcher pauses the liveness clocks by the time the machine was suspended.
"""

import subprocess
import sys
import time

import pytest

from agent import sleep_clock
from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_connect as kbc
from hermes_cli import kanban_db_dispatch as kbd

_SLEEP_SECONDS = 6 * 3600
_STALE_TIMEOUT_SECONDS = 4 * 3600


@pytest.fixture
def board(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_KANBAN_CRASH_GRACE_SECONDS", "0")
    conn = kbc.connect(tmp_path / "kanban.db")
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def live_worker():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)


def _claim_running(conn, pid: int, now: float) -> str:
    tid = kb.create_task(conn, title="long job", assignee="worker")
    kb.claim_task(conn, tid)
    kbd._set_worker_pid(conn, tid, pid)
    with kb.write_txn(conn):
        conn.execute(
            "UPDATE tasks SET started_at = ?, last_heartbeat_at = ?, claim_expires = ? WHERE id = ?",
            (int(now) - 600, int(now), int(now) + 900, tid),
        )
        conn.execute(
            "UPDATE task_runs SET started_at = ?, claim_expires = ? "
            "WHERE id = (SELECT current_run_id FROM tasks WHERE id = ?)",
            (int(now) - 600, int(now) + 900, tid),
        )
    return tid


def test_dispatch_tick_after_host_sleep_keeps_a_live_worker(monkeypatch, board, live_worker):
    wall = [1_800_000_000.0]
    awake = [500.0]
    monkeypatch.setattr(time, "time", lambda: wall[0])
    monkeypatch.setattr(sleep_clock, "awake_seconds", lambda: awake[0])

    conn = board
    tid = _claim_running(conn, live_worker.pid, wall[0])

    before = kbd.dispatch_once(
        conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS,
    )
    assert before.reclaimed == 0
    assert kb.get_task(conn, tid).status == "running"

    # The host sleeps 6 h: wall time moves, awake time does not.
    wall[0] += _SLEEP_SECONDS
    awake[0] += 60

    after = kbd.dispatch_once(
        conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS,
    )

    assert kb.get_task(conn, tid).status == "running"
    assert after.reclaimed == 0
    assert after.stale == []
    assert after.crashed == []
    assert live_worker.poll() is None


def test_a_heartbeat_written_after_wake_is_not_shifted(monkeypatch, board, live_worker):
    wall = [1_800_000_000.0]
    awake = [500.0]
    monkeypatch.setattr(time, "time", lambda: wall[0])
    monkeypatch.setattr(sleep_clock, "awake_seconds", lambda: awake[0])

    conn = board
    tid = _claim_running(conn, live_worker.pid, wall[0])
    kbd.dispatch_once(conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS)

    # The host sleeps 6 h; the worker writes a heartbeat right after wake, before the first tick.
    wall[0] += _SLEEP_SECONDS
    awake[0] += 60
    woke_hb = int(wall[0])
    with kb.write_txn(conn):
        conn.execute("UPDATE tasks SET last_heartbeat_at = ? WHERE id = ?", (woke_hb, tid))
    kbd.dispatch_once(conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS)
    row = conn.execute(
        "SELECT last_heartbeat_at FROM tasks WHERE id = ?", (tid,),
    ).fetchone()
    assert row["last_heartbeat_at"] == woke_hb

    # With no further heartbeat, the worker is genuinely stale after 2 h and is reclaimed.
    wall[0] += 7200
    awake[0] += 7200
    after = kbd.dispatch_once(
        conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS,
    )
    assert kb.get_task(conn, tid).status != "running"
    assert after.reclaimed == 1


def test_a_stale_worker_is_still_reclaimed_without_a_sleep_gap(monkeypatch, board, live_worker):
    wall = [1_800_000_000.0]
    awake = [500.0]
    monkeypatch.setattr(time, "time", lambda: wall[0])
    monkeypatch.setattr(sleep_clock, "awake_seconds", lambda: awake[0])

    conn = board
    tid = _claim_running(conn, live_worker.pid, wall[0])
    kbd.dispatch_once(conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS)

    # The worker stays silent for 6 h while the host is awake: that is still a stale worker.
    wall[0] += _SLEEP_SECONDS
    awake[0] += _SLEEP_SECONDS

    after = kbd.dispatch_once(
        conn, max_spawn=0, stale_timeout_seconds=_STALE_TIMEOUT_SECONDS,
    )

    assert kb.get_task(conn, tid).status != "running"
    assert after.reclaimed == 1
