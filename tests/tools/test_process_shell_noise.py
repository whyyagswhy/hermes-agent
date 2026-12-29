"""Localized ``bash -lic`` startup-warning filtering in the process reader."""

import time
import pytest

from terminal_backends.process_registry import ProcessRegistry, ProcessSession
from terminal_backends.process_registry_output_log import _ShellNoiseFilter


@pytest.fixture()
def registry(monkeypatch):
    monkeypatch.setattr("hermes_cli.process_identity._update_supervised_pgids", lambda verb, pgids: None)
    return ProcessRegistry()


class _FakeChunkBuffer:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    def read1(self, _n):
        return self._chunks.pop(0) if self._chunks else b""


class _FakeChunkStdout:
    def __init__(self, chunks):
        self.buffer = _FakeChunkBuffer(chunks)


class _FakeChunkProcess:
    def __init__(self, chunks):
        self.stdout = _FakeChunkStdout(chunks)
        self.returncode = 0

    def wait(self, timeout=None):
        return 0


def _run_reader(registry, monkeypatch, chunks, sid="proc_noise_locale"):
    session = ProcessSession(
        id=sid, command="echo hi", task_id="t1", started_at=time.time(), output_buffer="")
    session.process = _FakeChunkProcess(chunks)
    monkeypatch.setattr(registry, "_check_watch_patterns", lambda _s, _c: None)
    monkeypatch.setattr(registry, "_emit_output", lambda _s, _c: None)
    monkeypatch.setattr(registry, "_move_to_finished", lambda _s: None)
    registry._reader_loop(session)
    return session


def test_reader_loop_strips_translated_shell_noise_split_across_reads(registry, monkeypatch):
    """bash translates its job-control startup warnings; strip the pair by shape.

    The pgrp warning keeps the untranslated ``bash: ... (-1): `` prefix and its
    companion is the immediately following colon-free ``bash:`` line.
    """
    session = _run_reader(registry, monkeypatch, [
        "bash: nie można ustawić grupy procesów terminala (-1): Niewłaściwy ioctl dla urządzenia\n".encode(),
        "bash: w tej powłoce nie ma kontroli zadań\n".encode(),
        b"mkdir done\n",
        b"bash: foo: command not found\n",  # a real bash error keeps its second colon
    ])
    assert session.output_buffer == "mkdir done\nbash: foo: command not found\n"


def test_reader_loop_keeps_unpaired_bash_error_line(registry, monkeypatch):
    """A real error with no parenthesized pgrp is not mistaken for the warning pair."""
    session = _run_reader(registry, monkeypatch, [b"bash: syntax error near unexpected token\n"])
    assert session.output_buffer == "bash: syntax error near unexpected token\n"


def test_filter_strips_stdio_warning_pair_in_one_chunk():
    cleaned = _ShellNoiseFilter().clean(
        "bash: nie można ustawić grupy procesów terminala (-1): Niewłaściwy ioctl dla urządzenia\n"
        "bash: w tej powłoce nie ma kontroli zadań\n"
        "real output\n")
    assert cleaned == "real output\n"


def test_filter_keeps_pgrp_shaped_line_without_warning_companion():
    """A real ``bash: ... (12): ...`` line is released when its neighbor is not the warning."""
    cleaned = _ShellNoiseFilter().clean(
        "bash: worker (12): retrying\nreal output\n")
    assert cleaned == "bash: worker (12): retrying\nreal output\n"
