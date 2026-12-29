"""A local session's ``/reload skills`` runs the gateway's reload handler through ``slash.exec``.

Mobile offers ``/reload skills`` from the command catalog; refusing it on the shared gateway left
the offered command failing with ``unsupported_command`` (#177429).
"""
import asyncio
import json
from types import SimpleNamespace

import pytest

from gateway.config import Platform
from gateway.session import SessionSource


def test_reload_skills_is_a_local_control_and_mcp_stays_refused():
    from gateway.session_commands import command_verdict

    assert command_verdict('reload', 'skills') == 'control'
    assert command_verdict('reload', ' SKILLS ') == 'control'
    assert command_verdict('reload', '') == 'refused'
    assert command_verdict('reload', 'mcp') == 'refused'


def test_catalog_subcommands_are_the_ones_slash_exec_runs():
    from tui_gateway.command_discovery import command_catalog

    catalog = command_catalog(load_cfg=dict)
    assert catalog['sub'].get('/reload') == ['skills']
    assert 'mcp' not in catalog['sub'].get('/reload', [])


def test_local_session_slash_exec_runs_reload_skills(tmp_path, monkeypatch):
    from gateway.session_commands import execute_command
    from tests.gateway.test_reload_skills_command import _make_runner

    (tmp_path / 'config.yaml').write_text(json.dumps({}), encoding='utf-8')
    monkeypatch.setenv('HERMES_HOME', str(tmp_path))
    monkeypatch.setattr('gateway.session_local.authorize_local_source', lambda *_a: True)
    monkeypatch.setattr('gateway.session_policy.policy_for_source', lambda *_a: None)
    import agent.skill_commands as skill_commands_mod
    monkeypatch.setattr(skill_commands_mod, 'reload_skills', lambda: {
        'added': [{'name': 'fresh-skill', 'description': 'A newly installed skill'}],
        'removed': [], 'total': 1, 'commands': 1})

    runner = _make_runner()
    source = SessionSource(platform=Platform.LOCAL, user_id='u1', chat_id='c1',
                           user_name='tester', chat_type='dm')
    authority = SimpleNamespace(
        profile_id=str(tmp_path), runner=runner, authorize=lambda *_a: None,
        _require_admission_open=lambda: None,
        sessions={'s': SimpleNamespace(source=source, route='local:local:dm:c1')},
        _handle=lambda _ref: SimpleNamespace(execution_state='idle'))
    connection = SimpleNamespace(authority=authority, actor=None, subscriptions={'s'})

    result = asyncio.run(execute_command(connection, SimpleNamespace(session_id='s'),
                                         {'command': '/reload skills'}))

    assert result['type'] == 'exec', result
    assert 'fresh-skill' in result['output'], result
