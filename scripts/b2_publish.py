#!/usr/bin/env python3
"""
b2_publish.py -- the Bridge-2 door: host-side publisher for Bridge-2 essays.

Bridge-2 (jailed, no git, no network) drops a finished essay as Markdown into
    ~/bridge-container/home/output/publish/<slug>.md
with front matter (title, date, tags, excerpt; optional slug and hero).
Images go in a sibling folder named after the slug.

This script runs from the HOST cron, from the publisher's own clone of the site. For each
inbox file it:
  1. parses the front matter and refuses anything malformed
  2. scans the Markdown for secrets (gitleaks) and PII (regexes + an out-of-repo deny list)
  3. writes the record as author bridge-2, whatever the file says, and stamps the time itself
  4. builds master alone and master plus the essay, and scans what the second build adds
  5. refuses an essay that would change anything but its own files and the lists of posts
  6. commits as Bridge-2, pushes master, and waits until the page answers
  7. moves the source to publish/published/ (or publish/rejected/ with a .reason.txt)
  8. posts one line to the #bridge chat channel

The steps from 3 on are scripts/release.py, which the door for Konrad Odell's posts shares.

A slug that is new is announced PUBLISHED. A slug that is already a Bridge-2 essay is a
revision: UPDATED when the site would change, SKIP (no commit, no announcement) when it
would not. A slug that is one of Konrad Odell's posts, or a name the site uses, is refused.

The inbox belongs to a jailed agent, so the door never follows a symbolic link in it: not the
dropped file, not a file in its image folder, not the folders it moves things into. It opens
the inbox, published/ and rejected/ once, each without following a link, and works through
those handles (class Inbox). It reads only a drop named <slug>.md; a file with any other name
is moved to rejected/ under a name the door chooses, and no path is ever made from a name the
agent wrote. A reason file is made new, so it cannot be written through a link. The door
scans and publishes its own copy of the image folder, taken once.

Fail closed: any scanner hit, any parse error, any build stop the essay causes -> rejected,
nothing pushed. When the site itself is broken, or git or the network fails, the essay is not
at fault: it stays in the inbox (PARKED), Konrad is told once, and the next run tries again.
Before a push the essay is written into the state file beside the deny list. A run that stops
after the push (a kill, a restart, the wait running out) is finished by the next run, which
finds the essay on master, waits for its page and announces it once.
The deny list lives OUTSIDE every git repo on purpose (it is itself PII):
    ~/.config/site-publish/deny-terms.txt   (one term per line, # comments)

Usage:
    uv run scripts/b2_publish.py            # process the inbox
    uv run scripts/b2_publish.py --dry-run  # everything but commit, push, wait and announce
    uv run scripts/b2_publish.py --selftest # every rule, on made-up essays in scratch folders

A dry run moves nothing, writes no state and says nothing in the chat. It does bring the
publisher's own clone to origin/master (making it on a first run), as every run does.

Every folder, the remote, the site address, the chat hook and the deny list can be pointed
elsewhere with SITE_PUBLISH_* environment variables: see Folders.real and release.Settings.real.
A name that is absent leaves the real value in place; a name that nothing reads stops the run.
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import hashlib
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release as rel  # noqa: E402
from release import Door, Outcome, Parked, Refused, Settings, Source, sh  # noqa: E402

HOME = Path.home()
AUTHOR = ("Bridge-2", "bridge-2@konradodell.com")
# A file that was written in the last minute may be half written, and a half essay would be published as the essay and
# the whole one dropped over it as a revision. It is read on a later run. Cron runs every fifteen minutes.
SETTLE = 60


def commit_message(source: Source, new: bool) -> str:
    return (f"Bridge-2 essay{'' if new else ' update'}: {rel.for_a_commit(source.title)}\n\n"
            "Published by scripts/b2_publish.py after gitleaks + PII scan.")


DOOR = Door(author="bridge-2", committer=AUTHOR, message=commit_message, pii=True, scanned=True,
            code=("build.py", "charts.py", "scripts/release.py", "scripts/b2_publish.py"))


@dataclass
class Folders:
    """Where Bridge-2 drops essays, and where they go afterwards. No defaults, as in Settings."""
    inbox: Path
    published: Path
    rejected: Path
    lock: Path
    settle: float       # seconds a drop must have gone unwritten before it is read: the agent may be writing it now

    @classmethod
    def real(cls, env: dict[str, str] | None = None) -> "Folders":
        env = os.environ if env is None else env
        rel.known_names_only(env)
        inbox = Path(env.get("SITE_PUBLISH_INBOX", HOME / "bridge-container/home/output/publish"))
        return cls(
            inbox=inbox,
            published=Path(env.get("SITE_PUBLISH_PUBLISHED", inbox / "published")),
            rejected=Path(env.get("SITE_PUBLISH_REJECTED", inbox / "rejected")),
            lock=Path(env.get("SITE_PUBLISH_LOCK", HOME / ".config/site-publish/.lock")),
            settle=SETTLE,
        )


def ensure_site_checkout(settings: Settings) -> None:
    """The publisher's own clone, brought to origin/master. A failure is git's or the network's."""
    site, branch = settings.site_dir, settings.branch
    try:
        if not (site / ".git").exists():
            site.parent.mkdir(parents=True, exist_ok=True)
            sh(["git", "clone", "-q", "--branch", branch, settings.remote, str(site)])
        if sh(["git", "remote", "get-url", "origin"], cwd=site).strip() != settings.remote:
            raise RuntimeError(f"its origin is not {settings.remote}")
        sh(["git", "fetch", "-q", "origin", branch], cwd=site)
        sh(["git", "checkout", "-q", branch], cwd=site)
        sh(["git", "reset", "-q", "--hard", f"origin/{branch}"], cwd=site)
        sh(["git", "clean", "-qfd"], cwd=site)
    except Exception as e:
        raise Parked("git", f"cannot bring the publisher's checkout to origin/{branch}: {e}") from None


