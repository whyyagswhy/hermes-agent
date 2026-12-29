"""A TUI launch that cannot find Node falls back to classic chat instead of exiting (#177946)."""

from __future__ import annotations

import sys
import types

import pytest


def test_missing_node_falls_back_to_classic_cli(monkeypatch):
    import hermes_cli.main as main_mod
    import hermes_cli.main_tui_launch as launch
    from hermes_cli._parser import build_top_level_parser
    import hermes_cli.observability.shared_metrics_consent as consent

    parser, _subparsers, chat_parser = build_top_level_parser()
    chat_parser.set_defaults(func=main_mod.cmd_chat)
    args = parser.parse_args(["chat", "--tui"])
    calls: list[str] = []

    def classic_main(**_k):
        calls.append("classic")

    def missing_node_argv(*_a, **_k):
        launch._tui_node_bin("node")

    monkeypatch.delenv("HERMES_NODE", raising=False)
    monkeypatch.setenv("HERMES_PYTHON", sys.executable)
    monkeypatch.setattr(launch, "_make_tui_argv", missing_node_argv)
    monkeypatch.setattr("pm.ensure", lambda _bin: types.SimpleNamespace(env={"PATH": ""}))
    monkeypatch.setattr(launch.shutil, "which", lambda *_a, **_k: None)
    monkeypatch.setattr(main_mod, "_has_any_provider_configured", lambda: True)
    monkeypatch.setattr(main_mod, "_resolve_use_tui", lambda _args: True)
    for name in ("_resolve_chat_session_args", "_warn_retired_xai_models", "_start_chat_background_prefetch",
                 "_pin_kanban_board_env", "_confirm_startup_expensive_model_override",
                 "_guard_noninteractive_user_config", "_apply_safe_mode", "_apply_user_config_bypass",
                 "_refuse_unforwarded_tui_flags"):
        monkeypatch.setattr(main_mod, name, lambda *a, **k: None)
    monkeypatch.setattr(consent, "offer_consent_before_chat", lambda _args: None)
    from hermes_cli.key_only_route import adopt_and_tell
    monkeypatch.setattr("hermes_cli.key_only_route.adopt_and_tell", lambda _args: None)
    import hermes_cli.observability.shared_metrics_process as proc
    monkeypatch.setattr(proc, "begin_process", lambda _name: None)
    fake_cli = types.ModuleType("cli")
    fake_cli.main = classic_main
    monkeypatch.setitem(sys.modules, "cli", fake_cli)

    main_mod.cmd_chat(args)

    assert calls == ["classic"]
