"""Profile-scoped channel status must ask a plugin's own is_connected, with the target profile's scope.

A plugin may keep its credentials in profile-owned storage (an app pairing file) rather than the
profile's .env; the scoped status read only looked at env/secret keys, so a connected secondary
profile showed Push/channel as disabled while the gateway was delivering.
"""

from __future__ import annotations

import hermes_yaml as yaml
import pytest

pytest.importorskip("fastapi")
from starlette.testclient import TestClient

PLATFORM_PLUGIN = '''
import os
from pathlib import Path
from hermes_constants import get_hermes_home


def _paired(cfg):
    if cfg.extra.get("paired"):
        return True
    return (Path(get_hermes_home()) / "plugin-data" / "pairplat" / "pairing.json").exists()


def _seed():
    return {"paired": True} if os.environ.get("PAIRPLAT_PAIR") else None


def register(ctx):
    ctx.register_platform(
        name="pairplat", label="Pair Plat", adapter_factory=lambda cfg: None,
        check_fn=lambda: True, required_env=["PAIRPLAT_KEY"], is_connected=_paired,
        env_enablement_fn=_seed)
'''


@pytest.fixture
def homes(tmp_path, monkeypatch):
    from hermes_cli import plugins as plugins_mod

    root = tmp_path / "hermes_home"
    work = root / "profiles" / "work"
    plugin_dir = work / "plugins" / "pairplat"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.yaml").write_text(
        yaml.safe_dump({"name": "pairplat", "kind": "platform", "version": "1.0"}), encoding="utf-8")
    (plugin_dir / "__init__.py").write_text(PLATFORM_PLUGIN, encoding="utf-8")
    (work / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["pairplat"]}}), encoding="utf-8")
    (root / "config.yaml").write_text(yaml.safe_dump({"model": {"default": "gpt-5"}}), encoding="utf-8")
    for home in (root, work):
        (home / ".env").write_text("", encoding="utf-8")
    empty_bundled = tmp_path / "bundled"
    empty_bundled.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(root))
    monkeypatch.setattr(plugins_mod, "get_bundled_plugins_dir", lambda: empty_bundled)
    from agent import secret_scope
    from tui_gateway import launch_profile_policy as lpp
    monkeypatch.setattr(secret_scope, "_MULTIPLEX_ACTIVE", False)
    monkeypatch.setattr(lpp, "_snapshot", None)
    plugins_mod._reset_plugin_managers_for_tests()
    yield root, work
    plugins_mod._reset_plugin_managers_for_tests()


@pytest.fixture
def client(homes):
    from hermes_cli.web_server import _SESSION_HEADER_NAME, _SESSION_TOKEN, app
    c = TestClient(app)
    c.headers[_SESSION_HEADER_NAME] = _SESSION_TOKEN
    return c


def _row(client, profile: str) -> dict:
    listed = client.get("/api/messaging/platforms", params={"profile": profile}).json()["platforms"]
    return next(p for p in listed if p["id"] == "pairplat")


def test_profile_scoped_status_uses_the_target_profiles_plugin_credentials(client, homes):
    root, work = homes
    root_pairing = root / "plugin-data" / "pairplat" / "pairing.json"
    root_pairing.parent.mkdir(parents=True)
    root_pairing.write_text("{}", encoding="utf-8")

    row = _row(client, "work")
    assert row["configured"] is False
    assert row["enabled"] is False

    work_pairing = work / "plugin-data" / "pairplat" / "pairing.json"
    work_pairing.parent.mkdir(parents=True)
    work_pairing.write_text("{}", encoding="utf-8")

    row = _row(client, "work")
    assert row["configured"] is True
    assert row["enabled"] is True


def test_profile_scoped_status_seeds_plugin_env_extras(client, homes, monkeypatch):
    monkeypatch.setenv("PAIRPLAT_PAIR", "1")
    row = _row(client, "work")
    assert row["configured"] is True
    assert row["enabled"] is True
