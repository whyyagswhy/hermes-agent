"""Swap-aware memory pressure classification (#116333).

A host deep into swap can still show a healthy MemAvailable fraction while
the kernel OOM-kills workers, so the pressure verdict must read swap too.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from gateway import shutdown_watchdog as sw
from gateway.lifecycle_ledger import sample_memory
from gateway.memory_status import classify_pressure, collect_memory_status
from gateway.shutdown_watchdog import get_loop_heartbeat_path
from hermes_cli import kanban_db_dispatch as kbd

GIB = 1024 * 1024  # KiB per GiB
_NOW = datetime(2026, 9, 19, 12, 0, 0, tzinfo=UTC)

# MemAvailable 50% of 1 GiB: "ok" on the MemAvailable tiers alone.
_OK_MEM = (GIB // 2, GIB)
_SWAP_FIELDS = {"swap_used_kib": 64, "swap_total_kib": 100}


def test_swap_occupancy_escalates_ok_to_elevated() -> None:
    assert classify_pressure(*_OK_MEM, **_SWAP_FIELDS) == "elevated"


def test_swap_occupancy_at_thresholds() -> None:
    assert classify_pressure(*_OK_MEM, swap_used_kib=50, swap_total_kib=100) == "elevated"
    assert classify_pressure(*_OK_MEM, swap_used_kib=80, swap_total_kib=100) == "critical"


def test_swap_only_escalates_never_downgrades() -> None:
    critical_mem = (32 * 1024, 8 * GIB)
    assert classify_pressure(*critical_mem, swap_used_kib=0, swap_total_kib=100) == "critical"
    elevated_mem = (100 * 1024, GIB)
    assert classify_pressure(*elevated_mem, swap_used_kib=90, swap_total_kib=100) == "critical"


def test_swapless_or_malformed_swap_leaves_verdict_unchanged() -> None:
    assert classify_pressure(*_OK_MEM) == "ok"
    assert classify_pressure(*_OK_MEM, swap_used_kib=None, swap_total_kib=None) == "ok"
    assert classify_pressure(*_OK_MEM, swap_used_kib=0, swap_total_kib=0) == "ok"
    assert classify_pressure(*_OK_MEM, swap_used_kib=101, swap_total_kib=100) == "ok"
    assert classify_pressure(*_OK_MEM, swap_used_kib=True, swap_total_kib=100) == "ok"


def test_sample_memory_reports_swap_total(monkeypatch) -> None:
    from gateway import lifecycle_ledger as ll

    def fake_proc_fields(path: str, wanted: dict[str, str]) -> dict[str, int]:
        assert path in ("/proc/self/status", "/proc/meminfo")
        if path == "/proc/self/status":
            return {"rss_kib": 1234}
        return {
            "mem_total_kib": 8 * GIB,
            "mem_available_kib": 4 * GIB,
            "SwapTotal": 4 * GIB,
            "SwapFree": GIB,
        }

    monkeypatch.setattr(ll, "_proc_fields", fake_proc_fields)
    sample = sample_memory()
    assert sample["swap_total_kib"] == 4 * GIB
    assert sample["swap_used_kib"] == 3 * GIB


def test_kanban_pressure_guard_escalates_on_swap() -> None:
    sample = {
        "mem_available_kib": _OK_MEM[0],
        "mem_total_kib": _OK_MEM[1],
        **_SWAP_FIELDS,
    }
    assert kbd._memory_pressure_level(sample) == "elevated"


def test_status_memory_rollup_escalates_on_swap(tmp_path: Path) -> None:
    path = get_loop_heartbeat_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({
            "pid": 12345,
            "updated_at": _NOW.isoformat(),
            "monotonic": 1.0,
            "mem": {
                "rss_kib": 400 * 1024,
                "mem_total_kib": _OK_MEM[1],
                "mem_available_kib": _OK_MEM[0],
                **_SWAP_FIELDS,
            },
        }),
        encoding="utf-8",
    )
    assert collect_memory_status(tmp_path, now=_NOW)["pressure"] == "elevated"


def test_watchdog_snapshot_escalates_on_swap(monkeypatch) -> None:
    monkeypatch.setattr(
        sw,
        "sample_memory",
        lambda: {
            "rss_kib": 400 * 1024,
            "mem_total_kib": _OK_MEM[1],
            "mem_available_kib": _OK_MEM[0],
            **_SWAP_FIELDS,
        },
    )
    monkeypatch.setattr(sw, "sample_pressure_stall", dict)
    out: dict = {}
    sw._liveness_memory_snapshot(out)
    assert out["snapshot"]["host_memory_pressure"] == "elevated"


def test_watchdog_critical_log_mentions_swap(monkeypatch, caplog) -> None:
    caplog.set_level(logging.WARNING, logger="gateway.shutdown_watchdog")
    monkeypatch.setattr(
        sw,
        "sample_memory",
        lambda: {
            "rss_kib": 400 * 1024,
            "mem_total_kib": _OK_MEM[1],
            "mem_available_kib": _OK_MEM[0],
            "swap_used_kib": 9 * GIB,
            "swap_total_kib": 10 * GIB,
        },
    )
    monkeypatch.setattr(sw, "sample_pressure_stall", dict)
    out: dict = {}
    sw._liveness_memory_snapshot(out)
    assert out["snapshot"]["host_memory_pressure"] == "critical"
    assert "swap 9216 MiB of 10240 MiB" in caplog.text


def test_suspected_oom_counts_swap_critical() -> None:
    from gateway.lifecycle_ledger import _suspected_oom

    swap_critical = {
        "mem_available_kib": _OK_MEM[0],
        "mem_total_kib": _OK_MEM[1],
        "swap_used_kib": 90,
        "swap_total_kib": 100,
    }
    calm = {
        "mem_available_kib": _OK_MEM[0],
        "mem_total_kib": _OK_MEM[1],
        "swap_used_kib": 10,
        "swap_total_kib": 100,
    }
    assert _suspected_oom(swap_critical) is True
    assert _suspected_oom(calm) is False
