"""A corrupt persisted chat-label row is reported as unreadable, not leaked as a decode/unpack error."""

import pytest

from gateway.config import GatewayConfig, Platform
from gateway.session import SessionStore


def _store(tmp_path):
    return SessionStore(tmp_path, GatewayConfig())


def _key(store, platform, scope_id, chat_id):
    return store._chat_labels_meta_key(platform, scope_id, chat_id)


def test_chat_labels_round_trip(tmp_path):
    store = _store(tmp_path)
    store._routing_persistence.state_meta.set(_key(store, Platform.DISCORD, "g1", "ch1"),
                                             '["Ops", "Incident triage"]')
    assert store.chat_labels(Platform.DISCORD, "g1", "ch1") == ("Ops", "Incident triage")


@pytest.mark.parametrize("raw", ["{bad", '{"a": 1}', '"ab"', "123", '["Ops"]', '["Ops", 5]'])
def test_chat_labels_corrupt_row_raises_lookup_error(tmp_path, raw):
    store = _store(tmp_path)
    store._routing_persistence.state_meta.set(_key(store, Platform.DISCORD, "g1", "ch1"), raw)
    with pytest.raises(LookupError):
        store.chat_labels(Platform.DISCORD, "g1", "ch1")
