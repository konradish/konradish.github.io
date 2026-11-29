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
dropped file, not a file in its image folder, not the folders it moves things into. It scans
and publishes its own copy of the image folder, taken once.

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
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release as rel  # noqa: E402
from release import Door, Outcome, Parked, Refused, Settings, Source, sh  # noqa: E402

HOME = Path.home()
AUTHOR = ("Bridge-2", "bridge-2@konradodell.com")


def commit_message(source: Source, new: bool) -> str:
    return (f"Bridge-2 essay{'' if new else ' update'}: {source.title}\n\n"
            "Published by scripts/b2_publish.py after gitleaks + PII scan.")


DOOR = Door(author="bridge-2", committer=AUTHOR, message=commit_message, pii=True, scanned=True,
            code=("build.py", "scripts/release.py", "scripts/b2_publish.py"))


@dataclass
class Folders:
    """Where Bridge-2 drops essays, and where they go afterwards. No defaults, as in Settings."""
    inbox: Path
    published: Path
    rejected: Path
    lock: Path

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


def label(md: Path) -> str:
    """A file name fit for a log line and a chat line: printable ASCII only."""
    return re.sub(r"[^ -~]", "?", md.name)


def odd_folders(folders: Folders) -> list[str]:
    """The inbox, its parent and its two side folders must be real folders. A symbolic link in
    their place would have the publisher read, move and write files somewhere else on the host."""
    paths = (folders.inbox.parent, folders.inbox, folders.published, folders.rejected)
    return ["/".join(path.parts[-2:]) for path in paths if path.is_symlink() or (os.path.lexists(path) and not path.is_dir())]


def put(source: Path, target: Path) -> None:
    """Move a file or a folder to a place, replacing what is there."""
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    elif target.exists() or target.is_symlink():
        target.unlink()
    shutil.move(str(source), str(target))


def move_drop(md: Path, slug: str, folder: Path, folders: Folders) -> None:
    """The dropped file and its image folder, out of the inbox. The links themselves are moved,
    never what they point at, and never one of the publisher's own two folders."""
    if folder.is_symlink():
        raise RuntimeError(f"{'/'.join(folder.parts[-2:])} is a symbolic link; nothing was moved")
    folder.mkdir(parents=True, exist_ok=True)
    put(md, folder / md.name)
    img = md.parent / slug
    if (img.is_dir() or img.is_symlink()) and img not in (folders.published, folders.rejected):
        put(img, folder / slug)


def reject(md: Path, slug: str, reasons: list[str], folders: Folders, settings: Settings, dry_run: bool) -> None:
    settings.log(f"REJECT {label(md)}: {len(reasons)} reason(s)")
    for r in reasons:
        settings.log(f"   - {r}")
    if dry_run:
        return
    stem = md.stem
    move_drop(md, slug, folders.rejected, folders)
    (folders.rejected / f"{stem}.reason.txt").write_text("\n".join(reasons) + "\n")
    settings.chat(f"[site-publisher] REJECTED {label(md)}: {len(reasons)} reason(s). Reasons in "
                  f"output/publish/rejected/{label(Path(stem))}.reason.txt. Nothing was pushed. Fix and re-drop the file.")


def read_drop(md: Path, folders: Folders, settings: Settings, deny_terms: list[str], hold: Path) -> Source:
    """One dropped file as a Source, after every check that needs only the file itself. `hold`
    is an empty folder of the publisher's own: the image folder is copied there once, and that
    copy is what is scanned and what is published."""
    try:
        # Windows line ends become plain ones, as they did when the old publisher read the file as text
        text = rel.read_regular(md).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise Refused(["the drop is not UTF-8 text"]) from None
    except OSError:
        raise Refused(["the drop is not a regular file; a symbolic link is never read"]) from None
    try:
        fm, body = rel.parse_source(text, settings.now().date())
    except Exception as e:
        raise Refused([f"frontmatter: {e}"]) from None
    slug = fm.get("slug") or md.stem
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,80}", slug):
        raise Refused([f"slug {slug!r} must be lowercase-kebab"])

    img = md.parent / slug
    if img in (folders.published, folders.rejected):
        raise Refused([f"slug {slug!r} is the name of one of the publisher's own folders; choose another"])

    # Pass 1: the source
    reasons = rel.pii_scan(text, deny_terms, "markdown")
    (hold / "source.md").write_text(text, encoding="utf-8")
    has_images = img.is_dir() or img.is_symlink()
    image_reasons = rel.hold_folder(img, hold / slug) if has_images else []
    reasons += settings.gitleaks(hold, "source")
    reasons += image_reasons
    if reasons:
        raise Refused(reasons)

    body, poems = rel.map_poem(body)
    mapped = [f'{poems} poem wrapper{"" if poems == 1 else "s"} to class="poem"'] if poems else []
    return Source(name=label(md), slug=slug, title=fm["title"], excerpt=fm["excerpt"], tags=fm["tags"], date=fm["date"],
                  hero=fm.get("hero"), body=body, images=hold / slug if has_images else None, mapped=mapped)