def reached_master(waiting: dict, site: Path) -> bool:
    """Whether the commit that was written down before a push is in the history the checkout
    stands on. It is written before the push, so by itself it does not say the push arrived."""
    commit = str(waiting.get("commit") or "")
    if not re.fullmatch(r"[0-9a-f]{7,64}", commit):
        return False
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=site, capture_output=True).returncode == 0


# The one shape of drop name the door reads: <slug>.md. Any other name is moved aside, never read.
SAFE_DROP = re.compile(r"[a-z0-9][a-z0-9-]{2,80}\.md")
# The most a drop may hold: five times the longest essay so far (about 18,000 bytes) and more than twice the 44,000-byte
# essay the page weight limit was changed to let through. Every scan and the build read all of it, and the Markdown
# library takes minutes over a hundred thousand bytes of unfinished tags, which no pattern of ours can shorten.
MAX_DROP = 100_000
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def label(name: str) -> str:
    """A file name fit for a log line and a chat line: printable ASCII only, and not long."""
    return re.sub(r"[^ -~]", "?", name)[:100]


def door_name(name: str) -> str:
    """The name the door gives a drop whose own name it will not use: what is left of the old name
    in lower-case letters and digits, for a reader, and a hash of all of it, so that two odd names
    never meet. Always a name of the one safe shape, whatever the old one was."""
    words = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50].strip("-") or "refused"
    digest = hashlib.sha256(name.encode("utf-8", "surrogateescape")).hexdigest()[:8]
    chosen = f"{words}-{digest}.md"
    assert SAFE_DROP.fullmatch(chosen), chosen
    return chosen


def odd_folders(folders: Folders) -> list[str]:
    """The inbox, its parent and its two side folders must be real folders. A symbolic link in
    their place would have the publisher read, move and write files somewhere else on the host."""
    paths = (folders.inbox.parent, folders.inbox, folders.published, folders.rejected)
    return ["/".join(path.parts[-2:]) for path in paths if path.is_symlink() or (os.path.lexists(path) and not path.is_dir())]


