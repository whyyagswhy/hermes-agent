"""Preferred ssh executable for gateway and CLI spawns.

Desktop resolves its own Windows ssh spawns as ``desktop.ssh_path``, then the in-box
System32 OpenSSH, then Git for Windows' bundled ``usr\\bin\\ssh.exe``, then PATH (#103288).
The gateway and CLI resolve here with the same order, because a Windows PATH where Git's
``usr\\bin`` precedes ``System32\\OpenSSH`` otherwise picks Git's MSYS ssh for gateway
connections (the group-chat preflight then fails, #179708).
"""

from __future__ import annotations

import os
import re
import sys
from typing import Callable, Mapping


def _windows_system_dir(env: Mapping[str, str]) -> str:
    return os.path.join(env.get("SystemRoot") or env.get("windir") or r"C:\Windows", "System32")


def _version_key(name: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", name))


def _versioned_dirs(root: str, prefix: str, listdir: Callable[[str], list[str]]) -> list[str]:
    try:
        names = listdir(root)
    except OSError:
        return []
    return [
        os.path.join(root, name)
        for name in sorted((n for n in names if n.startswith(prefix)), key=_version_key, reverse=True)
    ]


def windows_ssh_candidates(
    env: Mapping[str, str], system_dir: str, *, listdir: Callable[[str], list[str]] = os.listdir
) -> tuple[str, ...]:
    """Windows ssh candidates in preference order: in-box OpenSSH, then Git for Windows."""
    local = env.get("LOCALAPPDATA", "")
    roots: list[str] = []
    if local:
        tools = os.path.join(local, "hermes", "tools")
        roots += _versioned_dirs(tools, "git-", listdir)
        roots.append(os.path.join(local, "hermes", "git"))
        ugit = os.path.join(local, "UGit")
        roots += [
            os.path.join(app, "resources", "app", "git")
            for app in _versioned_dirs(ugit, "app-", listdir)
        ]
    roots.append(os.path.join(env.get("ProgramFiles", r"C:\Program Files"), "Git"))
    roots.append(os.path.join(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Git"))
    if local:
        roots.append(os.path.join(local, "Programs", "Git"))
    return (
        os.path.join(system_dir, "OpenSSH", "ssh.exe"),
        *(os.path.join(root, "usr", "bin", "ssh.exe") for root in roots),
    )


def resolve_windows_ssh(
    *,
    override: str = "",
    env: Mapping[str, str] | None = None,
    exists: Callable[[str], bool] = os.path.isfile,
    system_dir: str | None = None,
    listdir: Callable[[str], list[str]] = os.listdir,
) -> str | None:
    """An explicit override verbatim, else the first present candidate, else None (PATH)."""
    explicit = override.strip()
    if explicit:
        return explicit
    env = os.environ if env is None else env
    system_dir = system_dir or _windows_system_dir(env)
    return next((c for c in windows_ssh_candidates(env, system_dir, listdir=listdir) if exists(c)), None)


def resolve_ssh_executable(*, override: str = "") -> str | None:
    """The ssh client Hermes should spawn, or None when none is installed."""
    from hermes_platform.resolver import locate_command

    if sys.platform == "win32":
        resolved = resolve_windows_ssh(override=override)
        if resolved:
            return resolved
    found = locate_command("ssh").command
    return found[0] if found else None
