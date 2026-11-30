"""The rules of the two publishing doors, as part of the standing gate.

The doors are scripts/b2_publish.py (Bridge-2's essays, unattended) and scripts/publish_post.py
(Konrad Odell's posts). Each rule has one check in scripts/door_checks.py, which runs a made-up
post through the real door on a scratch copy of the site: its own remote, inbox, deny list and
clock, and a recorder where the chat would be. `uv run scripts/b2_publish.py --selftest` runs the
same checks on the publisher's host.

Nothing here needs the network, the gitleaks binary, the real deny list or Bridge-2's folders.
A stand-in takes the place of gitleaks; one test runs the real binary and is skipped where it
is not installed.

These tests are marked `doors`. When a door runs the gate on a tree it leaves them out, because
they would start the doors again; the gate a person or the host's build runs includes them.
`uv run pytest -m "not doors and not migration"` is the quick gate for work that does not touch publishing.
"""

from __future__ import annotations

import dataclasses
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import b2_publish  # noqa: E402
import door_checks  # noqa: E402
import release as rel  # noqa: E402

pytestmark = pytest.mark.doors


def make(**how) -> door_checks.Scratch:
    return door_checks.Scratch(**how)


@pytest.mark.parametrize("check", door_checks.CHECKS, ids=lambda check: check.__name__)
def test_door_rule(check):
    check(make)


def test_the_checks_cover_both_doors():
    names = {check.__name__ for check in door_checks.CHECKS}
    assert len(names) == len(door_checks.CHECKS) == len(door_checks.BRIDGE_2_CHECKS) + len(door_checks.HIS_CHECKS)
    assert door_checks.BRIDGE_2_CHECKS and door_checks.HIS_CHECKS


def test_the_checks_on_the_full_site_take_no_name_for_granted():
    """The host's build runs these checks on the real records. A real essay named one-more, a-post-of-his or
    dead-link (accepted by a door, since no rule stops it) made three of them fail and the build with them, so
    nothing could be deployed. The full site the checks start from holds an essay of each of those names, and
    each check asks Scratch.free for a name that is not taken."""
    import inspect
    scratch = make(full=True)
    for slug in door_checks.DECOYS:
        assert scratch.on_master(f"content/posts/{slug}.md") is not None, slug
        assert scratch.free(slug) == f"{slug}-2"
    full_site = [check for check in door_checks.CHECKS if "full=True" in inspect.getsource(check)]
    assert len(full_site) == 3, [check.__name__ for check in full_site]
    for check in full_site:
        source = inspect.getsource(check)
        asked = re.findall(r'free\("([a-z-]+)"\)', source)
        assert asked and set(asked) <= set(door_checks.DECOYS), (check.__name__, asked)
        for slug in door_checks.DECOYS:
            for found in re.finditer(rf'"{slug}[^"]*"', source):
                assert source[found.start() - 5:found.start()] == "free(", (check.__name__, found.group(0))


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed here")
def test_the_real_gitleaks_catches_a_token_in_the_source_and_in_what_the_build_adds():
    def real(**how) -> door_checks.Scratch:
        return door_checks.Scratch(gitleaks=rel.gitleaks_scan, **how)

    door_checks.source_scan_catches_what_it_caught_before(real)
    door_checks.gitleaks_reads_what_the_build_adds(real)


