"""An installed skill whose name a built-in command shadows stays loadable via ``/skill <name>``."""

from pathlib import Path
from unittest.mock import patch

import pytest

from gateway.session_commands import _skill_directive
from persistence.core.errors import AuthorityRefusal


def _write_skill(skills: Path, name: str) -> None:
    skill = skills / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {name} test skill\n---\n\n# {name}\n\nBODY {name}\n",
        encoding="utf-8",
    )


def test_explicit_skill_loads_when_a_builtin_shadows_its_slash_command(tmp_path, monkeypatch):
    home = tmp_path / "home"
    skills = home / "skills"
    _write_skill(skills, "handoff")
    _write_skill(skills, "tidy-notes")
    monkeypatch.setenv("HERMES_HOME", str(home))

    from agent import skill_commands

    with (
        patch("tools.skills_tool.SKILLS_DIR", skills),
        patch.object(skill_commands, "_skill_commands_by_key", {}),
        patch.object(skill_commands, "_skill_commands_sig_by_key", {}),
        patch.object(skill_commands, "_plugin_skill_commands_by_home", {}),
    ):
        interactive = skill_commands.get_interactive_skill_commands()
        # The built-in keeps `/handoff`; the skill is reachable only by its explicit name.
        assert "/handoff" not in interactive
        assert "/tidy-notes" in interactive

        result = _skill_directive("handoff", "do the thing", "route-1")

    assert result["type"] == "skill"
    assert result["name"] == "handoff"
    assert "BODY handoff" in result["message"]
    assert "do the thing" in result["message"]


def test_explicit_skill_still_refuses_an_unknown_name(tmp_path, monkeypatch):
    home = tmp_path / "home"
    skills = home / "skills"
    _write_skill(skills, "tidy-notes")
    monkeypatch.setenv("HERMES_HOME", str(home))

    from agent import skill_commands

    with (
        patch("tools.skills_tool.SKILLS_DIR", skills),
        patch.object(skill_commands, "_skill_commands_by_key", {}),
        patch.object(skill_commands, "_skill_commands_sig_by_key", {}),
        patch.object(skill_commands, "_plugin_skill_commands_by_home", {}),
    ):
        with pytest.raises(AuthorityRefusal) as excinfo:
            _skill_directive("no-such-skill", "", "route-1")
    assert excinfo.value.reason == "unsupported_command"
