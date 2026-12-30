"""Windows ssh client resolution for gateway SSH connections.

Regression for #179708: on a Windows host whose PATH puts Git for Windows' MSYS ssh.exe
ahead of the in-box OpenSSH, gateway SSH connections and the group-chat preflight spawned
the bundled copy and failed. The gateway resolver now follows the same order as Desktop:
desktop.ssh_path, then %SystemRoot%\\System32\\OpenSSH, then Git for Windows, then PATH.
"""

from __future__ import annotations

import sys

from hermes_platform.resolver.core import Candidate, Resolution


def _path_resolution(path: str | None) -> Resolution:
    if not path:
        return Resolution("missing")
    return Resolution("path_executable", (Candidate(path, "PATH", True),))


def _simulate_windows(monkeypatch, tmp_path, *, path_ssh: str | None, system_root=None):
    monkeypatch.setattr(sys, "platform", "win32")
    lookup = lambda *args, **kwargs: _path_resolution(path_ssh)
    monkeypatch.setattr("hermes_platform.resolver.locate_command", lookup)
    monkeypatch.setattr("hermes_platform.resolver.core.locate_command", lookup)
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    if system_root is not None:
        monkeypatch.setenv("SystemRoot", str(system_root))
        monkeypatch.delenv("windir", raising=False)


def test_windows_prefers_inbox_openssh_over_git_on_path(monkeypatch, tmp_path):
    windows = tmp_path / "Windows"
    inbox = windows / "System32" / "OpenSSH" / "ssh.exe"
    inbox.parent.mkdir(parents=True)
    inbox.write_text("")
    _simulate_windows(
        monkeypatch, tmp_path, path_ssh=r"C:\Program Files\Git\usr\bin\ssh.exe", system_root=windows
    )

    from hermes_cli.gateway_connections_ssh_transport import resolve_ssh_binary

    assert resolve_ssh_binary() == str(inbox)


def test_windows_falls_back_to_git_ssh_when_inbox_openssh_is_missing(monkeypatch, tmp_path):
    program_files = tmp_path / "Program Files"
    git_ssh = program_files / "Git" / "usr" / "bin" / "ssh.exe"
    git_ssh.parent.mkdir(parents=True)
    git_ssh.write_text("")
    _simulate_windows(monkeypatch, tmp_path, path_ssh="ssh", system_root=tmp_path / "Windows")
    monkeypatch.setenv("ProgramFiles", str(program_files))

    from hermes_cli.gateway_connections_ssh_transport import resolve_ssh_binary

    assert resolve_ssh_binary() == str(git_ssh)


def test_windows_honors_desktop_ssh_path_override(monkeypatch, tmp_path):
    _simulate_windows(monkeypatch, tmp_path, path_ssh="ssh", system_root=tmp_path / "Windows")
    monkeypatch.setattr(
        "hermes_cli.config.load_config",
        lambda: {"desktop": {"ssh_path": r"D:\tools\ssh.exe"}},
    )

    from hermes_cli.gateway_connections_ssh_transport import resolve_ssh_binary

    assert resolve_ssh_binary() == r"D:\tools\ssh.exe"


def test_windows_falls_back_to_path_when_no_candidate_exists(monkeypatch, tmp_path):
    _simulate_windows(
        monkeypatch, tmp_path, path_ssh=r"C:\Tools\ssh.exe", system_root=tmp_path / "Windows"
    )

    from hermes_cli.gateway_connections_ssh_transport import resolve_ssh_binary

    assert resolve_ssh_binary() == r"C:\Tools\ssh.exe"
