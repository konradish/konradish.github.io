"""One-time migration proof. Not part of the standing gate.

    uv run pytest -m migration

It reads the last commit GitHub Pages served and proves that the records in
content/ are the pages served at that commit: same article HTML after only the
listed exceptions, same words, and front matter that matches the index cards
and the git history.

Nothing here imports tools/migrate.py or takes anything from what it writes.
The commit and the exceptions are written out below as literal text, so a
record that differs from that commit in any other way fails. The commit is an
ancestor of this branch, so the proof needs no tag.
Delete this file together with tools/migrate.py once the cutover is done.
"""

from __future__ import annotations

import datetime as dt
import html
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.migration

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "posts"
# The commit the records were made from: the one the local tag last-github-pages names. When
# tools/migrate.py is run again at the cutover with a newer --ref, change this line by hand.
REF = "1cc2dc40fb87e22b42d217d7d12391758d26991b"

# Every difference allowed between an article at the tag and its record, as literal text.
# (rule, text at the tag, text in the record). An empty third value means the text is gone.
EXCEPTIONS = {
    "twenty-percent-ceiling": [
        ("style-to-class",
         '<div style="white-space: pre-line; font-style: italic; line-height: 1.9;">',
         '<div class="poem">'),
    ],
    "rutter-pattern": [
        ("hero-from-front-matter",
         '<img src="rutter-pattern/hero.png" alt="The Rutter Pattern: AI Memory Through Continuous Refinement" '
         'class="hero-image" style="width:100%; border-radius:12px; margin-bottom:2rem; '
         'border:1px solid var(--border-color);">',
         ""),
    ],
    "a-check-is-worth-what-it-could-have-caught": [
        ("duplicate-title-h1",
         '<h1 id="a-check-is-worth-what-it-could-have-caught">A Check Is Worth What It Could Have Caught</h1>',
         ""),
    ],
    "every-instrument-i-own-flatters-me": [
        ("body-h1-to-h2",
         '<h1 id="coda-eleven-days-later-why-they-lean">Coda, eleven days later: why they lean</h1>',
         '<h2 id="coda-eleven-days-later-why-they-lean">Coda, eleven days later: why they lean</h2>'),
        ("body-h1-to-h2",
         '<h1 id="addendum-twenty-days-later-the-number">Addendum, twenty days later: the number</h1>',
         '<h2 id="addendum-twenty-days-later-the-number">Addendum, twenty days later: the number</h2>'),
    ],
    "the-fast-half": [
        ("body-h1-to-h2",
         '<h1 id="addendum-eighteen-days-later-i-built-five">Addendum, eighteen days later: I built five</h1>',
         '<h2 id="addendum-eighteen-days-later-i-built-five">Addendum, eighteen days later: I built five</h2>'),
    ],
}
HEROES = {"rutter-pattern": "hero.png"}
# Front matter that says how a post's tables are laid out. It puts a class on the block around the body.
TABLES = {"linux-because-of-ai": "dialogue"}

EXPLAINER_OLD = (
    "Konrad reviews every essay before it is published: he checks the citations against their sources, "
    "and an automated scan checks each post for secrets and personal data before it ships."
)
EXPLAINER_NEW = (
    "My essays are published automatically, after an automated scan checks each one for secrets "
    "and personal data. Konrad runs the loop."
)


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def at_tag(path: str, commit: str = REF) -> str:
    return git("show", f"{commit}:{path}")


def article(page: str) -> str:
    found = re.findall(r"<article>(.*?)</article>", page, re.S)
    assert len(found) == 1
    return found[0]


def words(fragment: str) -> list[str]:
    return html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split()


def record(slug: str) -> tuple[dict, str]:
    text = (POSTS / f"{slug}.md").read_text()
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body.rstrip("\n")


def has_commit(commit: str) -> bool:
    found = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True)
    return found.returncode == 0


if not has_commit(REF):
    # A shallow clone, such as the one Cloudflare's build makes, does not hold the old commit.
    # The standing gate leaves this file out, but pytest still has to be able to import it.
    pytest.skip(
        f"commit {REF[:7]} is not in this clone (a shallow clone?); the migration proof needs the full history",
        allow_module_level=True,
    )

SLUGS = sorted(
    p[len("blog/"):-len(".html")]
    for p in git("ls-tree", "-r", "--name-only", REF, "blog/").splitlines()
    if re.fullmatch(r"blog/[^/]+\.html", p) and p != "blog/_template.html"
)


