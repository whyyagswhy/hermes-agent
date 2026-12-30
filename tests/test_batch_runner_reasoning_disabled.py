"""Samples from a run with reasoning explicitly disabled must be kept (#179572).

The no-reasoning filter exists to discard samples where a reasoning-capable model
failed to think. When the user asked for no reasoning
(``--reasoning_disabled`` / ``--reasoning_effort=none``), a sample without
reasoning is exactly what was requested and must be written to trajectories.
"""

import json

from batch_runner import _process_batch_worker


def _prompt_result_without_reasoning():
    return {
        "success": True,
        "trajectory": [
            {"from": "human", "value": "hi"},
            {"role": "assistant", "content": "x"},
        ],
        "reasoning_stats": {"has_any_reasoning": False},
        "tool_stats": {},
        "metadata": {},
        "completed": True,
        "api_calls": 1,
        "toolsets_used": [],
    }


def _worker_rows(tmp_path, monkeypatch, reasoning_config):
    monkeypatch.setattr(
        "batch_runner._process_single_prompt",
        lambda *args, **kwargs: _prompt_result_without_reasoning(),
    )
    result = _process_batch_worker((
        1,
        [(0, {"prompt": "hi"})],
        tmp_path,
        set(),
        {"verbose": False, "reasoning_config": reasoning_config},
    ))
    rows = [
        json.loads(line)
        for line in (tmp_path / "batch_1.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return result, rows


def test_samples_without_reasoning_are_kept_when_reasoning_disabled_flag(tmp_path, monkeypatch):
    # The CLI's --reasoning_disabled passes {"effort": "none"}.
    result, rows = _worker_rows(tmp_path, monkeypatch, {"effort": "none"})

    assert result["discarded_no_reasoning"] == 0
    assert len(rows) == 1
    assert "discarded" not in rows[0]
    assert rows[0]["conversations"]


def test_samples_without_reasoning_are_kept_when_reasoning_effort_none(tmp_path, monkeypatch):
    # The CLI's --reasoning_effort=none passes {"enabled": True, "effort": "none"}.
    result, rows = _worker_rows(tmp_path, monkeypatch, {"enabled": True, "effort": "none"})

    assert result["discarded_no_reasoning"] == 0
    assert len(rows) == 1
    assert "discarded" not in rows[0]


def test_samples_without_reasoning_are_still_discarded_when_reasoning_enabled(tmp_path, monkeypatch):
    result, rows = _worker_rows(tmp_path, monkeypatch, {"enabled": True, "effort": "medium"})

    assert result["discarded_no_reasoning"] == 1
    assert rows[0]["discarded"] == "no_reasoning"


def test_samples_without_reasoning_are_kept_when_reasoning_config_disabled(tmp_path, monkeypatch):
    # parse_reasoning_effort("none") resolves to {"enabled": False}.
    result, rows = _worker_rows(tmp_path, monkeypatch, {"enabled": False})

    assert result["discarded_no_reasoning"] == 0
    assert "discarded" not in rows[0]
