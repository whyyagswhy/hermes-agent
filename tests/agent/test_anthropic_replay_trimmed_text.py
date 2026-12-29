"""Regression: replayed ordered text blocks match the trimmed content stored in state.db.

Claude often returns text with leading or trailing whitespace. Storage trims it, so replaying
the raw block on the live request changes the turn after a resume and loses the prompt cache.
"""

from agent.anthropic_message_convert import _convert_assistant_message, _sanitize_replay_block


def test_replayed_text_block_trims_surrounding_whitespace_like_storage():
    block = {"type": "text", "text": "\n\nLet me look at the file.\n"}
    assert _sanitize_replay_block(block) == {"type": "text", "text": "Let me look at the file."}


def test_ordered_blocks_replay_trims_text_and_keeps_order():
    msg = {
        "role": "assistant",
        "content": "Let me look at the file.",
        "tool_calls": [
            {"id": "toolu_1", "function": {"name": "look", "arguments": '{"a": 1}'}}
        ],
        "anthropic_content_blocks": [
            {"type": "thinking", "thinking": "t", "signature": "sig"},
            {"type": "text", "text": "\n\nLet me look at the file."},
            {"type": "tool_use", "id": "toolu_1", "name": "look", "input": {"a": 1}},
        ],
    }
    out = _convert_assistant_message(msg)
    assert [b["type"] for b in out["content"]] == ["thinking", "text", "tool_use"]
    assert out["content"][1]["text"] == "Let me look at the file."


def test_replay_trim_keeps_cache_control():
    block = {"type": "text", "text": "\nhello\n", "cache_control": {"type": "ephemeral"}}
    assert _sanitize_replay_block(block) == {
        "type": "text",
        "text": "hello",
        "cache_control": {"type": "ephemeral"},
    }
