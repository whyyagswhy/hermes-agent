"""Two concurrent ``persist_home_channel()`` calls must both survive in config.yaml."""

from __future__ import annotations

import threading

import pytest


@pytest.fixture()
def home(tmp_path, monkeypatch):
    home = tmp_path / ".hermes"
    home.mkdir()
    (home / ".env").touch()
    monkeypatch.setenv("HERMES_HOME", str(home))
    import hermes_cli.config as cli_cfg
    cli_cfg.ConfigStore.clear_all_caches()
    yield home
    cli_cfg.ConfigStore.clear_all_caches()


def test_concurrent_persist_home_channel_keeps_both_platforms(home, monkeypatch):
    import hermes_cli.config as cli_cfg
    from gateway.config import HomeChannel, Platform, persist_home_channel

    tg = HomeChannel(platform=Platform.TELEGRAM, chat_id="-1001", name="tg-home")
    dc = HomeChannel(platform=Platform.DISCORD, chat_id="2002", name="dc-home")

    orig_load = cli_cfg.load_config
    barrier = threading.Barrier(2)

    def synchronized_load(*args, **kwargs):
        data = orig_load(*args, **kwargs)
        try:
            barrier.wait(timeout=0.5)
        except threading.BrokenBarrierError:
            pass
        return data

    monkeypatch.setattr(cli_cfg, "load_config", synchronized_load)
    errors: list[BaseException] = []

    def run(ch):
        try:
            persist_home_channel(ch, enabled_if_new=True)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(ch,)) for ch in (tg, dc)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15.0)

    assert not errors
    platforms = cli_cfg.load_config().get("platforms") or {}
    assert "home_channel" in (platforms.get("telegram") or {})
    assert "home_channel" in (platforms.get("discord") or {})