def test_a_gitleaks_that_cannot_run_parks_the_run_and_publishes_nothing(tmp_path, monkeypatch):
    """Fail closed, and not at the essay's fault: where the binary is missing (a cron PATH without it), the scan cannot
    say anything about the drop, so the run is parked with the drop where it is, Konrad is told once, and nothing is
    rejected. It was rejected, with the reason "gitleaks failed to run", which told the agent to fix an essay that was fine."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "git").symlink_to(shutil.which("git"))
    path = os.environ["PATH"]
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))   # git, and no gitleaks
    (tmp_path / "x.md").write_text("words\n")
    with pytest.raises(rel.Parked) as parked:
        rel.gitleaks_scan(tmp_path, "source")
    assert parked.value.kind == "gitleaks" and "cannot be run" in parked.value.message, parked.value.message
    scratch = make(gitleaks=rel.gitleaks_scan)
    drop = scratch.drop("a-new-essay.md")
    assert scratch.run() == 1
    assert drop.is_file() and not scratch.folders.rejected.exists() and scratch.commits() == 1
    assert len(scratch.said) == 1 and scratch.said[0].startswith("[site-publisher] PARKED a-new-essay.md: not published, and the essay is not at fault")
    assert scratch.run() == 1 and len(scratch.said) == 1, "said once"
    monkeypatch.setenv("PATH", path)
    if shutil.which("gitleaks") is not None:   # the standing gate runs where there is none (Cloudflare's image): it can only be parked there
        assert scratch.run() == 0 and scratch.on_master("content/posts/a-new-essay.md") is not None


def test_the_secret_scan_is_told_to_read_a_line_that_asks_to_be_skipped(monkeypatch):
    """gitleaks skips any line that carries `gitleaks:allow`, and a drop can write that on the line with its token. The
    scan must not honour it: the argument that says so is always passed (this test needs no gitleaks binary)."""
    seen = []

    def fake(argv, **how):
        seen.append(argv)
        Path(argv[argv.index("-r") + 1]).write_text("[]")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(rel.subprocess, "run", fake)
    assert rel.gitleaks_scan(Path("."), "source") == []
    assert seen and "--ignore-gitleaks-allow" in seen[0], seen


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed here")
@pytest.mark.parametrize("line", ["The key is {t} ok. gitleaks:allow", "{t} <!-- gitleaks:allow -->", "export GH={t} # gitleaks:allow"])
def test_the_real_gitleaks_still_finds_a_token_on_a_line_that_says_allow(tmp_path, line):
    (tmp_path / "x.md").write_text(line.format(t=door_checks.token()) + "\n")
    assert rel.gitleaks_scan(tmp_path, "source") == ["source: gitleaks github-pat in x.md:1"]


@pytest.mark.parametrize("contents", [None, "", "# only a comment\n\n   \n", "\ufeff# a byte order mark and nothing else\r\n"])
def test_a_deny_list_that_is_missing_or_has_no_term_parks_the_run(contents):
    """A list with no term in it allowed everything, and a missing one stopped the cron run with a line in its log and
    nothing in the chat. Both are now a parked run: nothing is published, the drop stays, Konrad is told once."""
    scratch = make()
    if contents is None:
        scratch.settings.deny_file.unlink()
    else:
        scratch.settings.deny_file.write_text(contents)
    drop = scratch.drop("a-new-essay.md", "The zebrafish lives at Plantedname.\n")
    assert scratch.run() == 1
    assert drop.is_file() and not scratch.folders.rejected.exists() and scratch.commits() == 1
    assert len(scratch.said) == 1 and "PARKED the deny list" in scratch.said[0] and str(scratch.settings.deny_file.name) in scratch.said[0], scratch.said
    assert scratch.run() == 1 and len(scratch.said) == 1, "said once"
    scratch.settings.deny_file.write_text("\n".join(door_checks.DENY) + "\n")
    assert scratch.run() == 1 and "deny-term" in scratch.reasons("a-new-essay.md")


def test_what_is_staged_is_compared_with_what_was_built(tmp_path):
    """release.staged_differs names every file of the post that git has not staged as it was built:
    one that is missing from the index, one that is only in the index, and one with other bytes."""
    repo, tree = tmp_path / "repo", tmp_path / "tree"
    for folder in (repo, tree):
        (folder / "static/blog/x/out").mkdir(parents=True)
        (folder / "content/posts").mkdir(parents=True)
        (folder / "content/posts/x.md").write_text("the record\n")
        (folder / "static/blog/x/kept.png").write_bytes(b"kept")
        (folder / "static/blog/x/out/left-out.png").write_bytes(b"left out")
    (repo / "static/blog/x/only-staged.png").write_bytes(b"not in the tree that was built")
    (repo / "static/blog/x/kept.png").write_bytes(b"other bytes")
    (repo / ".gitignore").write_text("out/\n")
    rel.sh(["git", "init", "-q"], cwd=repo)
    files = ["content/posts/x.md", "static/blog/x"]
    rel.sh(["git", "add", "--all", "--", *files], cwd=repo)      # without --force: out/ is left out
    assert rel.staged_differs(repo, tree, files) == [
        "static/blog/x/kept.png", "static/blog/x/only-staged.png", "static/blog/x/out/left-out.png"]
    (repo / "static/blog/x/only-staged.png").unlink()
    (repo / "static/blog/x/kept.png").write_bytes(b"kept")
    rel.sh(["git", "add", "--force", "--all", "--", *files], cwd=repo)
    assert rel.staged_differs(repo, tree, files) == []


def test_no_setting_has_a_default():
    """A test, a dry run or a proof has to name every folder, the remote, the chat hook and the deny
    list itself. Leaving one out is an error, never a quiet use of the real one."""
    for kind in (rel.Settings, b2_publish.Folders):
        for item in dataclasses.fields(kind):
            assert item.default is dataclasses.MISSING and item.default_factory is dataclasses.MISSING, f"{kind.__name__}.{item.name}"
    with pytest.raises(TypeError):
        rel.Settings(site_dir=Path("x"))


def test_a_scratch_set_up_points_nowhere_real():
    scratch = make()
    room = door_checks.room()
    paths = [scratch.settings.site_dir, scratch.settings.deny_file, scratch.settings.state_file, Path(scratch.settings.remote),
             scratch.folders.inbox, scratch.folders.published, scratch.folders.rejected, scratch.folders.lock]
    assert all(room in path.parents for path in paths), paths
    assert scratch.settings.site_url == "https://site.test"
    scratch.settings.chat("to the recorder")
    assert scratch.said == ["to the recorder"]
    assert scratch.settings.push.__self__ is scratch and scratch.settings.wait_live.__self__ is scratch


def test_the_real_settings_come_from_the_environment(tmp_path):
    """Every path, the remote, the site address and the chat hook can be pointed elsewhere without
    changing the code. Nothing is opened or created by reading them."""
    env = {
        "SITE_PUBLISH_SITE_DIR": str(tmp_path / "clone"), "SITE_PUBLISH_REMOTE": str(tmp_path / "remote.git"),
        "SITE_PUBLISH_BRANCH": "trial", "SITE_PUBLISH_SITE_URL": "https://site.test",
        "SITE_PUBLISH_DENY_FILE": str(tmp_path / "deny.txt"), "SITE_PUBLISH_STATE_FILE": str(tmp_path / "state.json"),
        "SITE_PUBLISH_CHAT_URL": f"file:{tmp_path / 'chat.txt'}", "SITE_PUBLISH_INBOX": str(tmp_path / "inbox"),
        "SITE_PUBLISH_LOCK": str(tmp_path / "lock"),
    }
    settings, folders = rel.Settings.real(env), b2_publish.Folders.real(env)
    assert (settings.site_dir, settings.remote, settings.branch, settings.site_url, settings.deny_file, settings.state_file) == (
        tmp_path / "clone", str(tmp_path / "remote.git"), "trial", "https://site.test", tmp_path / "deny.txt", tmp_path / "state.json")
    assert (folders.inbox, folders.published, folders.rejected, folders.lock) == (
        tmp_path / "inbox", tmp_path / "inbox" / "published", tmp_path / "inbox" / "rejected", tmp_path / "lock")
    assert list(tmp_path.iterdir()) == []
    settings.chat("one line")
    assert (tmp_path / "chat.txt").read_text() == "one line\n"
    # with nothing set, the values are the ones the publisher has always used
    real, real_folders = rel.Settings.real({}), b2_publish.Folders.real({})
    home = Path.home()
    assert real.site_dir == home / "src/konradish.github.io-publish"
    assert real.remote == "https://github.com/konradish/konradish.github.io.git" and real.branch == "master"
    assert real.site_url == "https://konradodell.com"
    assert real.deny_file == home / ".config/site-publish/deny-terms.txt"
    assert real_folders.inbox == home / "bridge-container/home/output/publish"
    assert real_folders.lock == home / ".config/site-publish/.lock"
    assert real_folders.settle == b2_publish.SETTLE == 60
    assert (real.push, real.wait_live, real.gate, real.gitleaks) == (rel.git_push, rel.wait_until_live, rel.run_gate, rel.gitleaks_scan)


def test_a_misspelled_setting_stops_the_run(tmp_path):
    """Each setting falls back to its real value when its name is absent from the environment. A name
    that is nearly right would do the same without a word, so it stops the run instead."""
    for kind in (rel.Settings, b2_publish.Folders):
        with pytest.raises(SystemExit) as stopped:
            kind.real({"SITE_PUBLISH_INBOX": str(tmp_path / "inbox"), "SITE_PUBLISH_SITE_DIRECTORY": str(tmp_path / "clone")})
        assert "unknown name in the environment: SITE_PUBLISH_SITE_DIRECTORY." in str(stopped.value)
        kind.real({"SITE_PUBLISH_INBOX": str(tmp_path / "inbox"), "SITE_PUBLISHER": "another program's name"})
    # the list is the names the two files read, no more and no fewer
    code = (ROOT / "scripts/release.py").read_text() + (ROOT / "scripts/b2_publish.py").read_text()
    read = set(re.findall(r'env\.get\("(SITE_PUBLISH_[A-Z_]+)"', code))
    assert read == set(rel.ENV_NAMES) and len(rel.ENV_NAMES) == len(set(rel.ENV_NAMES))


def test_the_gate_a_door_runs_leaves_out_the_door_tests_and_the_migration_proof():
    assert rel.GATE[:2] == ["-m", "pytest"]
    assert rel.GATE[rel.GATE.index("-m", 2) + 1] == "not migration and not doors"
    assert "--ignore=tests/test_migration.py" in rel.GATE


def test_a_gate_failure_says_what_failed(tmp_path):
    """The line a door reports for a failed gate ends with the test's own message. pytest cuts its
    summary to the width of the terminal, which without one is 80 columns: the reason was lost."""
    reason = "two pages share a title, and this sentence is longer than a line of eighty columns has room for"
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_one.py").write_text(f"def test_the_site_is_whole():\n    assert 1 == 2, {reason!r}\n")
    assert rel.run_gate(tmp_path) == [f"FAILED tests/test_one.py::test_the_site_is_whole - AssertionError: {reason}"]
    (tmp_path / "tests" / "test_one.py").write_text("def test_the_site_is_whole():\n    assert 1 == 1\n")
    assert rel.run_gate(tmp_path) == []


def test_a_message_is_one_line():
    """What git or a parser says in several lines is one reason, one log line and one chat line."""
    refused = rel.Refused(["frontmatter: while parsing\n  in line 1:\n    title: [unclosed\n", "second  reason"])
    assert refused.reasons == ["frontmatter: while parsing in line 1: title: [unclosed", "second  reason"]
    parked = rel.Parked("git", "commit or push failed: rc=1: The following paths are ignored\nstatic/blog/build\r\nhint: Use -f")
    assert parked.message == "commit or push failed: rc=1: The following paths are ignored static/blog/build hint: Use -f"
    assert str(parked) == parked.message


def test_a_picture_with_a_name_that_is_not_text_is_refused_and_the_agent_is_told():
    """A picture named in Latin-1 bytes (cafe with an e-acute as one byte) could not be written to a reason file: the drop was
    moved to rejected/ and then the run stopped with an error, so Bridge-2 got no reason and no chat line."""
    scratch = make()
    drop = scratch.drop("a-new-essay.md")
    pictures = scratch.inbox / "a-new-essay"
    pictures.mkdir()
    (pictures / os.fsdecode(b"caf\xe9.png")).write_bytes(b"x")
    assert scratch.run() == 1      # a refusal is 1
    assert not drop.exists() and scratch.commits() == 1
    assert len(scratch.said) == 1 and scratch.said[0].startswith("[site-publisher] REJECTED a-new-essay.md: 1 reason(s). Reasons in "), scratch.said
    (reason,) = sorted(scratch.folders.rejected.glob("*.reason.txt"))
    assert "caf?.png is not a picture this site publishes" in reason.read_text(encoding="utf-8"), reason.read_text()


def test_a_reason_that_cannot_be_written_still_tells_the_agent(monkeypatch):
    scratch = make()
    scratch.drop("a-new-essay.md", title="")
    monkeypatch.setattr(b2_publish.Inbox, "write_reason", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    assert scratch.run() == 1
    assert len(scratch.said) == 1 and "reason file could not be written" in scratch.said[0] and scratch.said[0].startswith("[site-publisher] REJECTED"), scratch.said
