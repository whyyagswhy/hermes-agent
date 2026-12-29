"""Tail-budget walks price CJK reasoning with the same CJK-aware estimator as
``content`` and the preflight walk (#179232)."""

import pytest

from agent.compaction.context_compressor import _estimate_msg_budget_tokens


CJK_REASONING = "思考" * 4_500  # 9,000 CJK codepoints, ~9K real tokens


def _reasoning_tokens(msg):
    base = {"role": "assistant", "content": "回答"}
    return _estimate_msg_budget_tokens(msg) - _estimate_msg_budget_tokens(base)


def test_cjk_reasoning_content_is_counted_per_codepoint():
    msg = {"role": "assistant", "content": "回答", "reasoning_content": CJK_REASONING}
    assert _reasoning_tokens(msg) >= 8_500


@pytest.mark.parametrize("key", ["reasoning", "reasoning_content"])
def test_cjk_reasoning_key_uses_estimate_tokens_rough(key):
    msg = {"role": "assistant", "content": "回答", key: CJK_REASONING}
    assert _reasoning_tokens(msg) >= 8_500


def test_cjk_reasoning_details_text_is_counted_per_codepoint():
    msg = {
        "role": "assistant",
        "content": "回答",
        "reasoning_details": [{"type": "thinking", "thinking": CJK_REASONING}],
    }
    assert _reasoning_tokens(msg) >= 8_500