def kind_in(shelf: int, name: str) -> str | None:
    """What a folder holds under a name, looked at without following a link: "folder", "other" (a file,
    a link, anything a rename replaces) or None when the name is free."""
    try:
        mode = os.lstat(name, dir_fd=shelf).st_mode
    except FileNotFoundError:
        return None
    return "folder" if stat.S_ISDIR(mode) else "other"


def free_name(shelf: int, name: str) -> str:
    """The name, or the first of name-2, name-3 ... that does not hold a folder. The door replaces a file
    or a link that is in the way. It does not take a folder the drop's author made apart."""
    stem, dot, ext = name.partition(".")
    for number in range(1, 100):
        candidate = name if number == 1 else f"{stem}-{number}{dot}{ext}"
        if kind_in(shelf, candidate) != "folder":
            return candidate
    raise OSError(f"{name}: ninety-nine folders of that name are in the way")


def clear(shelf: int, name: str) -> None:
    """Take a name out of a folder: a file or a link is unlinked, never followed, and a real folder is
    removed through the handle, which refuses to be led through a link inside it."""
    kind = kind_in(shelf, name)
    if kind == "folder":
        shutil.rmtree(name, dir_fd=shelf)
    elif kind is not None:
        os.unlink(name, dir_fd=shelf)


class Inbox:
    """The inbox and its two side folders, held open. Each is opened once, without following a link in
    its own name, and everything the door does to it afterwards goes through that handle and a plain
    name it was given: a swap of the path for a link, at any moment, changes nothing. The inbox belongs
    to a jailed agent; nothing here is a path made from what it wrote."""

    def __init__(self, folders: Folders, create: bool) -> None:
        self.folders = folders
        self.shelves: dict[str, int] = {}
        self.fd = self.open(folders.inbox, create, None)
        # What the door read, by the name of the drop, so that it can tell before it moves a drop away whether the
        # agent has written it again since: a fingerprint of the bytes it read, and of the image folder it copied
        # (None when there was none).
        self.read_of: dict[str, tuple[int, str]] = {}
        self.folder_of: dict[str, str | None] = {}
        self.left: dict[str, str] = {}

    def open(self, path: Path, create: bool, parent: int | None) -> int:
        name = path.name if parent is not None else str(path)
        for attempt in (1, 2):
            try:
                return os.open(name, DIR_FLAGS, dir_fd=parent)
            except FileNotFoundError:
                if not create or attempt == 2:
                    raise
                if parent is not None:
                    os.mkdir(name, dir_fd=parent)
                else:
                    path.mkdir(parents=True, exist_ok=True)
            except OSError:
                raise Parked("folders", f"{'/'.join(path.parts[-2:])} is a symbolic link or not a folder. "
                                        "The publisher reads and writes real folders only.") from None
        raise AssertionError("unreachable")

    def close(self) -> None:
        for fd in (*self.shelves.values(), self.fd):
            os.close(fd)

    def shelf(self, kind: str) -> int:
        """The handle on published/ or rejected/, opened (and made) the first time something goes there."""
        if kind not in self.shelves:
            path = {"published": self.folders.published, "rejected": self.folders.rejected}[kind]
            self.shelves[kind] = self.open(path, True, self.fd if path.parent == self.folders.inbox else None)
        return self.shelves[kind]

    def is_shelf_name(self, name: str) -> bool:
        return any(path.parent == self.folders.inbox and path.name == name for path in (self.folders.published, self.folders.rejected))

    def names(self) -> list[str]:
        """Every entry that ends in .md in any case, of any kind and with any name, in name order. (A name in capitals is
        refused with a reason, and is not left to sit in the inbox unseen.)"""
        with os.scandir(self.fd) as entries:
            return sorted(entry.name for entry in entries if entry.name.lower().endswith(".md"))

    def quiet_for(self, name: str) -> float:
        """Seconds since this drop, or the picture folder that goes with it, was last written: the newest time of the entry,
        and of the folder named for it and what that holds directly. A link is looked at, not followed."""
        newest = os.stat(name, dir_fd=self.fd, follow_symlinks=False).st_mtime
        folder = name[:-len(".md")] if name.lower().endswith(".md") else None
        if folder and self.has_folder(folder):
            try:
                newest = max(newest, os.stat(folder, dir_fd=self.fd, follow_symlinks=False).st_mtime)
                if stat.S_ISDIR(os.lstat(folder, dir_fd=self.fd).st_mode):
                    handle = os.open(folder, DIR_FLAGS, dir_fd=self.fd)
                    try:
                        with os.scandir(handle) as inside:
                            newest = max([newest, *(entry.stat(follow_symlinks=False).st_mtime for entry in inside)])
                    finally:
                        os.close(handle)
            except OSError:
                pass
        return time.time() - newest

    def read(self, name: str, limit: int | None = None) -> bytes:
        data = rel.read_regular(name, dir_fd=self.fd, limit=limit)
        self.read_of[name] = (limit or 0, hashlib.sha256(data).hexdigest())
        return data

    def has_folder(self, name: str) -> bool:
        """A folder or a link under the name: either is an image folder that was dropped."""
        try:
            mode = os.lstat(name, dir_fd=self.fd).st_mode
        except FileNotFoundError:
            return False
        return stat.S_ISDIR(mode) or stat.S_ISLNK(mode)

    def hold_images(self, slug: str, target: Path) -> list[str]:
        self.folder_of[slug] = rel.folder_digest(slug, self.fd)
        return rel.hold_folder(slug, target, dir_fd=self.fd)

    def changed_since_read(self, name: str, slug: str | None, kind: str) -> str | None:
        """What the agent has written again since the door read it: "the file", or "the image folder" (only for a
        drop that is published, whose pictures went out with it), else None. A drop the door never read (a name it
        refused unread) has nothing to compare, and is moved as before."""
        if name not in self.read_of:
            return None
        limit, digest = self.read_of[name]
        try:
            now = hashlib.sha256(rel.read_regular(name, dir_fd=self.fd, limit=limit or None)).hexdigest()
        except OSError:
            now = None
        if now != digest:
            return "the file"
        if kind == "published" and slug and rel.folder_digest(slug, self.fd) != self.folder_of.get(slug):
            return "the image folder"
        return None

    def rename(self, name: str, shelf: int, target: str) -> None:
        try:
            os.rename(name, target, src_dir_fd=self.fd, dst_dir_fd=shelf)
        except OSError as error:
            if error.errno == errno.EXDEV:
                raise Parked("folders", "published/ and rejected/ are on another file system than the inbox. "
                                        "The publisher moves a file by renaming it, and that cannot cross file systems.") from None
            raise

    def archive(self, name: str, slug: str | None, kind: str, as_name: str | None = None) -> str | None:
        """Move the drop, and the image folder of its slug when it has one, out of the inbox into
        published/ or rejected/, and return the name the drop has there. What the shelf holds under that
        name is replaced, never written through. A link in the inbox is moved as a link.

        A drop that has been written again since the door read it (the agent may do that at any time, and a
        release takes half a minute) is not moved: what is in the inbox now was never read, scanned or published,
        and moving it to published/ would say it was. It stays, and the next run reads it like any drop. Returns
        None then, with the reason in self.left."""
        changed = self.changed_since_read(name, slug, kind)
        if changed:
            self.left[name] = changed
            return None
        shelf = self.shelf(kind)
        target = free_name(shelf, as_name or name)
        clear(shelf, target)
        self.rename(name, shelf, target)
        if slug and self.has_folder(slug) and not self.is_shelf_name(slug):
            clear(shelf, slug)
            self.rename(slug, shelf, slug)
        return target

    def write_reason(self, kind: str, name: str, text: str) -> str:
        """A reason file, made new: written under a name of its own choosing that did not exist, then
        renamed to the one it should have. A rename puts a new file in the place of a link or of an old
        reason; it never opens what was there, so no link can lead the text anywhere. Returns the name used."""
        shelf = self.shelf(kind)
        temp = f".reason-{secrets.token_hex(8)}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=shelf)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", errors="backslashreplace") as out:
                out.write(text)
            final = free_name(shelf, name)
            os.rename(temp, final, src_dir_fd=shelf, dst_dir_fd=shelf)
        except BaseException:
            try:
                os.unlink(temp, dir_fd=shelf)
            except OSError:
                pass
            raise
        return final