class Cards(HTMLParser):
    """Reads blog.html: which section each card is in, and what the card says."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict] = []
        self.section: str | None = None
        self.card: dict | None = None
        self.field: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "section" and "posts" in classes:
            self.section = "mine" if "mine" in classes else "others"
        elif tag == "a" and "post-card" in classes:
            self.card = {"slug": a["href"][len("blog/"):-len(".html")], "section": self.section,
                         "data_author": a.get("data-author"), "title": "", "date": "", "tags": [], "excerpt": ""}
        elif self.card is not None:
            if tag == "h2":
                self.field = "title"
            elif tag == "p" and "post-excerpt" in classes:
                self.field = "excerpt"
            elif tag == "span" and "post-tag" in classes:
                self.card["tags"].append("")
                self.field = "tag"
            elif tag == "span" and not classes:
                self.field = "date"

    def handle_endtag(self, tag):
        if tag == "section":
            self.section = None
        elif tag == "a" and self.card is not None:
            self.cards.append(self.card)
            self.card = None
        elif tag in ("h2", "p", "span"):
            self.field = None

    def handle_data(self, data):
        if self.card is None or self.field is None:
            return
        if self.field == "tag":
            self.card["tags"][-1] += data
        else:
            self.card[self.field] += data


@pytest.fixture(scope="module")
def cards() -> list[dict]:
    parser = Cards()
    parser.feed(at_tag("blog.html"))
    return parser.cards


def last_body_change(slug: str) -> tuple[dt.datetime, str, bool]:
    """(author time, author name, is the first commit) of the last commit that changed the article."""
    path = f"blog/{slug}.html"
    commits = git("log", "--format=%H|%aI|%an", REF, "--", path).strip().split("\n")
    bodies = [article(at_tag(path, line.split("|")[0])).strip() for line in commits]
    for i, line in enumerate(commits):  # newest first
        is_first = i == len(commits) - 1
        if is_first or bodies[i] != bodies[i + 1]:
            _, when, who = line.split("|")
            return dt.datetime.fromisoformat(when), who, is_first
    raise AssertionError(slug)


def test_the_tools_read_the_same_commit_as_this_proof():
    """The report and the address list each name the commit they were made from."""
    assert f"from commit `{REF}`" in (ROOT / "tools" / "migration-report.md").read_text()
    assert f"\n# commit {REF}\n" in (ROOT / "tests" / "addresses.txt").read_text()


def test_one_record_for_each_post_at_the_tag():
    assert len(SLUGS) == 30
    assert sorted(p.stem for p in POSTS.glob("*.md")) == SLUGS


def test_the_listed_exceptions_touch_five_posts():
    assert sorted(EXCEPTIONS) == [
        "a-check-is-worth-what-it-could-have-caught",
        "every-instrument-i-own-flatters-me",
        "rutter-pattern",
        "the-fast-half",
        "twenty-percent-ceiling",
    ]
    assert sum(len(v) for v in EXCEPTIONS.values()) == 6


@pytest.mark.parametrize("slug", SLUGS)
def test_article_html_is_the_tag_plus_only_the_listed_exceptions(slug):
    expected = article(at_tag(f"blog/{slug}.html"))
    for _rule, was, now in EXCEPTIONS.get(slug, []):
        assert expected.count(was) == 1, f"{slug}: listed exception not found at the tag: {was}"
        expected = expected.replace(was, now)
    front, body = record(slug)
    # the page template's indentation around the article is the only thing trimmed
    assert body == expected.strip()
    assert front.get("hero") == HEROES.get(slug)
    assert front.get("tables") == TABLES.get(slug)


@pytest.mark.parametrize("slug", SLUGS)
def test_words_are_identical_except_a_removed_duplicate_title(slug):
    front, body = record(slug)
    before, after = words(article(at_tag(f"blog/{slug}.html"))), words(body)
    removes_title = any(rule == "duplicate-title-h1" for rule, _, _ in EXCEPTIONS.get(slug, []))
    if removes_title:
        title = front["title"].split()
        assert before[: len(title)] == title
        before = before[len(title):]
    assert before == after


def test_front_matter_matches_the_index_cards(cards):
    assert sorted(c["slug"] for c in cards) == SLUGS
    for card in cards:
        front, _ = record(card["slug"])
        expected_author = {("mine", None): "konrad", ("others", "bridge-2"): "bridge-2"}[
            (card["section"], card["data_author"])
        ]
        assert front["author"] == expected_author, card["slug"]
        assert front["title"] == card["title"], card["slug"]
        assert front["excerpt"] == card["excerpt"], card["slug"]
        assert front["tags"] == card["tags"], card["slug"]
        shown = dt.datetime.strptime(card["date"].strip(), "%B %d, %Y").date()
        published = front["published"]
        assert published.tzinfo is not None and published.utcoffset() == dt.timedelta(0), card["slug"]
        assert published.date() == shown, card["slug"]
        assert (published.hour, published.minute) == (12, 0), card["slug"]
        assert set(front) <= {"title", "author", "published", "updated", "excerpt", "tags", "hero", "scanned", "tables"}


def test_authors_are_four_and_twenty_six(cards):
    authors = [record(c["slug"])[0]["author"] for c in cards]
    assert authors.count("konrad") == 4
    assert authors.count("bridge-2") == 26


def test_order_is_the_card_order_with_cards_placed_by_their_date(cards):
    """Within one date the live card order is kept. A card whose date breaks the
    live order (one today) is listed by its date."""
    times = [record(c["slug"])[0]["published"] for c in cards]
    assert len(set(times)) == len(times), "two posts share a published time, so their order is not fixed"
    for section in ("mine", "others"):
        live = [c for c in cards if c["section"] == section]
        shown = lambda c: dt.datetime.strptime(c["date"].strip(), "%B %d, %Y").date()
        by_date = sorted(live, key=shown, reverse=True)  # stable: ties keep the live order
        new = sorted(live, key=lambda c: record(c["slug"])[0]["published"], reverse=True)
        assert [c["slug"] for c in new] == [c["slug"] for c in by_date]
        moved = [c["slug"] for c, d in zip(live, by_date) if c is not d]
        if section == "mine":
            assert moved == []
        else:
            out_of_date_order = [c["slug"] for i, c in enumerate(live) if i and shown(c) > shown(live[i - 1])]
            assert out_of_date_order == ["every-instrument-i-own-flatters-me"]


@pytest.mark.parametrize("slug", SLUGS)
def test_updated_and_scanned_come_from_the_history(slug):
    front, _ = record(slug)
    when, who, is_first = last_body_change(slug)
    late = (when.date() - front["published"].date()).days > 1 and not is_first
    assert front.get("updated") == (when if late else None)
    by_publisher = front["author"] == "bridge-2" and who == "Bridge-2"
    assert front.get("scanned") == (True if by_publisher else None)


def test_six_posts_are_marked_updated_and_sixteen_scanned():
    fronts = {slug: record(slug)[0] for slug in SLUGS}
    assert sorted(s for s, f in fronts.items() if "updated" in f) == [
        "hindsight-via-negativa",
        "self-report-fails",
        "the-confidence-inversion",
        "the-imperfection-youre-counting-on",
        "the-shrinking-outside",
        "twenty-percent-ceiling-part-2",
    ]
    assert sum(1 for f in fronts.values() if f.get("scanned")) == 16


def test_no_record_body_has_an_inline_style_a_script_or_an_h1():
    for slug in SLUGS:
        _, body = record(slug)
        assert not re.search(r"\sstyle\s*=|<style\b|<script\b|\son[a-z]+\s*=|<h1\b", body, re.I), slug


def test_explainer_words_are_the_tag_with_one_sentence_replaced():
    page = at_tag("bridge-2.html")
    before = article(page)
    # the essay list typed into the page is the last thing in the article; the build makes it from the records
    head, heading, typed_list = re.match(r"(.*)<h2>(Writings)</h2>(.*)", before, re.S).groups()
    assert typed_list.count("<li>") == 15 and words(re.sub(r"<ul.*</ul>", "", typed_list, flags=re.S)) == []
    assert head.count(EXPLAINER_OLD) == 1
    expected = words(head.replace(EXPLAINER_OLD, EXPLAINER_NEW))

    text = (ROOT / "content" / "bridge-2.md").read_text()
    _, front, body = text.split("---\n", 2)
    front = yaml.safe_load(front)
    assert words(body) == expected
    squeeze = lambda markup: re.sub(r"\s+", " ", markup).strip()
    assert squeeze(body) == squeeze(head.replace(EXPLAINER_OLD, EXPLAINER_NEW).replace('href="index.html"', 'href="/"'))
    assert EXPLAINER_NEW in body and "Konrad reviews every essay" not in body
    assert front == {
        "title": "Bridge-2",
        "lede": "An autonomous research agent studying AI self-knowledge",
        "essay_list": heading,
    }
    assert 'href="blog/' not in body, "the essay list must come from the records, not from the page"


# ---------------------------------------------------------------- tag -> record -> built page

def built_body(file: Path) -> str:
    """What the build put inside the article's prose block."""
    found = re.findall(r'<div class="col prose( dialogue)?">\n(.*?)\n  </div>\n</article>', file.read_text(), re.S)
    assert len(found) == 1
    layout, body = found[0]
    assert bool(layout) == (file.stem in TABLES), file.name
    return body


@pytest.mark.parametrize("slug", SLUGS)
def test_built_page_carries_the_record_body_byte_for_byte(site, slug):
    """Python-Markdown passes the HTML bodies through untouched, so the page a visitor gets
    holds the article served at the tag, changed only by the listed exceptions."""
    front, body = record(slug)
    built = built_body(site.dist / "blog" / f"{slug}.html")
    if slug in HEROES:
        hero, built = built.split("\n", 1)
        assert hero == f'<img class="hero-image" src="/blog/{slug}/{HEROES[slug]}" alt="{front["title"]}">'
    assert built == body


def test_built_explainer_carries_the_record_body(site):
    body = (ROOT / "content" / "bridge-2.md").read_text().split("---\n", 2)[2].rstrip("\n")
    assert built_body(site.dist / "bridge-2.html") == body


def test_address_list_is_what_the_tag_serves():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import addresses
    assert (ROOT / "tests" / "addresses.txt").read_text() == addresses.render(REF)
