"""Liveness clocks for running kanban tasks.

A host suspend is not worker silence: the wall clock keeps moving while the machine sleeps,
freezing every worker with it. The dispatcher detects the gap with the awake clock and shifts
running tasks' liveness timestamps forward so a healthy worker is not reclaimed on wake.
"""

from __future__ import annotations

import logging
import sqlite3
import time

_log = logging.getLogger(__name__)

# Wall-clock seconds past what the awake clock moved since a board's previous tick: larger gaps
# are host suspend, smaller ones are clock-sync or scheduling noise.
_SUSPEND_GAP_MIN_SECONDS = 5.0
_CLOCK_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS kanban_dispatch_clock ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), wall REAL NOT NULL, awake REAL NOT NULL)"
)


def host_suspend_gap(conn: sqlite3.Connection) -> int:
    """Seconds the host spent asleep since this board's previous dispatch tick, or 0.

    ``time.time()`` keeps running while the host sleeps; the awake clock does not. So the wall
    time a tick missed is the suspend, not time a worker stayed silent. The previous tick's
    clocks live in the board DB so every dispatcher on the board sees the same gap once.
    """
    from agent import sleep_clock
    from hermes_cli import kanban_db as _kb

    now_wall, now_awake = time.time(), sleep_clock.awake_seconds()
    try:
        with _kb.write_txn(conn):
            conn.execute(_CLOCK_TABLE_SQL)
            previous = conn.execute(
                "SELECT wall, awake FROM kanban_dispatch_clock WHERE id = 1",
            ).fetchone()
            conn.execute(
                "INSERT INTO kanban_dispatch_clock (id, wall, awake) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET wall = excluded.wall, awake = excluded.awake",
                (now_wall, now_awake),
            )
    except sqlite3.Error:
        return 0
    if previous is None:
        return 0
    gap = (now_wall - previous[0]) - (now_awake - previous[1])
    return int(gap) if gap >= _SUSPEND_GAP_MIN_SECONDS else 0


def pause_running_clocks(conn: sqlite3.Connection, seconds: int) -> int:
    """Shift the liveness clocks of running tasks forward by ``seconds``; returns how many.

    Only timestamps written before the suspend are shifted, so a heartbeat or claim written
    after wake is never future-dated and a second dispatcher seeing the same gap shifts nothing.
    """
    if seconds <= 0:
        return 0
    from hermes_cli import kanban_db as _kb

    now = int(time.time())
    cutoff = now - seconds
    with _kb.write_txn(conn):
        cur = conn.execute(
            "UPDATE tasks SET "
            "claim_expires = CASE WHEN claim_expires <= ? THEN claim_expires + ? ELSE claim_expires END, "
            "last_heartbeat_at = CASE WHEN last_heartbeat_at <= ? THEN last_heartbeat_at + ? "
            "ELSE last_heartbeat_at END, "
            "started_at = CASE WHEN started_at <= ? THEN started_at + ? ELSE started_at END "
            "WHERE status = 'running'",
            (now, seconds, cutoff, seconds, cutoff, seconds),
        )
        conn.execute(
            "UPDATE task_runs SET "
            "claim_expires = CASE WHEN claim_expires <= ? THEN claim_expires + ? ELSE claim_expires END, "
            "last_heartbeat_at = CASE WHEN last_heartbeat_at <= ? THEN last_heartbeat_at + ? "
            "ELSE last_heartbeat_at END, "
            "started_at = CASE WHEN started_at <= ? THEN started_at + ? ELSE started_at END "
            "WHERE status = 'running'",
            (now, seconds, cutoff, seconds, cutoff, seconds),
        )
        return cur.rowcount


def pause_for_host_suspend(conn: sqlite3.Connection) -> int:
    """Pause running-task liveness for any host suspend since this board's previous tick."""
    gap = host_suspend_gap(conn)
    if not gap:
        return 0
    paused = pause_running_clocks(conn, gap)
    if paused:
        _log.info(
            "kanban dispatcher: host suspended %ds; paused liveness clocks on %d running task(s)",
            gap, paused,
        )
    return gap


def _worker_survived_termination(termination: dict) -> bool:
    """True when we tried to kill our own host-local worker and it is still alive.

    Reclaiming then would release the claim and spawn a second worker while the
    first still runs — the duplication loop. Only host-local workers we actually
    signalled count; a non-local lock or no-op attempt (no ``os.kill``) must
    fall through to the normal release path since we cannot manage that worker anyway.
    """
    return bool(
        termination.get("host_local")
        and (termination.get("termination_attempted") or termination.get("signal_refused"))
        and not termination.get("terminated")
    )