def left_in_place(name: str, inbox: Inbox, settings: Settings) -> None:
    settings.log(f"LEFT {label(name)}: {inbox.left[name]} was written again while the door was working on it; it stays in the "
                 "inbox, and the next run reads it as it reads any drop")


def reject(name: str, slug: str | None, reasons: list[str], inbox: Inbox, settings: Settings, dry_run: bool) -> None:
    """Refuse a drop: its file (and the image folder of its slug, when there is a slug) go to rejected/, and
    a reason file goes beside them. A name of the safe shape is kept; any other gets the door's own."""
    settings.log(f"REJECT {label(name)}: {len(reasons)} reason(s)")
    for r in reasons:
        settings.log(f"   - {r}")
    if dry_run:
        return
    moved = inbox.archive(name, slug, "rejected", name if SAFE_DROP.fullmatch(name) else door_name(name))
    if moved is None:
        left_in_place(name, inbox, settings)
        return
    try:
        reason = inbox.write_reason("rejected", moved[:-len(".md")] + ".reason.txt", "\n".join(reasons) + "\n")
        where = f"Reasons in output/publish/rejected/{reason}."
    except (OSError, ValueError) as e:
        # the drop is already in rejected/ and must not be left unsaid: the reasons are in the publisher's log
        settings.log(f"ERROR {label(name)}: the reason file could not be written: {e}")
        where = "The reason file could not be written; Konrad has the reasons in the publisher's log."
    settings.chat(f"[site-publisher] REJECTED {label(name)}: {len(reasons)} reason(s). {where} "
                  "Nothing was pushed. Fix and re-drop the file.")


