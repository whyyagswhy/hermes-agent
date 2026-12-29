"""A no-tool assistant row written mid-batch must not split the batch's tool results.

``hermes send`` mirrors an assistant message into the session while a tool batch is still
running, so the later results are saved behind that row. On replay the batch lost those
results (projected as orphan recovery or dropped) instead of showing all three.
"""

from session_rules.turns import repair_message_sequence


def _call(cid, name):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": "{}"}}


def test_assistant_row_written_mid_batch_keeps_later_tool_results():
    messages = [
        {"role": "user", "content": "Please look at three things.", "_db_persisted": True},
        {"role": "assistant", "content": "", "_db_persisted": True,
         "tool_calls": [_call("call_1", "terminal"), _call("call_2", "terminal"),
                        _call("call_3", "read_file")],
         "finish_reason": "tool_calls"},
        {"role": "tool", "content": "RESULT ONE", "tool_call_id": "call_1", "tool_name": "terminal",
         "_db_persisted": True},
        {"role": "assistant", "content": "The backup is finished.", "_db_persisted": True},
        {"role": "tool", "content": "RESULT TWO", "tool_call_id": "call_2", "tool_name": "terminal",
         "_db_persisted": True},
        {"role": "tool", "content": "RESULT THREE", "tool_call_id": "call_3", "tool_name": "read_file",
         "_db_persisted": True},
        {"role": "assistant", "content": "All three are fine.", "_db_persisted": True,
         "finish_reason": "stop"},
    ]

    repair_message_sequence(None, messages, store_read=True)

    results = [m["content"] for m in messages if m.get("role") == "tool"]
    assert results == ["RESULT ONE", "RESULT TWO", "RESULT THREE"]
    assert all("Orphan recovery" not in m.get("content", "") for m in messages)
    calls = [m for m in messages if m.get("role") == "assistant" and m.get("tool_calls")]
    assert len(calls) == 1 and len(calls[0]["tool_calls"]) == 3
    assert any(m.get("role") == "assistant" and "The backup is finished." in m.get("content", "")
               for m in messages)
    assert any(m.get("role") == "assistant" and "All three are fine." in m.get("content", "")
               for m in messages)
