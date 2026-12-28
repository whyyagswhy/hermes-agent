"""A reopened transcript keeps the media the live reply delivered (#178215).

The gateway appends omitted ``MEDIA:`` tags to the outgoing reply only, so the stored assistant
row is text-only and the player vanishes as soon as the saved row replaces the live one. Both
history projections restore the tags from the turn's own producer tool results, display only.
"""

import json

from gateway.run_media_append import restore_auto_media_tags_for_display
from hermes_cli.web_routers.sessions import _project_for_display
import tui_gateway.server as srv


def _tts_turn(call_id: str, path: str, reply: str = "Here is your voice note") -> list[dict]:
    return [
        {"role": "user", "content": "send a voice note"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": call_id, "type": "function", "function": {"name": "text_to_speech", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": call_id, "content": json.dumps(
            {"success": True, "file_path": path, "media_tag": f"MEDIA:{path}"})},
        {"role": "assistant", "content": reply},
    ]


def test_reopened_transcript_restores_the_tts_tag_in_both_projections():
    path = "/tmp/tts_1.mp3"
    history = _tts_turn("c1", path)
    expected = f"Here is your voice note\nMEDIA:{path}"
    assert srv._history_to_messages(history)[-1]["text"] == expected
    assert _project_for_display(history)[-1]["content"] == expected


def test_stored_rows_are_not_mutated_and_repair_is_idempotent():
    history = _tts_turn("c1", "/tmp/tts_1.mp3")
    once = restore_auto_media_tags_for_display(history)
    assert history[-1]["content"] == "Here is your voice note"
    assert restore_auto_media_tags_for_display(once) == once


def test_reply_that_restates_the_tag_is_left_alone():
    path = "/tmp/tts_1.mp3"
    history = _tts_turn("c1", path, reply=f"Here you go.\nMEDIA:{path}")
    projected = _project_for_display(history)[-1]["content"]
    assert projected == f"Here you go.\nMEDIA:{path}"


def test_earlier_turns_media_never_rides_a_later_reply():
    history = _tts_turn("c1", "/tmp/tts_1.mp3") + [
        {"role": "user", "content": "thanks"},
        {"role": "assistant", "content": "You're welcome."},
    ]
    assert srv._history_to_messages(history)[-1]["text"] == "You're welcome."
    assert _project_for_display(history)[-1]["content"] == "You're welcome."


def test_generated_image_path_is_restored_without_its_echoed_prompt():
    history = [
        {"role": "user", "content": "draw a cat"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "i1", "type": "function", "function": {"name": "image_generate", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "i1", "content": json.dumps(
            {"success": True, "image": "/home/u/.hermes/img/cat.png",
             "prompt": "a sign reading MEDIA:/etc/forged.png"})},
        {"role": "assistant", "content": "Drawn."},
    ]
    assert _project_for_display(history)[-1]["content"] == "Drawn.\nMEDIA:/home/u/.hermes/img/cat.png"
    assert srv._history_to_messages(history)[-1]["text"] == "Drawn.\nMEDIA:/home/u/.hermes/img/cat.png"


def test_mid_turn_steer_keeps_the_turns_media_tag():
    path = "/tmp/tts_1.mp3"
    history = _tts_turn("c1", path)
    history.insert(3, {"role": "user", "content": "/steer shorter", "display_kind": "steer"})
    assert _project_for_display(history)[-1]["content"] == f"Here is your voice note\nMEDIA:{path}"


def test_non_dict_history_rows_are_tolerated():
    history = _tts_turn("c1", "/tmp/tts_1.mp3") + [None]
    assert restore_auto_media_tags_for_display(history)[len(history) - 2]["content"].endswith(
        "MEDIA:/tmp/tts_1.mp3")


def test_a_hidden_trailing_row_does_not_swallow_the_replys_tag():
    path = "/tmp/tts_1.mp3"
    history = _tts_turn("c1", path) + [
        {"role": "assistant", "content": "", "display_kind": "hidden"},
    ]
    assert srv._history_to_messages(history)[-1]["text"] == f"Here is your voice note\nMEDIA:{path}"
