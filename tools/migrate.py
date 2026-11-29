"""Turn the pages served at a commit into content records.

    uv run tools/migrate.py                    # from the last-github-pages tag
    uv run tools/migrate.py --ref origin/master

Reads everything with `git show <ref>:<path>`, never from the working tree, so
it keeps working after the old pages are deleted. Run it again at cutover to
pick up essays the live publisher has added since.

Writes:
    content/posts/<slug>.md      one record per blog/<slug>.html at the ref
    content/bridge-2.md          the Bridge-2 explainer
    tools/migration-report.md    every change made on the way, by rule

A post body is the inner HTML of the page's <article>, kept as HTML, byte for
byte, except for the rules below. Each rule is a function with a name, and each
use of a rule is listed in the report. Until cutover the records are this
script's output: change a rule here, do not edit a record by hand.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "posts"
EXPLAINER = ROOT / "content" / "bridge-2.md"
REPORT = ROOT / "tools" / "migration-report.md"
DEFAULT_REF = "last-github-pages"

# The identity scripts/b2_publish.py commits with, and the line it writes into each commit.
PUBLISHER_AUTHOR = "Bridge-2"
PUBLISHER_LINE = "Published by scripts/b2_publish.py after gitleaks + PII scan."

# Rule style-to-class: the inline styles that exist today and the class each becomes.
STYLE_TO_CLASS = {
    "white-space: pre-line; font-style: italic; line-height: 1.9;": "poem",
}
# Rule hero-from-front-matter: the tag publish.py wrote at the top of an article that has a hero.
HERO_TAG = re.compile(
    r'\A<img src="(?P<folder>[a-z0-9-]+)/(?P<file>[^"/]+)" alt="(?P<alt>[^"]*)" class="hero-image" '
    r'style="width:100%; border-radius:12px; margin-bottom:2rem; border:1px solid var\(--border-color\);">\s*'
)

# Rule tables-from-front-matter: how a post's tables are laid out. The live pages do not say;
# the approved design sets the two tables of this post as a dialogue. The field puts a class on
# the block around the body, so the body itself is not touched.
TABLES = {"linux-because-of-ai": "dialogue"}

# Bridge-2 explainer: the one sentence that is replaced, and what replaces it.
EXPLAINER_OLD = (
    "Konrad reviews every essay before it is published: he checks the citations against their sources, "
    "and an automated scan checks each post for secrets and personal data before it ships."
)
EXPLAINER_NEW = (
    "My essays are published automatically, after an automated scan checks each one for secrets "
    "and personal data. Konrad runs the loop."
)


class MigrationError(Exception):
    pass


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    ).stdout


def show(ref: str, path: str) -> str:
    return git("show", f"{ref}:{path}")


def commit_of(ref: str) -> str:
    """The commit a ref names. Stops with a message when this clone has no such ref."""
    found = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        capture_output=True, text=True,
    )
    if found.returncode == 0:
        return found.stdout.strip()
    lines = [f"no commit named {ref!r} in this clone."]
    if ref == DEFAULT_REF:
        lines.append(f"`{DEFAULT_REF}` is a local tag on the last commit GitHub Pages served. It is never pushed.")
        made_from = re.search(r"from commit `([0-9a-f]{40})`", REPORT.read_text()) if REPORT.exists() else None
        if made_from:
            lines.append(f"{REPORT.relative_to(ROOT)} was made from {made_from.group(1)}. To tag that commit:")
            lines.append(f"    git tag {DEFAULT_REF} {made_from.group(1)}")
        lines.append("Or pass --ref <commit>.")
    raise MigrationError("\n".join(lines))


def one(pattern: str, text: str, what: str, flags: int = re.S) -> re.Match:
    found = list(re.finditer(pattern, text, flags))
    if len(found) != 1:
        raise MigrationError(f"expected exactly one {what}, found {len(found)}")
    return found[0]


def article_of(page: str, path: str) -> str:
    """Inner HTML of the page's one <article>, with the template's indentation trimmed."""
    try:
        return one(r"<article>(.*?)</article>", page, "<article>").group(1).strip()
    except MigrationError as error:
        raise MigrationError(f"{path}: {error}") from None


def plain(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def code(text: str) -> str:
    return "`" + text.replace("`", "'") + "`"


def long_date(day: dt.date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


# ---------------------------------------------------------------- the index cards

@dataclass
class Card:
    slug: str
    author: str
    title: str
    shown: dt.date
    shown_text: str  # the date as the old page prints it
    tags: list[str]
    excerpt: str
    position: int  # 0 is the top card of this author's list


CARD = re.compile(
    r'<a href="blog/(?P<slug>[a-z0-9-]+)\.html" class="post-card"(?: data-author="(?P<author>[^"]+)")?>\s*'
    r"<h2>(?P<title>.*?)</h2>\s*"
    r'<div class="post-meta">\s*<span>(?P<date>[^<]+)</span>(?P<meta>.*?)</div>\s*'
    r'<p class="post-excerpt">(?P<excerpt>.*?)</p>\s*</a>',
    re.S,
)
SECTION = re.compile(r'<section class="(posts(?: mine)?)">(.*?)</section>', re.S)


def read_cards(ref: str) -> dict[str, Card]:
    """Author comes from the section a card sits in and its data-author, never from tags."""
    page = show(ref, "blog.html")
    cards: dict[str, Card] = {}
    for section in SECTION.finditer(page):
        mine = section.group(1) == "posts mine"
        body = section.group(2)
        found = list(CARD.finditer(body))
        if len(found) != body.count('class="post-card"'):
            raise MigrationError("blog.html: a card did not match the expected markup")
        for position, m in enumerate(found):
            marked = m.group("author")
            if mine and marked is None:
                author = "konrad"
            elif not mine and marked == "bridge-2":
                author = "bridge-2"
            else:
                raise MigrationError(
                    f"blog.html: card {m.group('slug')} is in section "
                    f"'{section.group(1)}' with data-author={marked!r}; cannot tell the author"
                )
            if m.group("slug") in cards:
                raise MigrationError(f"blog.html: two cards for {m.group('slug')}")
            cards[m.group("slug")] = Card(
                slug=m.group("slug"),
                author=author,
                title=html.unescape(m.group("title")),
                shown=dt.datetime.strptime(m.group("date").strip(), "%B %d, %Y").date(),
                shown_text=m.group("date").strip(),
                tags=[html.unescape(t) for t in re.findall(r'<span class="post-tag">(.*?)</span>', m.group("meta"))],
                excerpt=html.unescape(m.group("excerpt")),
                position=position,
            )
    return cards


# ---------------------------------------------------------------- body rules

@dataclass
class Change:
    rule: str
    slug: str
    before: str
    after: str


def hero_from_front_matter(slug: str, title: str, body: str, changes: list[Change]) -> tuple[str | None, str]:
    """publish.py drew the hero image from front matter with an inline style. The record
    keeps the file name in `hero`; the template draws the tag with the class it already had."""
    m = HERO_TAG.match(body)
    if not m:
        if "hero-image" in body:
            raise MigrationError(f"{slug}: a hero image that is not the tag publish.py writes")
        return None, body
    if m.group("folder") != slug or html.unescape(m.group("alt")) != title:
        raise MigrationError(f"{slug}: hero tag does not match its slug and title")
    changes.append(Change(
        "hero-from-front-matter", slug, m.group(0).strip(),
        f'front matter `hero: {m.group("file")}`; the template writes '
        f'`<img class="hero-image" src="/blog/{slug}/{m.group("file")}" alt="...">` with the title as alt text',
    ))
    return m.group("file"), body[m.end():]


def style_to_class(slug: str, body: str, changes: list[Change]) -> str:
    """An inline style attribute becomes a class with the same declarations in site.css."""
    def swap(m: re.Match) -> str:
        style = m.group("style")
        if style not in STYLE_TO_CLASS:
            raise MigrationError(f"{slug}: inline style with no class to replace it: {style!r}")
        if "class=" in m.group(0):
            raise MigrationError(f"{slug}: styled tag already has a class: {m.group(0)!r}")
        after = f'{m.group("head")} class="{STYLE_TO_CLASS[style]}"{m.group("tail")}'
        changes.append(Change("style-to-class", slug, m.group(0), code(after)))
        return after
    return re.sub(r'(?P<head><[a-z0-9]+[^<>]*?) style="(?P<style>[^"]*)"(?P<tail>[^<>]*>)', swap, body)


def body_h1(slug: str, title: str, body: str, changes: list[Change]) -> str:
    """The page template prints the title as the one h1. An h1 in the body that repeats
    the title exactly is removed; any other h1 in the body becomes an h2."""
    def swap(m: re.Match) -> str:
        if plain(m.group("text")) == title:
            changes.append(Change("duplicate-title-h1", slug, m.group(0).strip(), "removed"))
            return ""
        after = f'<h2{m.group("attrs")}>{m.group("text")}</h2>{m.group("gap")}'
        changes.append(Change("body-h1-to-h2", slug, m.group(0).strip(), code(after.strip())))
        return after
    return re.sub(r"<h1(?P<attrs>[^>]*)>(?P<text>.*?)</h1>(?P<gap>\n?)", swap, body, flags=re.S)


def check_clean(slug: str, body: str) -> None:
    for pattern, what in (
        (r"\sstyle\s*=", "an inline style"),
        (r"<style\b", "a style element"),
        (r"<script\b", "a script"),
        (r"\son[a-z]+\s*=", "an inline event handler"),
        (r"<h1\b", "an h1"),
    ):
        if re.search(pattern, body, re.I):
            raise MigrationError(f"{slug}: the body still has {what} after the rules ran")


# ---------------------------------------------------------------- history

@dataclass
class History:
    last_change: dt.datetime      # author time of the last commit that changed the article body
    last_change_commit: str
    last_change_is_first: bool    # that commit is the one that added the file
    through_publisher: bool       # that commit was made by scripts/b2_publish.py


def history(ref: str, path: str) -> History:
    log = git("log", "--reverse", "--format=%H%x09%aI%x09%an%x09%b%x00", ref, "--", path)
    previous, last = None, None
    for index, entry in enumerate(e for e in log.split("\x00") if e.strip()):
        commit, when, author, message = entry.strip("\n").split("\t", 3)
        body = article_of(show(commit, path), f"{path}@{commit[:7]}")
        if body != previous:
            last = History(
                last_change=dt.datetime.fromisoformat(when),
                last_change_commit=commit[:7],
                last_change_is_first=index == 0,
                through_publisher=author == PUBLISHER_AUTHOR and PUBLISHER_LINE in message,
            )
        previous = body
    if last is None:
        raise MigrationError(f"{path}: no commit found at {ref}")
    return last


# ---------------------------------------------------------------- records

@dataclass
class Record:
    slug: str
    front: dict
    body: str
    card: Card
    history: History
    changes: list[Change] = field(default_factory=list)


def iso(moment: dt.datetime) -> str:
    text = moment.isoformat(timespec="seconds")
    return text[:-6] + "Z" if text.endswith("+00:00") else text


def quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def front_matter(front: dict) -> str:
    lines = ["---"]
    for key, value in front.items():
        if isinstance(value, bool):
            lines.append(f"{key}: {'true' if value else 'false'}")
        elif isinstance(value, dt.datetime):
            lines.append(f"{key}: {iso(value)}")
        elif isinstance(value, list):
            lines.append(f"{key}: [{', '.join(quoted(v) for v in value)}]")
        elif key in ("author", "tables"):  # one of a few fixed words
            lines.append(f"{key}: {value}")
        else:
            lines.append(f"{key}: {quoted(value)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def published_times(cards: dict[str, Card]) -> dict[str, dt.datetime]:
    """Shown date at 12:00 UTC, plus one second for each card below it in the same
    author's list on the same date. Cards are newest first, so the top card of a day
    gets the latest time and a card added on top later never moves the others."""
    times: dict[str, dt.datetime] = {}
    groups: dict[tuple[str, dt.date], list[Card]] = {}
    for card in cards.values():
        groups.setdefault((card.author, card.shown), []).append(card)
    for (_, day), group in groups.items():
        noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.timezone.utc)
        for offset, card in enumerate(sorted(group, key=lambda c: -c.position)):
            times[card.slug] = noon + dt.timedelta(seconds=offset)
    return times


def migrate_posts(ref: str) -> list[Record]:
    cards = read_cards(ref)
    paths = [
        p for p in git("ls-tree", "-r", "--name-only", ref, "blog/").splitlines()
        if re.fullmatch(r"blog/[^/]+\.html", p) and p != "blog/_template.html"
    ]
    slugs = [p[len("blog/"):-len(".html")] for p in paths]
    if sorted(slugs) != sorted(cards):
        odd = sorted(set(slugs) ^ set(cards))
        raise MigrationError(f"pages and index cards do not match: {odd}")
    published = published_times(cards)

    records = []
    for slug, path in zip(slugs, paths):
        card = cards[slug]
        page = show(ref, path)
        title = plain(one(r"<header>.*?<h1>(.*?)</h1>", page, "page title").group(1))
        shown = one(r'<div class="post-meta">.*?<span>([^<]+)</span>', page, "page date").group(1).strip()
        if title != card.title or dt.datetime.strptime(shown, "%B %d, %Y").date() != card.shown:
            raise MigrationError(f"{slug}: the page and its index card disagree on title or date")

        changes: list[Change] = []
        body = article_of(page, path)
        hero, body = hero_from_front_matter(slug, title, body, changes)
        body = style_to_class(slug, body, changes)
        body = body_h1(slug, title, body, changes).strip()
        check_clean(slug, body)

        past = history(ref, path)
        front: dict = {"title": title, "author": card.author, "published": published[slug]}
        days_after = (past.last_change.date() - card.shown).days
        if days_after > 1 and not past.last_change_is_first:
            front["updated"] = past.last_change
        front["excerpt"] = card.excerpt
        front["tags"] = card.tags
        if hero:
            front["hero"] = hero
        if slug in TABLES:
            if "<table" not in body:
                raise MigrationError(f"{slug}: listed in TABLES, and its body has no table")
            front["tables"] = TABLES[slug]
        if card.author == "bridge-2" and past.through_publisher:
            front["scanned"] = True
        records.append(Record(slug, front, body, card, past, changes))
    return records


# ---------------------------------------------------------------- the explainer

def migrate_explainer(ref: str) -> tuple[str, list[str]]:
    page = show(ref, "bridge-2.html")
    notes = []
    title = plain(one(r"<header>.*?<h1>(.*?)</h1>", page, "explainer title").group(1))
    lede = plain(one(r'<p class="subtitle">(.*?)</p>', page, "explainer subtitle").group(1))
    body = textwrap.dedent(one(r"<article>(.*?)</article>", page, "<article>").group(1).strip("\n")).strip()

    listing = one(r'\n*<h2>(?P<heading>[^<]+)</h2>\s*<ul class="writings-list">.*?</ul>', body, "essay list")
    typed = listing.group(0).count("<li>")
    body = body[: listing.start()] + body[listing.end():]
    notes.append(
        f"The essay list typed into the page ({typed} essays) is not carried over. The build writes the "
        f"list from the records, under the same heading, \"{listing.group('heading')}\"."
    )

    if body.count(EXPLAINER_OLD) != 1 or not EXPLAINER_OLD.startswith("Konrad reviews every essay before it is published"):
        raise MigrationError("bridge-2.html: the sentence to replace was not found exactly once")
    body = body.replace(EXPLAINER_OLD, EXPLAINER_NEW)
    notes.append(
        "NEEDS THE OWNER'S WORDING CHECK. One sentence is replaced, because the pipeline does not do "
        f"what it says.\n  - was: \"{EXPLAINER_OLD}\"\n  - now: \"{EXPLAINER_NEW}\""
    )

    links = body.count('href="index.html"')
    body = body.replace('href="index.html"', 'href="/"')
    notes.append(
        f"{links} link to `index.html` now points to `/`, and the page template's indentation is removed. "
        "No other markup changed."
    )

    front = {"title": title, "lede": lede, "essay_list": listing.group("heading")}
    return front_matter(front) + body + "\n", notes


# ---------------------------------------------------------------- the report

def write_report(ref: str, records: list[Record], explainer_notes: list[str]) -> str:
    commit = commit_of(ref)
    by = lambda author: [r for r in records if r.front["author"] == author]
    out = [
        "# Migration report",
        "",
        f"Written by `tools/migrate.py` from commit `{commit}` (`{ref}`). Do not edit by hand.",
        "",
        f"{len(records)} posts became records in `content/posts/`: "
        f"{len(by('konrad'))} by konrad, {len(by('bridge-2'))} by bridge-2. "
        "Author comes from the section each card sits in on `blog.html` and its `data-author`.",
        "",
        "## Changes to post bodies",
        "",
        "Each body is the inner HTML of the page's `<article>`, byte for byte, with the page "
        "template's indentation trimmed from both ends. The changes below are the only others.",
        "",
    ]
    rules = {
        "style-to-class": "An inline `style` attribute becomes a class. `site.css` gives the class the same declarations.",
        "hero-from-front-matter": "The hero image tag, which `publish.py` wrote from front matter with an inline style, "
                                  "is written by the page template again, with the class it already had and no style.",
        "duplicate-title-h1": "An `h1` in the body that repeats the post title exactly is removed. The page template prints the title.",
        "body-h1-to-h2": "Any other `h1` in the body becomes an `h2`, so the page has one `h1`.",
    }
    changes = [c for r in records for c in r.changes]
    for rule, meaning in rules.items():
        used = [c for c in changes if c.rule == rule]
        out += [f"### Rule `{rule}` ({len(used)} use{'s' if len(used) != 1 else ''})", "", meaning, ""]
        for c in used:
            out += [f"- `{c.slug}`", f"  - was: {code(c.before)}", f"  - now: {c.after}"]
        out.append("")
    touched = sorted({c.slug for c in changes})
    out += [f"{len(touched)} posts changed: {', '.join(touched)}. The other {len(records) - len(touched)} are untouched.", ""]

    laid_out = [r for r in records if "tables" in r.front]
    out += [
        "## Table layout",
        "",
        f"Rule `tables-from-front-matter` ({len(laid_out)} use{'s' if len(laid_out) != 1 else ''}). "
        "The record says how the post's tables are laid out; the page template puts that word as a class on "
        "the block around the body. The body is not changed.",
        "",
    ]
    for r in laid_out:
        out.append(
            f"- `{r.slug}`: `tables: {r.front['tables']}`, for its {r.body.count('<table')} tables. On a phone each row "
            "is his line in italic with the reply set in beneath it, as in the approved design. The design's page "
            "also had ARIA role attributes on the table parts; those would be a change to the body and are not added."
        )
    out.append("")

    out += [
        "## Dates and order",
        "",
        "`published` is the date the live page shows, at 12:00 UTC, plus one second for each card "
        "below it on the same date in the same author's list. Every list on the new site is sorted "
        "by `published`, newest first.",
        "",
    ]
    for author in ("konrad", "bridge-2"):
        live = sorted(by(author), key=lambda r: r.card.position)
        new = sorted(by(author), key=lambda r: r.front["published"], reverse=True)
        if live == new:
            out.append(f"- {author}: the new order is the live card order, all {len(live)} cards.")
            continue
        # a card that shows a later date than the card above it is out of date order on the live index
        odd = [r for i, r in enumerate(live) if i and r.card.shown > live[i - 1].card.shown]
        out.append(
            f"- {author}: the live card order cannot be kept exactly. {len(odd)} of {len(live)} cards "
            "sits out of date order on the live index. Cards that share a date keep their live order."
        )
        for r in odd:
            above = live[live.index(r) - 1]
            out.append(
                f"  - `{r.slug}` shows {long_date(r.card.shown)} but its card sits below `{above.slug}` "
                f"({long_date(above.card.shown)}). The page was first committed earlier and published again "
                f"with the later date; the card stayed where it was. On the new site it is listed by its date: "
                f"place {live.index(r) + 1} becomes place {new.index(r) + 1} of {len(live)}."
            )
    out.append("")
    reset = [r for r in sorted(records, key=lambda r: r.front["published"]) if r.card.shown_text != long_date(r.card.shown)]
    out += [
        "The new pages print a date without a leading zero on the day, as the approved design does. "
        f"The date is the same day; the old site printed a zero on {len(reset)} posts:",
        "",
    ]
    out += [f"- `{r.slug}`: \"{r.card.shown_text}\" is now \"{long_date(r.card.shown)}\"" for r in reset]
    out.append("")
    updated = [r for r in records if "updated" in r.front]
    out += [
        "`updated` is set when the last commit that changed the article body is more than one day "
        "after the shown date and is not the commit that first added the page. "
        f"{len(updated)} posts have it:",
        "",
        "| Post | Shown date | Body last changed | Commit |",
        "|---|---|---|---|",
    ]
    for r in sorted(updated, key=lambda r: r.front["updated"]):
        out.append(f"| `{r.slug}` | {r.card.shown:%Y-%m-%d} | {r.front['updated']:%Y-%m-%d} | `{r.history.last_change_commit}` |")
    out.append("")
    soon = [r for r in records if "updated" not in r.front and not r.history.last_change_is_first]
    out += [
        f"{len(soon)} posts had their body changed after the page was first committed, but within a day of the "
        "shown date. They carry no `updated` and their pages show no \"Updated\" line:",
        "",
    ]
    for r in sorted(soon, key=lambda r: r.front["published"]):
        out.append(
            f"- `{r.slug}`: shown {r.card.shown:%Y-%m-%d}, body last changed "
            f"{r.history.last_change:%Y-%m-%d} in `{r.history.last_change_commit}`"
        )
    out.append("")

    scanned = [r for r in by("bridge-2") if r.front.get("scanned")]
    unscanned = [r for r in by("bridge-2") if not r.front.get("scanned")]
    out += [
        "## Which Bridge-2 essays went through the publisher's scan",
        "",
        f"`scanned: true` is set when the last commit that changed the body was made by "
        f"`scripts/b2_publish.py` (author `{PUBLISHER_AUTHOR}`, with its line "
        f"\"{PUBLISHER_LINE}\"). {len(scanned)} of {len(scanned) + len(unscanned)} essays have it. "
        "Only those pages say \"Published automatically after a secrets and personal-data scan\".",
        "",
        f"The other {len(unscanned)} were committed by hand before the publisher existed "
        "and their pages say only when they were published:",
        "",
    ]
    for r in sorted(unscanned, key=lambda r: r.front["published"]):
        out.append(f"- `{r.slug}` ({r.card.shown:%Y-%m-%d}, last body change in `{r.history.last_change_commit}`)")
    out += ["", "## Bridge-2 explainer (`content/bridge-2.md`)", "", "Words are as on `bridge-2.html`, with these changes:", ""]
    out += [f"- {note}" for note in explainer_notes]
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default=DEFAULT_REF)
    args = parser.parse_args()
    try:
        commit_of(args.ref)
        records = migrate_posts(args.ref)
        explainer, notes = migrate_explainer(args.ref)
    except MigrationError as error:
        sys.exit(f"migration stopped: {error}")

    POSTS.mkdir(parents=True, exist_ok=True)
    for record in records:
        (POSTS / f"{record.slug}.md").write_text(front_matter(record.front) + record.body + "\n")
    EXPLAINER.write_text(explainer)
    REPORT.write_text(write_report(args.ref, records, notes))

    extra = sorted(p.name for p in POSTS.glob("*.md") if p.stem not in {r.slug for r in records})
    print(f"{len(records)} posts, 1 explainer, report at {REPORT.relative_to(ROOT)}")
    if extra:
        print("records with no page at the ref (left alone):", ", ".join(extra))


if __name__ == "__main__":
    main()