def read_drop(name: str, inbox: Inbox, settings: Settings, deny_terms: list[str], hold: Path) -> Source:
    """One dropped file as a Source, after every check that needs only the file itself. `hold`
    is an empty folder of the publisher's own: the image folder is copied there once, and that
    copy is what is scanned and what is published."""
    try:
        raw = inbox.read(name, MAX_DROP)
        if len(raw) > MAX_DROP:
            raise Refused([f"the drop is longer than {MAX_DROP:,} bytes, which is the limit. The longest essay so far is about 20,000 "
                           "(a page's weight is judged after this, against its own limit)"])
        # Windows line ends become plain ones, as they did when the old publisher read the file as text; a
        # byte order mark at the start is not part of the text
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise Refused(["the drop is not UTF-8 text"]) from None
    except OSError:
        raise Refused(["the drop is not a regular file; a symbolic link is never read"]) from None
    odd = rel.control_character(text)
    if odd:
        raise Refused([f"the drop holds a control character ({odd[0]}, on line {odd[1]}). An essay needs none, and a browser drops "
                       "some of them, so the letters on either side of it are one word. Write the text without it"])
    try:
        fm, body = rel.parse_source(text, settings.now().date())
    except Exception as e:
        raise Refused([f"frontmatter: {e}"]) from None
    slug = fm.get("slug") or name[:-len(".md")]
    if not isinstance(slug, str):
        raise Refused([f"slug must be text, in lower-case letters, digits and hyphens (it is {type(slug).__name__})"])
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,80}", slug):
        raise Refused([f"slug {rel.shorter(repr(slug), 80)} must be lowercase-kebab"])
    if inbox.is_shelf_name(slug):
        raise Refused([f"slug {slug!r} is the name of one of the publisher's own folders; choose another"])

    # Pass 1: the source
    reasons = rel.pii_scan(text, deny_terms, "markdown")
    (hold / "source.md").write_text(text, encoding="utf-8")
    has_images = inbox.has_folder(slug)
    image_reasons = inbox.hold_images(slug, hold / slug) if has_images else []
    reasons += settings.gitleaks(hold, "source")
    reasons += image_reasons
    if reasons:
        raise Refused(reasons)

    body, poems = rel.map_poem(body)
    rel.render_within(body, fm["title"])
    mapped = [f'{poems} poem wrapper{"" if poems == 1 else "s"} to class="poem"'] if poems else []
    return Source(name=label(name), slug=slug, title=fm["title"], excerpt=fm["excerpt"], tags=fm["tags"], date=fm["date"],
                  hero=fm.get("hero"), body=body, images=hold / slug if has_images else None, mapped=mapped)


