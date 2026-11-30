#!/usr/bin/env python3
"""
publish_post.py -- Konrad Odell's door: publish one of his own posts from a Markdown file.

    scripts/publish_post.sh path/to/post.md             # publish: build, gate, commit, push, wait until live
    scripts/publish_post.sh path/to/post.md --preview   # stop before the commit; dist/ holds the site with the post
    scripts/publish_post.sh path/to/post.md --dry-run   # build and check only; touches nothing
    scripts/publish_post.sh path/to/post.md --discard   # take a preview's files out of the checkout again

The post is Markdown with front matter: title, date, tags, excerpt, optional slug and hero.
Pictures go in a folder beside the file, named after the slug. Keep drafts outside this
repository (it is public).

An HTML comment that holds the words PUBLISH BOUNDARY (in capitals), on one line or over
several, for example
    <!-- PUBLISH BOUNDARY: everything below is vault-only -->
ends the text that is published. Everything from the start of that comment leaves nothing
in the record or on any page, and the door prints how many lines it left out (or that the
file has no boundary). If the words appear in any other form, or the comment is never
closed, or the words are inside a code fence, the door refuses and says why. An Obsidian
wiki-link above the boundary stops the door too.

The steps are the ones in scripts/release.py, which the Bridge-2 publisher shares. This door
differs in three things: the record says author konrad, the source is a file you name, and
--preview lets you look before the commit. It also adds the slug to tests/konrad-posts.txt,
the list of your posts the gate checks, and commits that line with the post.

Run it from a checkout that is at origin/master with nothing uncommitted.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release as rel  # noqa: E402
from release import Door, Outcome, Parked, Refused, Settings, Source, sh  # noqa: E402

HIS_POSTS = "tests/konrad-posts.txt"
HIS_NAMES = {"konrad", "konrad odell"}
PREVIEW = "npx wrangler@4.169.1 dev"


def listed(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def add_to_his_posts(tree: Path, source: Source, new: bool) -> list[str]:
    """The gate keeps its own list of his posts, so one changed word in a record cannot move a
    post under the other name. A new post of his goes on that list in the same commit."""
    path = tree / HIS_POSTS
    text = path.read_text()
    if source.slug in listed(text):
        return []
    path.write_text(text + ("" if text.endswith("\n") else "\n") + source.slug + "\n")
    return [HIS_POSTS]


def commit_message(source: Source, new: bool) -> str:
    return f"Post{'' if new else ' update'}: {source.title}"


DOOR = Door(author="konrad", committer=None, message=commit_message, pii=False, scanned=False,
            code=("build.py", "charts.py", "scripts/release.py", "scripts/publish_post.py"), extra=add_to_his_posts)


def read_post(path: Path, settings: Settings, say: Callable[[str], None]) -> Source:
    """The file as a Source: only what is above the publish boundary, and only if it is his."""
    if not path.is_file():
        raise Refused([f"{path}: no such file"])
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        raise Refused([f"{path}: the file is not UTF-8 text"]) from None
    text, left_out = rel.cut_at_boundary(raw)
    if left_out is None:
        say("Publish boundary: none in this file. All of it is published.")
    else:
        say(f"Publish boundary: left out {left_out} line{'' if left_out == 1 else 's'}, from the comment that holds the words "
            f"{rel.BOUNDARY_WORDS} to the end.")
    try:
        fm, body = rel.parse_source(text, settings.now().date())
    except Exception as e:
        raise Refused([f"frontmatter: {e}"]) from None
    author = fm.get("author")
    if author is not None and str(author).strip().lower() not in HIS_NAMES:
        raise Refused([f"the file says author: {author}. This door publishes Konrad Odell's own posts and stamps "
                       "them konrad; an essay by Bridge-2 goes through its own publisher"])
    slug = fm.get("slug") or path.stem
    if not isinstance(slug, str) or not rel.build.SLUG.fullmatch(slug):
        raise Refused([f"slug {slug!r} must be lowercase-kebab"])
    links = rel.PII_PATTERNS["wiki-link"].findall(text)
    if links:
        raise Refused([f"wiki-link in the text to publish: {link}. Vault-only notes go below a "
                       "<!-- PUBLISH BOUNDARY --> line" for link in links])
    images = path.parent / slug
    has_images = images.is_dir() or images.is_symlink()
    if has_images and rel.image_problems(images):
        raise Refused(rel.image_problems(images))
    body, poems = rel.map_poem(body)
    mapped = [f'{poems} poem wrapper{"" if poems == 1 else "s"} to class="poem"'] if poems else []
    return Source(name=path.name, slug=slug, title=fm["title"], excerpt=fm["excerpt"], tags=fm["tags"], date=fm["date"],
                  hero=fm.get("hero"), body=body, images=images if has_images else None, mapped=mapped)


def own_paths(slug: str) -> tuple[str, str, str]:
    return f"content/posts/{slug}.md", f"static/blog/{slug}", HIS_POSTS


def uncommitted(site: Path) -> list[str]:
    """Paths git reports as changed or untracked, a folder as its name without the slash."""
    lines = sh(["git", "status", "--porcelain", "--untracked-files=all"], cwd=site).splitlines()
    return [line[3:].split(" -> ")[-1].strip('"') for line in lines]


def is_own(name: str, slug: str) -> bool:
    record, pictures, his_posts = own_paths(slug)
    return name in (record, his_posts) or name.startswith(pictures + "/")


def prepare_checkout(settings: Settings, source: Source) -> None:
    """The checkout must be origin/master and nothing else, apart from what a preview of this
    same post left: the commit this door makes is the post and only the post."""
    site, branch = settings.site_dir, settings.branch
    try:
        sh(["git", "fetch", "-q", "origin", branch], cwd=site)
    except Exception as e:
        raise Parked("git", f"cannot fetch origin/{branch}: {e}") from None
    head = sh(["git", "rev-parse", "HEAD"], cwd=site).strip()
    upstream = sh(["git", "rev-parse", f"origin/{branch}"], cwd=site).strip()
    others = [name for name in uncommitted(site) if not is_own(name, source.slug)]
    if others:
        raise Refused(["this checkout has uncommitted changes; sort those out first: " + ", ".join(others[:10])])
    if head != upstream:
        behind = subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", f"origin/{branch}"], cwd=site).returncode == 0
        if not behind:
            raise Refused([f"this checkout is not at origin/{branch}: it has commits of its own. "
                           f"The door publishes one post on top of origin/{branch} and nothing else"])
        try:
            sh(["git", "merge", "-q", "--ff-only", f"origin/{branch}"], cwd=site)
        except Exception as e:
            raise Refused([f"cannot fast-forward this checkout to origin/{branch}: {e}"]) from None
    his_posts = site / HIS_POSTS
    committed = sh(["git", "show", f"HEAD:{HIS_POSTS}"], cwd=site)
    if his_posts.read_text() != committed and listed(his_posts.read_text()) != [*listed(committed), source.slug]:
        raise Refused([f"{HIS_POSTS} has changes that are not this post's line; sort those out first"])


def discard(settings: Settings, slug: str, say: Callable[[str], None]) -> int:
    """Take a preview's files out of the checkout: back to what the last commit has."""
    site = settings.site_dir
    record, pictures, his_posts = own_paths(slug)
    committed = sh(["git", "show", f"HEAD:{his_posts}"], cwd=site)
    if listed((site / his_posts).read_text()) == [*listed(committed), slug]:
        (site / his_posts).write_text(committed)
    for name in (record, pictures):
        tracked = sh(["git", "ls-files", "--", name], cwd=site).strip()
        path = site / name
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
        if tracked:
            sh(["git", "checkout", "-q", "HEAD", "--", name], cwd=site)
    left = [name for name in uncommitted(site) if is_own(name, slug)]
    say("The preview is out of the checkout." if not left else f"Still changed: {', '.join(left)}")
    return 0 if not left else 1


