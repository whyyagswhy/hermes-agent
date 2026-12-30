"""Windows ssh resolution order shared with Desktop (#179708, #103288)."""

from __future__ import annotations

import os

from hermes_platform.resolver.ssh import (
    resolve_ssh_executable,
    resolve_windows_ssh,
    windows_ssh_candidates,
)


def _env(root):
    return {
        "SystemRoot": str(root / "Windows"),
        "ProgramFiles": str(root / "Program Files"),
        "ProgramFiles(x86)": str(root / "Program Files (x86)"),
        "LOCALAPPDATA": str(root / "Local"),
    }


def test_candidates_start_with_inbox_openssh_then_git_for_windows(tmp_path):
    env = _env(tmp_path)
    system_dir = os.path.join(env["SystemRoot"], "System32")
    candidates = windows_ssh_candidates(env, system_dir)

    assert candidates[0] == os.path.join(system_dir, "OpenSSH", "ssh.exe")
    assert os.path.join(env["ProgramFiles"], "Git", "usr", "bin", "ssh.exe") in candidates
    assert os.path.join(env["LOCALAPPDATA"], "hermes", "git", "usr", "bin", "ssh.exe") == candidates[1]


def test_explicit_override_wins_verbatim_even_when_missing(tmp_path):
    env = _env(tmp_path)

    assert resolve_windows_ssh(override=r"  D:\tools\ssh.exe  ", env=env, exists=lambda _: False) == (
        r"D:\tools\ssh.exe"
    )


def test_inbox_openssh_is_preferred_over_git(tmp_path):
    env = _env(tmp_path)
    system_dir = os.path.join(env["SystemRoot"], "System32")
    inbox = os.path.join(system_dir, "OpenSSH", "ssh.exe")
    git_ssh = os.path.join(env["ProgramFiles"], "Git", "usr", "bin", "ssh.exe")

    assert resolve_windows_ssh(env=env, exists=lambda p: p in {inbox, git_ssh}, system_dir=system_dir) == inbox


def test_git_for_windows_is_the_fallback_when_inbox_is_missing(tmp_path):
    env = _env(tmp_path)
    system_dir = os.path.join(env["SystemRoot"], "System32")
    git_ssh = os.path.join(env["ProgramFiles"], "Git", "usr", "bin", "ssh.exe")

    assert resolve_windows_ssh(env=env, exists=lambda p: p == git_ssh, system_dir=system_dir) == git_ssh


def test_no_candidate_returns_none_for_path_fallback(tmp_path):
    assert resolve_windows_ssh(env=_env(tmp_path), exists=lambda _: False) is None


def test_managed_tools_git_is_preferred_newest_first(tmp_path):
    env = _env(tmp_path)
    tools = os.path.join(env["LOCALAPPDATA"], "hermes", "tools")
    system_dir = os.path.join(env["SystemRoot"], "System32")
    newer = os.path.join(tools, "git-2.56.10-win32-x64", "usr", "bin", "ssh.exe")
    older = os.path.join(tools, "git-2.56.9-win32-x64", "usr", "bin", "ssh.exe")

    def listdir(path):
        if path == tools:
            return ["git-2.56.9-win32-x64", "git-2.56.10-win32-x64"]
        raise OSError(path)

    assert resolve_windows_ssh(
        env=env, exists=lambda p: p in {newer, older}, system_dir=system_dir, listdir=listdir
    ) == newer


def test_ssh_executable_off_windows_uses_path_lookup(monkeypatch):
    monkeypatch.setattr("hermes_platform.resolver.locate_command", lambda name: type(
        "R", (), {"command": ("/usr/bin/ssh",)})())

    assert resolve_ssh_executable() == "/usr/bin/ssh"