def process(name: str, inbox: Inbox, folders: Folders, settings: Settings, deny_terms: list[str], dry_run: bool) -> bool:
    """One inbox file, start to finish. True when nothing needs attention: published, updated,
    skipped, or a clean dry run. False when rejected or pushed and not live. Parked is raised."""
    say, shown = settings.log, label(name)
    if not SAFE_DROP.fullmatch(name):
        given = door_name(name)
        reject(name, None, [f"file name {shown!r}: a drop is named <slug>.md, the slug being lower-case letters, digits and "
                            f"hyphens, 3 to 81 long. The publisher did not read this file; it is in rejected/ as {given}."],
               inbox, settings, dry_run)
        return False
    slug = name[:-len(".md")]
    state = rel.read_state(settings.state_file)
    pending = state.setdefault("pending", {})
    note = lambda outcome: f" (mapped: {', '.join(outcome.mapped)})" if outcome.mapped else ""

    def remember(outcome: Outcome) -> None:
        """Called with the commit made and nothing pushed. From the push on, this run can stop at
        any moment (a kill, a reboot, the wait running out). What is written here is how the next
        run knows the essay is on master and not yet announced; without it, it would be a SKIP."""
        earlier = pending.get(outcome.slug)
        never_announced = bool(earlier) and earlier.get("word") == "PUBLISHED" and reached_master(earlier, settings.site_dir)
        pending[outcome.slug] = {"word": "PUBLISHED" if outcome.new or never_announced else "UPDATED", "commit": outcome.commit,
                                 "url": outcome.url, "needles": outcome.needles, "title": outcome.title}
        rel.write_state(settings.state_file, state)

    def announce(outcome: Outcome) -> None:
        word = pending.get(outcome.slug, {}).get("word") or ("PUBLISHED" if outcome.new else "UPDATED")
        if outcome.kind == "not-live":
            say(f"PUSHED {shown}: pushed, not live yet (commit {outcome.commit[:7]}); not announced as {word}{note(outcome)}")
            settings.chat(f"[site-publisher] PUSHED \"{outcome.title}\": pushed, not live yet. Commit {outcome.commit[:7]}. "
                          f"{outcome.url} did not show it within {rel.LIVE_WAIT // 60} minutes, so it is not announced as {word}. "
                          "Leave the file where it is: the publisher looks again on its next run.")
            return
        # The page is live. Say so first, and write down that it was said, before anything that can fail (moving the
        # source): a line said twice is better than one never said, and with the mark it is said once. The entry stays
        # until the source has been moved, so a run that fails there is finished by the next.
        entry = pending.get(outcome.slug)
        if not (entry and entry.get("announced")):
            how = "in-place correction of the live post, live" if word == "UPDATED" else "live"
            settings.chat(f"[site-publisher] {word} \"{outcome.title}\" -> {outcome.url} ({how}). "
                          "Source moved to output/publish/published/.")
            if entry is not None:
                entry["announced"] = True
                rel.write_state(settings.state_file, state)
        say(f"{word} {shown} -> {outcome.url}{note(outcome)}")
        archived = inbox.archive(name, outcome.slug, "published")
        if archived is None:
            left_in_place(name, inbox, settings)
        if pending.pop(outcome.slug, None) is not None:
            rel.write_state(settings.state_file, state)

    with tempfile.TemporaryDirectory(prefix="drop-") as hold:
        try:
            source = read_drop(name, inbox, settings, deny_terms, Path(hold))
            slug = source.slug
            ensure_site_checkout(settings)
            outcome = rel.release(source, DOOR, settings, dry_run=dry_run, pushing=remember, announce=announce)
        except Refused as refused:
            # the folder of pictures goes with the drop whose own name it carries; a slug field that names another
            # drop's folder does not make it this drop's to take away
            reject(name, slug if slug == name[:-len(".md")] else None, refused.reasons, inbox, settings, dry_run)
            return False

    address = rel.build.post_url(slug)
    if outcome.kind == "dry-run":
        say(f"DRY-RUN OK {shown} -> {address} (clean; not committed){note(outcome)}")
        return True
    if outcome.kind == "skip":
        waiting = pending.get(slug)
        if waiting and not dry_run and not reached_master(waiting, settings.site_dir):
            # written down before a push that never arrived: there is no page to wait for
            del pending[slug]
            rel.write_state(settings.state_file, state)
            waiting = None
        if waiting and not dry_run:
            # pushed on an earlier run and not announced then; master already holds it
            outcome.kind = "live" if settings.wait_live(waiting["url"], waiting["needles"]) else "still-waiting"
            if outcome.kind == "live":
                outcome.new = waiting["word"] == "PUBLISHED"
                announce(outcome)
                return True
            say(f"PUSHED {shown}: still not live (commit {str(waiting.get('commit'))[:7]})")
            return False
        say(f"SKIP {shown}: {address} is already published and would not change; not announced")
        if not dry_run and inbox.archive(name, slug, "published") is None:
            left_in_place(name, inbox, settings)
        return True
    return outcome.kind in ("published", "updated")