def process(md: Path, folders: Folders, settings: Settings, deny_terms: list[str], dry_run: bool) -> bool:
    """One inbox file, start to finish. True when nothing needs attention: published, updated,
    skipped, or a clean dry run. False when rejected or pushed and not live. Parked is raised."""
    say, slug, name = settings.log, md.stem, label(md)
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
            say(f"PUSHED {name}: pushed, not live yet (commit {outcome.commit[:7]}); not announced as {word}{note(outcome)}")
            settings.chat(f"[site-publisher] PUSHED \"{outcome.title}\": pushed, not live yet. Commit {outcome.commit[:7]}. "
                          f"{outcome.url} did not show it within {rel.LIVE_WAIT // 60} minutes, so it is not announced as {word}. "
                          "Leave the file where it is: the publisher looks again on its next run.")
            return
        if pending.pop(outcome.slug, None) is not None:
            rel.write_state(settings.state_file, state)
        move_drop(md, outcome.slug, folders.published, folders)
        say(f"{word} {name} -> {outcome.url}{note(outcome)}")
        how = "in-place correction of the live post, live" if word == "UPDATED" else "live"
        settings.chat(f"[site-publisher] {word} \"{outcome.title}\" -> {outcome.url} ({how}). "
                      "Source moved to output/publish/published/.")

    with tempfile.TemporaryDirectory(prefix="drop-") as hold:
        try:
            source = read_drop(md, folders, settings, deny_terms, Path(hold))
            slug = source.slug
            ensure_site_checkout(settings)
            outcome = rel.release(source, DOOR, settings, dry_run=dry_run, pushing=remember, announce=announce)
        except Refused as refused:
            reject(md, slug, refused.reasons, folders, settings, dry_run)
            return False

    address = rel.build.post_url(slug)
    if outcome.kind == "dry-run":
        say(f"DRY-RUN OK {name} -> {address} (clean; not committed){note(outcome)}")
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
            say(f"PUSHED {name}: still not live (commit {str(waiting.get('commit'))[:7]})")
            return False
        say(f"SKIP {name}: {address} is already published and would not change; not announced")
        if not dry_run:
            move_drop(md, slug, folders.published, folders)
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
                  f"Konrad: {parked.message[:300]} "
                  "The file stays in output/publish/ and the publisher tries again on every run. This is said once.")


def run(folders: Folders, settings: Settings, dry_run: bool) -> int:
    folders.lock.parent.mkdir(parents=True, exist_ok=True)
    with folders.lock.open("w") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            settings.log("another run holds the lock; exiting")
            return 0
        deny_terms = rel.load_deny_terms(settings.deny_file)
        odd = odd_folders(folders)
        if odd:
            park("the inbox", Parked("folders", f"{', '.join(odd)} is a symbolic link or not a folder. "
                                                "The publisher reads and writes real folders only."), settings, dry_run)
            return 1
        if not dry_run:
            folders.inbox.mkdir(parents=True, exist_ok=True)
        inbox = sorted(p for p in folders.inbox.glob("*.md"))
        if not inbox:
            return 0
        settings.log(f"inbox: {len(inbox)} file(s){' (dry-run)' if dry_run else ''}")
        rc = 0
        for md in inbox:
            try:
                if not process(md, folders, settings, deny_terms, dry_run):
                    rc = 1
            except Parked as parked:
                park(label(md), parked, settings, dry_run)
                return 1  # whatever is wrong is not this file, so the files after it wait too
            except Exception as e:
                settings.log(f"ERROR {label(md)}: {e}")
                rc = 1
            else:
                state = rel.read_state(settings.state_file)
                if not dry_run and state.pop("parked", None) is not None:
                    rel.write_state(settings.state_file, state)
        return rc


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
