"""Home-channel persistence must not lose a concurrent update."""

import threading

from gateway.config import HomeChannel, Platform, persist_home_channel


def test_concurrent_persist_home_channel_keeps_both_updates(tmp_path, monkeypatch):
    """Two /sethome calls on different platforms racing must both reach config.yaml."""
    from hermes_cli import config as cli_config

    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    cli_config.save_config({"platforms": {}})

    tg = HomeChannel(platform=Platform.TELEGRAM, chat_id="-1001", name="tg-home")
    dc = HomeChannel(platform=Platform.DISCORD, chat_id="2002", name="dc-home")

    barrier = threading.Barrier(2)
    orig_load = cli_config.load_config

    def synchronized_load(*args, **kwargs):
        data = orig_load(*args, **kwargs)
        barrier.wait(timeout=5.0)
        return data

    monkeypatch.setattr(cli_config, "load_config", synchronized_load)
    errors = []

    def worker(home):
        try:
            persist_home_channel(home, enabled_if_new=True)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(home,)) for home in (tg, dc)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10.0)
    monkeypatch.setattr(cli_config, "load_config", orig_load)

    assert not errors, errors
    platforms = cli_config.load_config().get("platforms") or {}
    assert platforms["telegram"]["home_channel"]["chat_id"] == "-1001"
    assert platforms["discord"]["home_channel"]["chat_id"] == "2002"