def publish(path: Path, settings: Settings, *, preview: bool = False, dry_run: bool = False,
            say: Callable[[str], None] = print) -> int:
    """One post through the door. 0 when it went as asked; 1 when it was refused, parked or is not live."""
    def show(outcome: Outcome) -> None:
        stamp = "published" if outcome.new else "updated"
        say(f"{'New post' if outcome.new else 'Changed post'}: {rel.build.post_url(outcome.slug)}  "
            f"(author {outcome.front['author']}, {stamp} {rel.build.iso(outcome.front[stamp])})")
        if outcome.mapped:
            say(f"Mapped: {', '.join(outcome.mapped)}")
        say("The built site would change in these files:")
        for word, names in (("added", outcome.changes.added), ("changed", outcome.changes.changed),
                            ("removed", outcome.changes.removed)):
            for name in names:
                say(f"  {word:8}{name}")
        say(f"The commit would hold: {', '.join(outcome.files)}")

    def announce(outcome: Outcome) -> None:
        if outcome.kind == "not-live":
            say(f"Pushed, not live yet. Commit {outcome.commit[:7]}. {outcome.url} did not show it within "
                f"{rel.LIVE_WAIT // 60} minutes; look at the build in the Cloudflare dashboard.")
        else:
            say(f"Live: {outcome.url}")

    try:
        source = read_post(path, settings, say)
        prepare_checkout(settings, source)
        outcome = rel.release(source, DOOR, settings, dry_run=dry_run, preview=preview, show=show, announce=announce)
    except Refused as refused:
        for reason in refused.reasons:
            say(f"Refused: {reason}")
        return 1
    except Parked as parked:
        say(f"Not published, and not because of the post: {parked.message}")
        return 1
    if outcome.kind == "skip":
        say(f"{rel.build.post_url(outcome.slug)} is already published and would not change. Nothing to do.")
    elif outcome.kind == "dry-run":
        say("Dry run: nothing was written.")
    elif outcome.kind == "preview":
        say(f"Preview: the post is written into this checkout and dist/ is built with it. Nothing is committed.\n"
            f"  Look:     {PREVIEW}   (add --ip 0.0.0.0 to open it from your phone), then {rel.build.post_url(outcome.slug)}\n"
            f"  Publish:  run this again without --preview\n"
            f"  Drop it:  run this again with --discard")
    return 1 if outcome.kind == "not-live" else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish one of Konrad Odell's own posts.")
    ap.add_argument("post", type=Path)
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--preview", action="store_true", help="stop before the commit, with dist/ built")
    how.add_argument("--dry-run", action="store_true", help="build and check only")
    how.add_argument("--discard", action="store_true", help="take a preview's files out of the checkout")
    args = ap.parse_args()
    site = rel.ROOT
    try:
        origin = sh(["git", "remote", "get-url", "origin"], cwd=site).strip()
    except Exception as e:
        print(f"This is not a checkout with an origin: {e}", file=sys.stderr)
        return 1

    def push(site_dir: Path, branch: str) -> None:
        rel.git_push(site_dir, branch)
        print(f"Pushed. Waiting until the page answers (up to {rel.LIVE_WAIT // 60} minutes) ...", flush=True)

    settings = Settings.real(site_dir=site, remote=origin, push=push, chat=lambda body: None)
    if args.discard:
        try:
            source = read_post(args.post.resolve(), settings, print)
        except Refused as refused:
            print("\n".join(f"Refused: {r}" for r in refused.reasons), file=sys.stderr)
            return 1
        return discard(settings, source.slug, print)
    return publish(args.post.resolve(), settings, preview=args.preview, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
