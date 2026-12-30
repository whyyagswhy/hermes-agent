"""Disconnecting Nous Portal in Desktop must clear the login its profiles share.

``hermes auth logout nous`` removes ``shared/nous_auth.json`` so the next start cannot
re-adopt the account. The Desktop Disconnect route cleared only ``auth.json``, so the
next Connect for an app signed the removed account back in.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hermes_cli.auth import _load_auth_store
from hermes_cli.web_server import _SESSION_TOKEN, app
from tests.hermes_cli.anon_portal import install_portal, make_jwt

HEADERS = {"X-Hermes-Session-Token": _SESSION_TOKEN}


@pytest.fixture
def portal(monkeypatch, tmp_path):
    return install_portal(monkeypatch, tmp_path)


def _shared_store(tmp_path) -> dict:
    p = tmp_path / "shared-store" / "nous_auth.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _real_account() -> dict:
    return {"access_token": make_jwt(client_id="hermes-cli", account_tier="free"),
            "refresh_token": "rt-1", "expires_at": "2030-01-01T00:00:00+00:00",
            "auth_method": "oauth_device_code"}


def test_disconnect_clears_the_shared_nous_login(portal, tmp_path):
    from hermes_cli.auth_nous import persist_nous_credentials

    persist_nous_credentials(_real_account())
    assert _shared_store(tmp_path).get("refresh_token") == "rt-1"

    resp = TestClient(app).delete("/api/providers/oauth/nous", headers=HEADERS)

    assert resp.status_code == 200, resp.text
    assert "nous" not in _load_auth_store().get("providers", {})
    assert _shared_store(tmp_path) == {}


def test_disconnect_does_not_report_success_when_the_shared_login_could_not_be_removed(portal, tmp_path, monkeypatch):
    from hermes_cli import auth_nous
    from hermes_cli.auth_nous import persist_nous_credentials

    persist_nous_credentials(_real_account())

    def _locked(*_args, **_kwargs):
        raise TimeoutError("lock busy")

    monkeypatch.setattr(auth_nous, "_nous_shared_store_lock", _locked)

    resp = TestClient(app).delete("/api/providers/oauth/nous", headers=HEADERS)

    assert resp.status_code == 500, resp.text
    assert resp.json().get("ok") is not True
    assert _shared_store(tmp_path).get("refresh_token") == "rt-1"


def test_disconnect_of_a_guest_leaves_the_shared_guest_identity(portal, tmp_path):
    from hermes_cli import anon_auth

    anon_auth.ensure_portal_identity(explicit=True)
    guest = _shared_store(tmp_path)
    assert guest.get("anon_token")

    resp = TestClient(app).delete("/api/providers/oauth/nous", headers=HEADERS)

    assert resp.status_code == 200, resp.text
    assert _shared_store(tmp_path) == guest
