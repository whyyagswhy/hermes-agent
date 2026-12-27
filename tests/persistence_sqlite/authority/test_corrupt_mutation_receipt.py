"""Corrupt persisted mutation receipts and replacement bindings refuse ``storage_unavailable`` instead of
leaking ``JSONDecodeError``/``TypeError`` to the caller."""

from __future__ import annotations

import pytest

from persistence.authority.runtime import mutation_receipt_key, parse_mutation
from persistence.core.errors import AuthorityRefusal
from persistence.sqlite.authority._runtime import check_replaced_input, replacement_binding

PRINCIPAL = "user-1"
SESSION = "sess-1"
REQUEST = "r-title"


def _corrupt_receipt(stored: str):
    command = parse_mutation("rename", {"title": "probe"})
    key, _ = mutation_receipt_key(PRINCIPAL, SESSION, REQUEST, operation="rename", payload={"title": "probe"},
                                  expected_revision=0)

    def seed(db, epoch):
        db._execute_write(lambda conn: conn.execute(
            "INSERT INTO state_meta(key,value) VALUES(?,?)", (key, stored)))

    return seed, command


@pytest.mark.parametrize("stored", ["{bad", "[]"])
def test_corrupt_mutation_receipt_refuses_storage_unavailable(seeded, stored):
    seed, command = _corrupt_receipt(stored)
    _path, store, _ = seeded(seed)
    with pytest.raises(AuthorityRefusal, match="^storage_unavailable$"):
        store.runtime.mutate(1, principal_id=PRINCIPAL, session_id=SESSION, request_id=REQUEST,
                             expected_revision=0, command=command, owner=None)


@pytest.mark.parametrize("stored", ["{bad", "[]"])
def test_corrupt_replacement_binding_refuses_storage_unavailable(seeded, stored):
    binding = replacement_binding(PRINCIPAL, SESSION, REQUEST)

    def seed(db, epoch):
        db._execute_write(lambda conn: conn.execute(
            "INSERT INTO state_meta(key,value) VALUES(?,?)", (binding, stored)))

    _path, store, _ = seeded(seed)
    with pytest.raises(AuthorityRefusal, match="^storage_unavailable$"):
        store.holder()._execute_write(lambda conn: check_replaced_input(conn, "admission-1", binding))
