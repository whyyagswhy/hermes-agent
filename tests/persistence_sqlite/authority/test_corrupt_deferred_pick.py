"""A corrupt deferred-pick slot is refused as ``storage_unavailable`` instead of leaking ``JSONDecodeError``."""

from __future__ import annotations

import pytest

from persistence.authority.runtime import DeferredPick, mutation_receipt_key
from persistence.core.errors import AuthorityRefusal
from tests.persistence_sqlite.authority._admission_support import BackendSeed, begin_epoch

PRINCIPAL = "user-1"
SID = "s-pick"
OWNER = "owner-a"
SLOT_KEY = "gateway.deferred_pick.v1." + SID


def _seed(store):
    def seed(db):
        db.create_session(SID, source="telegram")
        begin_epoch(db, OWNER)
    seed(BackendSeed(store))


def _write_slot(store, value: str) -> None:
    store.holder()._execute_write(lambda conn: conn.execute(
        "INSERT INTO state_meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (SLOT_KEY, value)))


def _defer(store, operation: str = "model", payload: dict | None = None) -> None:
    payload = payload or {"model": "m-2"}
    key, digest = mutation_receipt_key(PRINCIPAL, SID, "r1", operation=operation, payload=payload,
                                       expected_revision=0, expected_generation=0)
    store.runtime.defer_model_pick(1, key=key, digest=digest, session_id=SID, pick=DeferredPick(
        operation=operation, principal_id=PRINCIPAL, request_id="r1", payload=payload))


@pytest.mark.parametrize("stored", ["{bad", "[]", '"text"', '{"payload": []}'])
@pytest.mark.parametrize("operation,payload", [("model", {"model": "m-2"}), ("reasoning", {"effort": "high"})])
def test_corrupt_deferred_pick_slot_is_refused_by_defer_model_pick(store, stored, operation, payload):
    _seed(store)
    _write_slot(store, stored)
    with pytest.raises(AuthorityRefusal) as caught:
        _defer(store, operation, payload)
    assert caught.value.reason == "storage_unavailable"


@pytest.mark.parametrize("stored", ["{bad", "[]", '{"payload": []}'])
def test_corrupt_deferred_pick_slot_is_refused_by_deferred_pick_read(store, stored):
    _seed(store)
    _write_slot(store, stored)
    with pytest.raises(AuthorityRefusal) as caught:
        store.runtime.deferred_pick(SID)
    assert caught.value.reason == "storage_unavailable"
