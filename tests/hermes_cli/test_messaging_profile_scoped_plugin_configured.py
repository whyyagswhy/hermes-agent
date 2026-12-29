"""A profile-scoped Messaging read asks a platform plugin's own connected check, so credentials the
plugin keeps itself (an app-pairing file, not .env) count as configured on that profile."""

from __future__ import annotations

import hermes_yaml as yaml
import pytest

pytest.importorskip("fastapi")
from starlette.testclient import TestClient

PLATFORM_PLUGIN = '''
from pathlib import Path
from hermes_constants import get_hermes_home


def paired(config):
    return bool(config.token) or (Path(get_hermes_home()) / "push-pairing.json").exists()


def register(ctx):
    ctx.register_platform(
        name="pushy", label="Pushy", adapter_factory=lambda cfg: None, check_fn=lambda: True,
        validate_config=paired, required_env=["PUSHY_RELAY_URL", "PUSHY_INSTALL_KEY"])
'''


@pytest.fixture
def homes(tmp_path, monkeypatch):
    from hermes_cli import plugins as plugins_mod

    root = tmp_path / "hermes_home"
    work = root / "profiles" / "work"
    plugin_dir = work / "plugins" / "pushy"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "plugin.yaml").write_text(
        yaml.safe_dump({"name": "pushy", "kind": "platform", "version": "1.0"}), encoding="utf-8")
    (plugin_dir / "__init__.py").write_text(PLATFORM_PLUGIN, encoding="utf-8")
    (work / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["pushy"]}}), encoding="utf-8")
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


def _pushy(client) -> dict:
    listed = client.get("/api/messaging/platforms", params={"profile": "work"}).json()["platforms"]
    return next(p for p in listed if p["id"] == "pushy")


def test_profile_scoped_read_counts_a_plugin_stored_credential(client, homes):
    """The profile has no PUSHY_* .env values; the plugin's paired credential lives in its own file."""
    _, work = homes
    assert _pushy(client)["configured"] is False

    (work / "push-pairing.json").write_text("{}", encoding="utf-8")
    card = _pushy(client)
    assert card["configured"] is True
    assert card["enabled"] is True
    assert card["state"] != "disabled"


def test_profile_scoped_plugin_check_sees_the_saved_token(client, homes):
    """The plugin's check reads the saved block's typed fields, not only its extra config."""
    _, work = homes
    (work / "config.yaml").write_text(yaml.safe_dump({
        "plugins": {"enabled": ["pushy"]},
        "platforms": {"pushy": {"token": "t-1"}},
    }), encoding="utf-8")
    assert _pushy(client)["configured"] is True
