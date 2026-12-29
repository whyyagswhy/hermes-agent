"""A stable update fetches the release commit and its release tag in one fetch (#178482).

The pinned release commit is fetched with ``--no-tags`` and leaves no local ref, so the
separate tag fetch afterwards re-sends the release's objects and leaves duplicate packs in
``.git/objects``. The tag refspec rides on the release fetch instead; a mirror without the
tag still updates through the plain commit fetch and the best-effort tag fetch.
"""

import subprocess

from hermes_cli import update_cmd_check


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _origin_and_checkout(tmp_path):
    origin, checkout = tmp_path / "origin", tmp_path / "checkout"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "f").write_text("1")
    _git(origin, "add", "f")
    _git(origin, "commit", "-qm", "one")
    _git(origin, "tag", "v0.22.2")
    _git(tmp_path, "clone", "-q", str(origin), str(checkout))
    (origin / "f").write_text("2")
    _git(origin, "commit", "-qam", "two")
    _git(origin, "tag", "v0.22.3")
    return origin, checkout, _git(origin, "rev-parse", "HEAD")


def _recording_fetch(checkout):
    calls = []

    def run_fetch(args):
        calls.append(list(args))
        return subprocess.run(["git", *args], cwd=checkout, capture_output=True, text=True, check=False)

    return calls, run_fetch


def test_release_fetch_carries_the_release_tag_in_one_fetch(tmp_path):
    _, checkout, release = _origin_and_checkout(tmp_path)
    calls, run_fetch = _recording_fetch(checkout)

    result = update_cmd_check.fetch_release_source(["git"], checkout, {"release_tag": "v0.22.3"}, release, run_fetch)

    assert result.returncode == 0
    assert len(calls) == 1, calls
    assert release in calls[0]
    assert "refs/tags/v0.22.3:refs/tags/v0.22.3" in calls[0]
    assert _git(checkout, "rev-parse", "v0.22.3") == release


def test_an_origin_without_the_release_tag_still_fetches_the_commit(tmp_path, capsys):
    origin, checkout, release = _origin_and_checkout(tmp_path)
    _git(origin, "tag", "-d", "v0.22.3")
    calls, run_fetch = _recording_fetch(checkout)

    result = update_cmd_check.fetch_release_source(["git"], checkout, {"release_tag": "v0.22.3"}, release, run_fetch)
    update_cmd_check.fetch_release_tag(["git"], checkout, {"release_tag": "v0.22.3"})

    assert result.returncode == 0
    assert calls == [
        ["fetch", "--no-tags", "origin", release, "refs/tags/v0.22.3:refs/tags/v0.22.3"],
        ["fetch", "--no-tags", "origin", release],
    ]
    assert _git(checkout, "rev-parse", release) == release
    assert "Could not fetch the v0.22.3 tag" in capsys.readouterr().out
