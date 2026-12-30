"""Explicit docker_volumes bind sources must not be left for Docker to auto-create.

Docker's ``-v`` creates a missing host bind source as a root-owned directory on the
daemon host; a destination that expects a file then fails with exit 125 and the
directory stays behind (#179472). The automatically generated mounts already skip a
missing source with a warning, so user-configured mounts do the same.
"""

import logging

import pytest

from terminal_backends.docker import DockerEnvironment


@pytest.fixture(autouse=True)
def _local_docker_daemon(monkeypatch):
    for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "CONTAINER_HOST"):
        monkeypatch.delenv(name, raising=False)


def _volume_args(volumes, cwd=""):
    env = object.__new__(DockerEnvironment)
    env._persistent = False
    volume_args, _writable = DockerEnvironment._mount_args(env, volumes, cwd, False, "t")
    return volume_args


def _specs(volume_args):
    return [arg for arg in volume_args if arg != "-v"]


def test_existing_bind_source_is_kept(tmp_path):
    source = tmp_path / "data"
    source.mkdir()
    specs = _specs(_volume_args([f"{source}:/data:ro"]))
    assert f"{source}:/data:ro" in specs


def test_missing_bind_source_is_skipped_with_a_warning(tmp_path, caplog):
    missing = tmp_path / "gone" / "example.json"
    caplog.set_level(logging.WARNING, logger="terminal_backends.docker")
    specs = _specs(_volume_args([f"{missing}:/tmp/example.json:ro"]))
    assert specs == []
    assert str(missing) in caplog.text


def test_named_volume_is_left_for_docker():
    specs = _specs(_volume_args(["myvol:/data"]))
    assert "myvol:/data" in specs


@pytest.mark.parametrize(
    "name,value",
    [
        ("DOCKER_HOST", "ssh://user@remote-host"),
        ("DOCKER_CONTEXT", "remote-context"),
        ("CONTAINER_HOST", "unix:///run/podman/podman.sock"),
    ],
)
def test_missing_source_is_kept_for_a_remote_docker_daemon(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    specs = _specs(_volume_args(["/nonexistent/on/remote:/data"]))
    assert "/nonexistent/on/remote:/data" in specs


def test_missing_source_is_kept_when_docker_env_targets_a_remote_daemon():
    env = object.__new__(DockerEnvironment)
    env._persistent = False
    env._env = {"DOCKER_HOST": "tcp://remote-host:2375"}
    volume_args, _writable = DockerEnvironment._mount_args(
        env, ["/nonexistent/on/remote:/data"], "", False, "t")
    assert "/nonexistent/on/remote:/data" in _specs(volume_args)
