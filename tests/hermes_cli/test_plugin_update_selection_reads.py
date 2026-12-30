"""One plugin update resolves each staged/target selection question once, not once per consumer (#179486)."""

import pytest
import hermes_yaml as yaml

from tests.hermes_cli.plugin_worker_support import (
    plugin_world as plugin_world,  # noqa: PLC0414 -- self-alias suppresses F811 for the pytest fixture parameter
    isolated_python as isolated_python,  # noqa: PLC0414 -- same reason
)


def _selection_reads(monkeypatch):
    from pm import workspace

    reads = []
    original = workspace.enabled_plugin_dirs

    def counting(*args, **kwargs):
        reads.append(kwargs.get("staged") or kwargs.get("installing"))
        return original(*args, **kwargs)

    monkeypatch.setattr(workspace, "enabled_plugin_dirs", counting)
    return reads


def _trees(world, *, target_kind="standalone", staged_kind="standalone", staged_deps=""):
    target = world.home / "plugins" / "switcher"
    staged = world.root / "stage" / "switcher"
    for tree, kind, deps in (
        (target, target_kind, ""),
        (staged, staged_kind, staged_deps),
    ):
        tree.mkdir(parents=True)
        (tree / "plugin.yaml").write_text(
            f"name: switcher\nkind: {kind}\n{deps}", encoding="utf-8")
        (tree / "__init__.py").write_text("", encoding="utf-8")
    return target, staged


def test_active_update_reads_the_selection_once_per_staged_and_target_tree(plugin_world, monkeypatch):
    from hermes_cli.plugins_transaction import _refresh_declared_dependencies

    world = plugin_world
    (world.home / "config.yaml").write_text(
        yaml.safe_dump({"plugins": {"enabled": ["switcher"], "disabled": []}}), encoding="utf-8")
    target, staged = _trees(world)

    reads = _selection_reads(monkeypatch)
    _refresh_declared_dependencies(target, staged, {"name": "switcher"}, interactive=False)

    assert len(reads) == 2, reads


def test_update_turning_a_model_provider_on_reads_the_selection_once_per_tree(plugin_world, monkeypatch):
    from hermes_cli import plugins_cmd
    from hermes_cli.plugins_transaction import _refresh_declared_dependencies

    world = plugin_world
    (world.home / "config.yaml").write_text(
        yaml.safe_dump({"plugins": {"enabled": [], "disabled": []}}), encoding="utf-8")
    target, staged = _trees(world, staged_kind="model-provider")

    reads = _selection_reads(monkeypatch)
    monkeypatch.setattr(plugins_cmd, "_is_tty", lambda: False)
    with pytest.raises(plugins_cmd.PluginOperationError, match="declares kind: model-provider"):
        _refresh_declared_dependencies(target, staged, {"name": "switcher"}, interactive=False)

    assert len(reads) == 2, reads


def test_update_with_new_python_dependencies_reads_the_selection_once_per_tree(plugin_world, monkeypatch):
    from hermes_cli import plugins_cmd
    from hermes_cli.plugins_transaction import _refresh_declared_dependencies

    world = plugin_world
    (world.home / "config.yaml").write_text(
        yaml.safe_dump({"plugins": {"enabled": ["switcher"], "disabled": []}}), encoding="utf-8")
    target, staged = _trees(world, staged_deps="python_dependencies: [kind-switch-dep==1]\n")

    reads = _selection_reads(monkeypatch)
    with pytest.raises(plugins_cmd.PluginOperationError, match="new Python dependencies"):
        _refresh_declared_dependencies(target, staged, {"name": "switcher"}, interactive=False)

    assert len(reads) == 2, reads
