"""Corrupt hosted-room member-home receipts and settings payloads fail as controlled errors."""

from __future__ import annotations

import json
import sqlite3

import pytest

from persistence.gateway.hosted_rooms import HostedRoomError
from persistence.sqlite.gateway.hosted_rooms import MEMBER_HOMES_PREFIX, _attempt_homes
from session_rules.hosted_rooms import CONTEXT_EVENT_KIND
from tests.persistence_sqlite.hosted._task_fixtures import make_hosted, seed_room


@pytest.fixture
def hosted():
    hosted = make_hosted()
    yield hosted
    hosted.backend.close()


def _corrupt_member_homes(hosted):
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute(
            "UPDATE state_meta SET value='{bad' WHERE key LIKE 'gateway.hosted.member_homes.v1:%'",
        )


def test_corrupt_member_homes_receipt_reads_as_no_homes(hosted):
    rooms = hosted.store.hosted_rooms
    rooms.record_member_home(room_id="room", member_id="m1", home="/homes/a")
    _corrupt_member_homes(hosted)
    assert rooms.member_homes(room_id="room", member_id="m1") == ()


def test_corrupt_member_homes_receipt_refuses_new_home_record(hosted):
    rooms = hosted.store.hosted_rooms
    rooms.record_member_home(room_id="room", member_id="m1", home="/homes/a")
    _corrupt_member_homes(hosted)
    with pytest.raises(HostedRoomError, match="member homes"):
        rooms.record_member_home(room_id="room", member_id="m1", home="/homes/b")


def test_non_list_member_homes_payload_reads_as_no_homes_and_refuses_append(hosted):
    rooms = hosted.store.hosted_rooms
    rooms.record_member_home(room_id="room", member_id="m1", home="/homes/a")
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute(
            "UPDATE state_meta SET value='[1]' WHERE key LIKE 'gateway.hosted.member_homes.v1:%'",
        )
    assert rooms.member_homes(room_id="room", member_id="m1") == ()
    with pytest.raises(HostedRoomError, match="member homes"):
        rooms.record_member_home(room_id="room", member_id="m1", home="/homes/b")


def test_corrupt_attempt_home_key_is_skipped_in_the_scan(hosted):
    valid_key = MEMBER_HOMES_PREFIX + json.dumps(["room", "m1", "task", 1], separators=(",", ":"))
    corrupt_key = MEMBER_HOMES_PREFIX + json.dumps(["room", "m1"], separators=(",", ":"))[:-1] + ',"{bad'
    wrong_shape_key = MEMBER_HOMES_PREFIX + json.dumps(["room", "m1", ["x"], 1], separators=(",", ":"))
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)", (valid_key, "/homes/a"))
        conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)", (corrupt_key, "/homes/b"))
        conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)", (wrong_shape_key, "/homes/c"))
        assert _attempt_homes(conn, "room", "m1") == {valid_key: ("/homes/a", False)}


def _save_settings(rooms, event_id, **overrides):
    kwargs = dict(placement="profile", room_id="room", event_id=event_id, purpose="Ship", notes="",
                  routing=None, lead_member_id=None, seated_member_ids=("m1",),
                  authority_gateway_id="gw", authority_epoch=1, now=100.0)
    kwargs.update(overrides)
    return rooms.save_room_settings(**kwargs)


def test_corrupt_room_settings_event_refuses_save(hosted):
    rooms = hosted.store.hosted_rooms
    seed_room(hosted, "profile", room_id="room")
    _save_settings(rooms, "c1")
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute("UPDATE hosted_room_events SET payload_json='{bad' WHERE event_id='c1'")
    with pytest.raises(HostedRoomError, match="room settings"):
        _save_settings(rooms, "c1")


def test_corrupt_latest_room_settings_payload_refuses_read_and_fresh_save(hosted):
    rooms = hosted.store.hosted_rooms
    seed_room(hosted, "profile", room_id="room")
    _save_settings(rooms, "c1")
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute("UPDATE hosted_room_events SET payload_json='{bad' WHERE event_id='c1'")
    with pytest.raises(HostedRoomError, match="event payload"):
        rooms.latest_event_payload(placement="profile", room_id="room", kind=CONTEXT_EVENT_KIND)
    with pytest.raises(HostedRoomError, match="event payload"):
        _save_settings(rooms, "c2")


def test_non_object_latest_room_settings_payload_is_refused(hosted):
    rooms = hosted.store.hosted_rooms
    seed_room(hosted, "profile", room_id="room")
    _save_settings(rooms, "c1")
    with sqlite3.connect(hosted.path("profile")) as conn, conn:
        conn.execute("UPDATE hosted_room_events SET payload_json='[]' WHERE event_id='c1'")
    with pytest.raises(HostedRoomError, match="event payload"):
        rooms.latest_event_payload(placement="profile", room_id="room", kind=CONTEXT_EVENT_KIND)
