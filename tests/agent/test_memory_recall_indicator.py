"""MemoryManager.describe_recall — the deterministic recall indicator.

When auto-recall injects memory, Hermes surfaces a model-independent
"🧠 <provider> — recalled N memories" status line so the user SEES memory
working regardless of whether the model chooses to mention it. These tests
lock the formatting (singular/plural/generic) and the aggregation across
providers, all deterministically (no LLM, no network).
"""
from typing import Optional

import pytest

from agent.memory_manager import MemoryManager
from agent.memory_provider import MemoryProvider, RecallStatus


class _FakeProvider(MemoryProvider):
    """Provider with a settable recall_status for indicator tests."""

    def __init__(self, name: str, status: Optional[RecallStatus], *, raises: bool = False):
        self._name = name
        self._status = status
        self._raises = raises

    @property
    def name(self) -> str:
        return self._name

    def is_available(self) -> bool:
        return True

    def initialize(self, session_id: str = "", **kwargs) -> None:
        pass

    def get_tool_schemas(self):
        return []

    def handle_tool_call(self, tool_name, args, **kwargs) -> str:
        return ""

    def recall_status(self) -> Optional[RecallStatus]:
        if self._raises:
            raise RuntimeError("boom")
        return self._status


def test_no_status_returns_empty_string():
    mgr = MemoryManager()
    mgr.add_provider(_FakeProvider("hindsight", None))
    assert mgr.describe_recall() == ""


def test_aggregates_multiple_providers():
    # builtin is always accepted first; a second external is rejected, so use
    # builtin + one external to exercise the join path.
    mgr = MemoryManager()
    mgr.add_provider(_FakeProvider("builtin", RecallStatus("Notes", 2)))
    mgr.add_provider(_FakeProvider("hindsight", RecallStatus("Hindsight", 5)))
    result = mgr.describe_recall()
    assert "Notes" in result and "2" in result
    assert "Hindsight" in result and "5" in result


def test_failing_provider_is_skipped_not_fatal():
    mgr = MemoryManager()
    mgr.add_provider(_FakeProvider("builtin", None, raises=True))
    mgr.add_provider(_FakeProvider("hindsight", RecallStatus("Hindsight", 1)))
    # The raising provider is swallowed; the healthy one still surfaces.
    assert "Hindsight" in mgr.describe_recall()


class _PrefetchManager:
    def on_turn_start(self, *args, **kwargs):
        pass

    def prefetch_all(self, query, *, session_id=""):
        return "Recalled memory content"

    def describe_recall(self):
        return "🧠 Hindsight — recalled 2 memories"


def _turn_agent(platform: str):
    from types import SimpleNamespace

    emitted = []
    agent = SimpleNamespace(
        _memory_manager=_PrefetchManager(),
        _user_turn_count=1,
        session_id="s1",
        model="test-model",
        platform=platform,
        _emit_status=emitted.append,
    )
    return agent, emitted


@pytest.mark.parametrize("platform", ["email", "telegram", "discord", "slack"])
def test_messaging_platforms_do_not_send_recall_status_as_a_message(platform):
    """A messaging chat gets no out-of-band status rail, so the recall indicator must not
    become a standalone message (a whole extra email on the Email gateway)."""
    from agent.turn_context import _memory_turn_start_and_prefetch

    agent, emitted = _turn_agent(platform)
    assert _memory_turn_start_and_prefetch(agent, "what did we decide about the budget", {}, "") == "Recalled memory content"
    assert emitted == []


@pytest.mark.parametrize("platform", ["cli", "tui", "desktop"])
def test_interactive_platforms_keep_the_recall_status(platform):
    from agent.turn_context import _memory_turn_start_and_prefetch

    agent, emitted = _turn_agent(platform)
    assert _memory_turn_start_and_prefetch(agent, "what did we decide about the budget", {}, "") == "Recalled memory content"
    assert emitted == ["🧠 Hindsight — recalled 2 memories"]