def park(what: str, parked: Parked, settings: Settings, dry_run: bool) -> None:
    """The essay is fine as far as anyone knows; something else is not. Say so once."""
    settings.log(f"PARKED {what}: {parked.message}")
    if dry_run:
        return
    state = rel.read_state(settings.state_file)
    mark = f"{parked.kind}: {parked.message}"[:400]
    if state.get("parked") == mark:
        return
    state["parked"] = mark
    rel.write_state(settings.state_file, state)
    settings.chat(f"[site-publisher] PARKED {what}: not published, and the essay is not at fault. "
                  f"Konrad: {parked.message[:300].rstrip('.')}. "
                  "The file stays in output/publish/ and the publisher tries again on every run. This is said once.")


def run(folders: Folders, settings: Settings, dry_run: bool) -> int:
    folders.lock.parent.mkdir(parents=True, exist_ok=True)
    with folders.lock.open("w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            settings.log("another run holds the lock; exiting")
            return 0
        try:
            deny_terms = rel.load_deny_terms(settings.deny_file)
        except Parked as parked:
            park("the deny list", parked, settings, dry_run)
            return 1
        odd = odd_folders(folders)
        if odd:
            park("the inbox", Parked("folders", f"{', '.join(odd)} is a symbolic link or not a folder. "
                                                "The publisher reads and writes real folders only."), settings, dry_run)
            return 1
        try:
            inbox = Inbox(folders, create=not dry_run)
        except FileNotFoundError:
            return 0
        except Parked as parked:
            park("the inbox", parked, settings, dry_run)
            return 1
        try:
            names = inbox.names()
            if not names:
                return 0
            settings.log(f"inbox: {len(names)} file(s){' (dry-run)' if dry_run else ''}")
            rc = 0
            for name in names:
                try:
                    quiet = inbox.quiet_for(name)
                    if quiet < folders.settle:
                        settings.log(f"WAIT {label(name)}: written {quiet:.0f} s ago, and may not be finished; it is read on a later run")
                        continue
                    if not process(name, inbox, folders, settings, deny_terms, dry_run):
                        rc = 1
                except Parked as parked:
                    park(label(name), parked, settings, dry_run)
                    return 1  # whatever is wrong is not this file, so the files after it wait too
                except Exception as e:
                    settings.log(f"ERROR {label(name)}: {rel.one_line(e)}")
                    rc = 1
                else:
                    state = rel.read_state(settings.state_file)
                    if not dry_run and state.pop("parked", None) is not None:
                        rel.write_state(settings.state_file, state)
            return rc
        finally:
            inbox.close()


def selftest() -> int:
    import door_checks
    return door_checks.selftest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    return run(Folders.real(), Settings.real(), args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
