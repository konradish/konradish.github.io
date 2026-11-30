"""Build konradodell.com: content/ + templates/ + static/ -> dist/.

    uv run build.py

Every page is rendered and checked first. Then dist/ is emptied, static/ is
copied in whole and the pages are written, so a build that stops leaves dist/
as it was. The build stops, naming the file, when a record is wrong (a missing
or unknown field, an author other than konrad or bridge-2, two posts with one
slug) or when a built page carries something the Content-Security-Policy in
static/_headers would block: an inline style, an inline script, or a picture,
script, stylesheet or frame from a host the policy does not name. It also stops on
the two things that policy lets through and that take a reader off the page with no
click: a <base> element and a <meta http-equiv="refresh">. And it stops on a post body (or the
explainer) that holds a script of any type, a frame, a form or a form control, or a meta, link or
base element: those are the template's, or are things the policy does not stop. A chart file under
content/charts/ stops it too, when a value has no source or the file is not as tools/chart_data.py
wrote it: see charts.py.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import shutil
import sys
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

import html5lib
import markdown
import yaml
from html5lib._tokenizer import HTMLTokenizer
from html5lib.constants import tokenTypes
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from PIL import Image, ImageDraw, ImageFont

import charts

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://konradodell.com"

AUTHORS = {
    "konrad": {"name": "Konrad Odell", "url": "/"},
    "bridge-2": {"name": "Bridge-2", "url": "/bridge-2"},
}
# What a schema.org reader is told Bridge-2 is: a named thing with a description, not a person.
BRIDGE_2_DESCRIPTION = "An autonomous AI research agent that Konrad Odell runs."

POST_REQUIRED = {"title", "author", "published", "excerpt", "tags"}
POST_OPTIONAL = {"updated", "updated_anchor", "hero", "scanned", "tables"}
TABLE_LAYOUTS = {"dialogue"}  # each is a class on the post body that site.css gives a table layout
PAGE_FIELDS = {"title", "lede", "essay_list"}
HOME_FIELDS = {"name", "role", "description", "bio", "links", "work", "earlier"}
HOME_LINKS = {"github", "linkedin", "email", "resume"}
WORK_FIELDS = {"name", "url", "text", "notes", "figures"}
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{2,80}")
# The hero is the name of a file in the post's own folder, never a path: static/blog/<slug>/<hero>.
HERO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}")
MARKDOWN_EXTENSIONS = ["fenced_code", "tables", "toc", "smarty"]  # the set the old publish.py used
ALIGNED_CELL = re.compile(r'<(th|td) align="(left|right|center)">')
NEWEST_ON_HOME = 3
MORE_BY_BRIDGE_2 = 3
SHARE_SIZE = (1200, 630)  # the picture a link to a post shows when it is shared


class BuildError(Exception):
    pass


def post_url(slug: str) -> str:
    """The one place a post's address is decided."""
    return f"/blog/{slug}"


# ---------------------------------------------------------------- reading content

def split_front_matter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not match:
        raise BuildError(f"{path}: no front matter (the file must start with a --- block)")
    try:
        front = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        raise BuildError(f"{path}: front matter is not valid YAML: {error}") from None
    if not isinstance(front, dict):
        raise BuildError(f"{path}: front matter must be a list of fields")
    return front, match.group(2)


def check_fields(path: Path, front: dict, required: set[str], optional: set[str] = frozenset()) -> None:
    missing = sorted(required - set(front))
    unknown = sorted(set(front) - required - optional)
    if missing:
        raise BuildError(f"{path}: missing field: {', '.join(missing)}")
    if unknown:
        raise BuildError(f"{path}: unknown field: {', '.join(unknown)}")


def timestamp(path: Path, name: str, value: object) -> dt.datetime:
    if isinstance(value, str):
        try:
            value = dt.datetime.fromisoformat(value)
        except ValueError:
            pass
    if not isinstance(value, dt.datetime) or value.tzinfo is None:
        raise BuildError(f"{path}: {name} must be a timestamp with a time zone, like 2026-11-23T12:00:00Z")
    return value


def text_field(path: Path, name: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"{path}: {name} must be text")
    return value


def typeset(text: str) -> str:
    """Straight quotes in a title or an excerpt become curly ones, as in the post bodies."""
    text = re.sub(r"(?<=[\w.,;:!?)\]])'", "’", text)
    text = text.replace("'", "‘")
    text = re.sub(r'(?<=[\w.,;:!?)\]’])"', "”", text)
    return text.replace('"', "“")


def render_markdown(body: str, title: str | None = None) -> str:
    """A body as HTML. With a title, the body is a post's: see one_h1."""
    # Python-Markdown writes a column's alignment as style="text-align: right;", and the content policy
    # blocks every inline style. Its own switch writes align="right" instead, and that becomes a class
    # the stylesheet has a rule for. Nothing else about a style is let through.
    converter = markdown.Markdown(extensions=MARKDOWN_EXTENSIONS, extension_configs={"tables": {"use_align_attribute": True}})
    rendered = ALIGNED_CELL.sub(r'<\1 class="align-\2">', converter.convert(body))
    return rendered if title is None else one_h1(rendered, title)


def words(fragment: str) -> str:
    """The text of a piece of HTML: tags out, entities read, each run of space as one."""
    return " ".join(unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def one_h1(body: str, title: str) -> str:
    """The page template prints the title as the page's one h1. So a level-1 heading in a
    body is written as an h2, with its id kept, and one that only repeats the title is left out.
    Essays are often written with a "# Title" first line; the old site printed the title twice."""
    as_heading = words(markdown.Markdown(extensions=MARKDOWN_EXTENSIONS).convert("# " + " ".join(title.split())))
    repeats = {as_heading, " ".join(title.split()), typeset(" ".join(title.split()))}

    def swap(match: re.Match) -> str:
        if words(match["text"]) in repeats:
            return ""
        return f"<h2{match['attrs'] or ''}>{match['text']}</h2>{match['gap']}"

    # The text of an h1 does not run over the start of another one. An h1 that is never closed then fails at once,
    # where a bare `.*?` read to the end of the page for each of them (a page of them took longer than a run).
    return re.sub(r"<h1(?P<attrs>\s[^>]*)?>(?P<text>(?:(?!<h1[\s>]).)*?)</h1>(?P<gap>\n?)", swap, body, flags=re.S)


@dataclass
class Post:
    slug: str
    source: Path
    author: str
    title: str
    excerpt: str
    tags: list[str]
    published: dt.datetime
    updated: dt.datetime | None
    updated_anchor: str | None
    hero: str | None
    scanned: bool
    tables: str | None
    html: str

    @property
    def url(self) -> str:
        return post_url(self.slug)

    @property
    def hero_url(self) -> str | None:
        return f"{self.url}/{self.hero}" if self.hero else None

    @property
    def share_url(self) -> str:
        return f"/og/{self.slug}.png"

    @property
    def author_name(self) -> str:
        return AUTHORS[self.author]["name"]

    @property
    def author_url(self) -> str:
        return AUTHORS[self.author]["url"]


def load_post(path: Path, static: Path) -> Post:
    front, body = split_front_matter(path)
    check_fields(path, front, POST_REQUIRED, POST_OPTIONAL)
    slug = path.stem
    if not SLUG.fullmatch(slug):
        raise BuildError(f"{path}: the file name must be lower-case letters, digits and hyphens, 3 to 81 long")
    author = front["author"]
    if not isinstance(author, str) or author not in AUTHORS:
        raise BuildError(f"{path}: author must be exactly konrad or bridge-2, not {author!r}")
    tags = front["tags"]
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise BuildError(f"{path}: tags must be a list of text")
    published = timestamp(path, "published", front["published"])
    updated = timestamp(path, "updated", front["updated"]) if "updated" in front else None
    if updated and updated < published:
        raise BuildError(f"{path}: updated is earlier than published")
    scanned = front.get("scanned", False)
    if scanned is not True and "scanned" in front:
        raise BuildError(f"{path}: scanned can only be true; leave it out otherwise")
    if scanned and author != "bridge-2":
        raise BuildError(f"{path}: scanned is for essays that came through the Bridge-2 publisher")
    hero = front.get("hero")
    if hero is not None:
        text_field(path, "hero", hero)
        if not HERO_NAME.fullmatch(hero):
            raise BuildError(f"{path}: hero must be the name of a picture in the post's folder (letters, digits, dot, hyphen, "
                             f"underscore), not {hero!r}")
        if not (static / "blog" / slug / hero).is_file():
            raise BuildError(f"{path}: hero image not found at static/blog/{slug}/{hero}")
    html = render_markdown(body, text_field(path, "title", front["title"]))
    if problems := body_problems(html):
        raise BuildError(f"{path}: {'; '.join(problems)}")
    tables = front.get("tables")
    if tables is not None:
        if not isinstance(tables, str) or tables not in TABLE_LAYOUTS:
            raise BuildError(f"{path}: tables can only be {' or '.join(sorted(TABLE_LAYOUTS))}; leave it out for plain tables")
        if "<table" not in html:
            raise BuildError(f"{path}: tables is set to {tables}, and the body has no table")
    anchor = front.get("updated_anchor")
    if anchor is not None:
        text_field(path, "updated_anchor", anchor)
        if updated is None:
            raise BuildError(f"{path}: updated_anchor needs updated")
        if anchor not in ids_in(html):
            raise BuildError(f"{path}: updated_anchor names #{anchor}, and nothing in the body has that id")
    return Post(
        slug=slug, source=path, author=author,
        title=typeset(text_field(path, "title", front["title"])),
        excerpt=typeset(text_field(path, "excerpt", front["excerpt"])),
        tags=tags, published=published, updated=updated, updated_anchor=anchor,
        hero=hero, scanned=scanned, tables=tables, html=html,
    )


def load_posts(content: Path, static: Path) -> list[Post]:
    seen: dict[str, Path] = {}
    posts = []
    for path in sorted((content / "posts").rglob("*.md")):
        post = load_post(path, static)
        if post.slug in seen:
            raise BuildError(f"{path}: duplicate slug {post.slug!r}, already used by {seen[post.slug]}")
        seen[post.slug] = path
        posts.append(post)
    if not posts:
        raise BuildError(f"{content / 'posts'}: no posts found")
    # newest first; the slug only breaks an exact tie so the order never depends on the file system
    return sorted(posts, key=lambda p: (p.published, p.slug), reverse=True)


def load_home(content: Path) -> dict:
    path = content / "home.yaml"
    try:
        home = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise BuildError(f"{path}: not valid YAML: {error}") from None
    if not isinstance(home, dict):
        raise BuildError(f"{path}: must be a list of fields")
    check_fields(path, home, HOME_FIELDS)
    check_fields(path, home["links"], HOME_LINKS)
    check_fields(path, home["earlier"], {"lead", "html"})
    for item in home["work"]:
        check_fields(path, item, {"name", "text"}, WORK_FIELDS - {"name", "text"})
        for note in item.setdefault("notes", []):
            if "html" in note:
                check_fields(path, note, {"html"})
            else:
                check_fields(path, note, {"lead", "text"})
            note.setdefault("html", None)
        if "figures" in item:
            check_fields(path, item["figures"], {"lead", "caption", "columns", "rows"})
        for name in ("url", "figures"):
            item.setdefault(name, None)
    return home


def load_page(path: Path) -> dict:
    front, body = split_front_matter(path)
    check_fields(path, front, PAGE_FIELDS)
    html = render_markdown(body)
    if problems := body_problems(html):
        raise BuildError(f"{path}: {'; '.join(problems)}")
    return {**front, "html": html}


# ---------------------------------------------------------------- what a page may not contain

def content_policy(static: Path) -> dict[str, list[str]]:
    """The Content-Security-Policy in static/_headers: each directive and the sources it allows."""
    path = static / "_headers"
    found = re.findall(r"^\s*Content-Security-Policy:\s*(.+)$", path.read_text(encoding="utf-8"), re.M)
    if len(found) != 1:
        raise BuildError(f"{path}: expected one Content-Security-Policy line, found {len(found)}")
    policy = {}
    for part in filter(str.strip, found[0].split(";")):
        name, *sources = part.split()
        policy[name] = sources
    return policy


# What a tag makes the browser fetch, and the directive that decides whether it may.
# A directive the policy leaves out falls back to default-src.
FETCHES = {
    ("img", "src"): "img-src", ("img", "srcset"): "img-src", ("source", "srcset"): "img-src",
    ("image", "href"): "img-src", ("image", "xlink:href"): "img-src", ("input", "src"): "img-src",
    ("video", "poster"): "img-src", ("script", "src"): "script-src",
    ("source", "src"): "media-src", ("video", "src"): "media-src", ("audio", "src"): "media-src",
    ("track", "src"): "media-src", ("iframe", "src"): "frame-src", ("frame", "src"): "frame-src",
    ("embed", "src"): "object-src", ("object", "data"): "object-src",
}
LINK_FETCHES = {"stylesheet": "style-src", "icon": "img-src"}
# Attributes that run script when they hold a javascript: address, and the one that old pages use to
# draw a picture behind any element.
ADDRESS_ATTRIBUTES = {"href", "src", "action", "formaction", "xlink:href", "data", "poster", "background"}


def allowed(address: str, sources: list[str]) -> bool:
    """Would a policy directive with these sources let a page on this site fetch the address?"""
    parts = urlsplit(address.strip())
    scheme = parts.scheme.lower() or ("https" if parts.netloc else "")
    if "*" in sources or (scheme and scheme + ":" in sources):
        return True
    if not scheme:
        return "'self'" in sources  # a path on this site
    origin = f"{scheme}://{parts.netloc.lower()}"
    return (origin == SITE_URL and "'self'" in sources) or origin in sources


# ---------------------------------------------------------------- reading a page as a browser does
#
# Every check below reads the tokens a browser's HTML parser makes of the text, and not a pattern over the text or the
# standard library's looser parser. The two disagree where it matters: the specification ends a comment at `<!-->`,
# `<!--->` and `--!>`, and a `<![CDATA[` opens a bogus comment that ends at the first `>`. A body that opened a comment
# that way hid a form, a meta refresh, a base element or a script from the checks, and a browser showed them. html5lib
# is the specification's tokenizer and tree builder in Python. The tree builder is run because it, not the tokenizer,
# decides when the text of a script, a style, a title or a textarea is only text.
#
# What a browser does with `<noscript>` depends on whether it runs scripts: with scripts the content is text, without
# them it is markup. A body can use the difference to put an element in one reading and not the other, so a text that
# holds that word is read both ways.

KINDS = {tokenTypes["Doctype"]: "doctype", tokenTypes["Characters"]: "text", tokenTypes["SpaceCharacters"]: "text",
         tokenTypes["StartTag"]: "start", tokenTypes["EndTag"]: "end", tokenTypes["Comment"]: "comment"}


class Token(NamedTuple):
    kind: str                  # doctype, text, start, end or comment
    name: str                  # the tag's name, in lower case, for a start or end tag
    data: object               # the text or the comment; for a start tag, its attributes as a dict (the first of a repeated one wins)
    start: tuple[int, int]     # (line, column) where the token begins: lines from 1, columns from 0
    end: tuple[int, int]


class _Tokens(HTMLTokenizer):
    """The specification's tokenizer, keeping each token it makes with the place it was found."""

    def __iter__(self):
        end = (1, 0)
        for token in super().__iter__():
            kind = KINDS.get(token["type"])
            if kind is not None:
                begin, end = end, self.stream.position()
                data = dict(token["data"]) if kind == "start" else token["data"] if kind in ("text", "comment") else None
                self.parser.tokens.append(Token(kind, token.get("name") or "", data, begin, end))
            yield token


class _Reader(html5lib.HTMLParser):
    def __init__(self) -> None:
        super().__init__(namespaceHTMLElements=False)
        self.tokens: list[Token] = []

    def _parse(self, stream, innerHTML=False, container="div", scripting=False, **kwargs):
        # html5lib's own, with the tokenizer that keeps what it makes (html5lib 1.1 is pinned: this is its private part)
        self.innerHTMLMode, self.container, self.scripting = innerHTML, container, scripting
        self.tokenizer = _Tokens(stream, parser=self, **kwargs)
        self.reset()
        self.mainLoop()


def read_html(text: str, *, fragment: bool = False, scripting: bool = False) -> list[Token]:
    """The tokens a browser's parser makes of this text, as a whole page, or as the inside of a div with `fragment`."""
    reader = _Reader()
    text = text.replace("\r\n", "\n").replace("\r", "\n")   # as the parser reads it, so that the positions are the text's
    if fragment:
        reader.parseFragment(text, "div", scripting=scripting)
    else:
        reader.parse(text, scripting=scripting)
    return reader.tokens


def read_both_ways(text: str, *, fragment: bool = False) -> list[list[Token]]:
    """The reading with scripts off, and (only when the text has a noscript in it) the reading with scripts on."""
    readings = [read_html(text, fragment=fragment)]
    if re.search("noscript", text, re.I):
        readings.append(read_html(text, fragment=fragment, scripting=True))
    return readings


class PageCheck:
    """Finds what the Content-Security-Policy would block, and collects ids."""

    def __init__(self, policy: dict[str, list[str]] | None = None) -> None:
        self.policy = policy
        self.problems: list[str] = []      # what the content policy would block
        self.leaves: list[str] = []        # what the policy lets through and still takes the reader elsewhere
        self.ids: set[str] = set()

    def fetched(self, tag: str, attrs: dict) -> list[tuple[str, str]]:
        """(directive, address) for everything this tag makes the browser fetch."""
        found = []
        if attrs.get("background"):
            found.append(("img-src", attrs["background"]))
        for (name, attr), directive in FETCHES.items():
            if name == tag and attrs.get(attr):
                values = [attrs[attr]]
                if attr == "srcset":
                    values = [part.split()[0] for part in attrs[attr].split(",") if part.strip()]
                found += [(directive, value) for value in values]
        if tag == "link" and attrs.get("href"):
            for rel in (attrs.get("rel") or "").lower().split():
                if rel in LINK_FETCHES:
                    found.append((LINK_FETCHES[rel], attrs["href"]))
        return found

    def add(self, problems: list[str], message: str) -> None:
        if message not in problems:
            problems.append(message)

    def handle_starttag(self, tag: str, a: dict, line: int) -> None:
        where = f"line {line}"
        if a.get("id"):
            self.ids.add(a["id"])
        if "style" in a:
            self.add(self.problems, f"inline style attribute on <{tag}> at {where}")
        if tag == "style":
            self.add(self.problems, f"<style> element at {where}")
        if tag == "base":
            self.add(self.leaves, f"<base> at {where} changes where every link after it goes")
        if tag == "meta" and (a.get("http-equiv") or "").strip().lower() == "refresh":
            self.add(self.leaves, f'<meta http-equiv="refresh"> at {where} moves the reader to another address')
        if tag == "script" and not a.get("src") and (a.get("type") or "").lower() != "application/ld+json":
            self.add(self.problems, f"inline script at {where}")
        for name, value in a.items():
            if name.startswith("on"):
                self.add(self.problems, f"inline event handler {name} on <{tag}> at {where}")
            # a browser drops tabs, line breaks and spaces inside an address before it reads the scheme
            if name in ADDRESS_ATTRIBUTES and re.sub(r"[\x00-\x20]", "", value or "").lower().startswith("javascript:"):
                self.add(self.problems, f"javascript: address on <{tag}> at {where}")
            if name == "ping":
                self.add(self.problems, f"ping attribute on <{tag}> at {where} makes the browser send a request when the link is followed")
        if self.policy is not None:
            for directive, address in self.fetched(tag, a):
                sources = self.policy.get(directive, self.policy.get("default-src", []))
                if not allowed(address, sources):
                    self.add(self.problems,
                             f"<{tag}> at {where} loads {address}, and {directive} allows only {' '.join(sources) or 'nothing'}")


def scan_page(html: str, policy: dict[str, list[str]] | None = None) -> PageCheck:
    check = PageCheck(policy)
    for tokens in read_both_ways(html):
        for token in tokens:
            if token.kind == "start":
                check.handle_starttag(token.name, token.data, token.start[0])
    return check


def ids_in(html: str) -> set[str]:
    return scan_page(html).ids


# What a post's own text may not hold, with the reason. A post body goes into the page's <main>; the
# head, the scripts and every address the page may use are the template's, and the header policy does not
# stop everything on this list: a form posts wherever its action says (the policy has no form-action), a
# meta or link element works from the body, and a script of any type is script.
BODY_ELEMENTS = {
    "script": "only the template writes a script block, JSON-LD included, so a post body holds none of any type",
    "iframe": "a frame shows another page inside this one",
    "frame": "a frame shows another page inside this one",
    "frameset": "a frame shows another page inside this one",
    "form": "a form sends what a reader types to the address it names",
    **{control: "a form control is for a form, and a post has no form" for control in
       ("input", "button", "select", "option", "optgroup", "textarea", "datalist", "output", "keygen")},
    "meta": "meta, link and base belong to the head, which the template writes",
    "link": "meta, link and base belong to the head, which the template writes",
    "base": "meta, link and base belong to the head, which the template writes",
}


def body_problems(html: str) -> list[str]:
    """The elements a post body may not hold, each named once, with the line of the body it first starts on. A start tag counts
    whether or not the parser then makes an element of it (a frame in a body is dropped), because it was written."""
    problems: list[str] = []
    seen: set[str] = set()
    for tokens in read_both_ways(html, fragment=True):
        for token in tokens:
            if token.kind == "start" and token.name in BODY_ELEMENTS and token.name not in seen:
                seen.add(token.name)
                problems.append(f"the body has a <{token.name}> element (line {token.start[0]} of the body): {BODY_ELEMENTS[token.name]}")
    return problems


def other_posts_spans(page: str, scripting: bool = False) -> list[tuple[int, int]]:
    """Where in a page each list of other posts starts and ends: every <nav> element with the class `after`, from its
    start tag to its end tag (to the end of the page when it is never closed), as a browser reads the page, so the same
    letters in a comment, a script or an attribute value are not a list. A list inside a list is another list. The
    positions are in the page with its line ends made plain."""
    text = page.replace("\r\n", "\n").replace("\r", "\n")
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    offset = lambda position: starts[position[0] - 1] + position[1]
    spans: list[tuple[int, int]] = []
    open_navs: list[int | None] = []      # for each nav still open: where it starts if it is a list, else None
    for token in read_html(text, scripting=scripting):
        if token.name != "nav":
            continue
        if token.kind == "start":
            open_navs.append(offset(token.start) if "after" in (token.data.get("class") or "").split() else None)
        elif token.kind == "end" and open_navs:
            began = open_navs.pop()
            if began is not None:
                spans.append((began, offset(token.end)))
    spans += [(began, len(text)) for began in open_navs if began is not None]
    return sorted(spans)


def list_counts(page: str) -> set[int]:
    """How many lists of other posts the page has, read with scripts off and, if it mentions noscript, with them on. A page is
    right when the set is {1}."""
    return {len(other_posts_spans(page, scripting)) for scripting in ((False, True) if re.search("noscript", page, re.I) else (False,))}


def split_other_posts(page: str) -> tuple[str, int]:
    """The page with its lists of other posts cut out, and how many there were."""
    text = page.replace("\r\n", "\n").replace("\r", "\n")
    spans = other_posts_spans(text)
    kept, last = [], 0
    for start, end in spans:
        if start >= last:       # a list inside a list goes with the one around it
            kept.append(text[last:start])
            last = end
    kept.append(text[last:])
    return "".join(kept), len(spans)


# ---------------------------------------------------------------- templates

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
       "sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_word(n: int) -> str:
    """4 -> Four, 26 -> Twenty-six. Past 99 the figure is used."""
    if n >= 100:
        return str(n)
    word = ONES[n] if n < 20 else TENS[n // 10 - 2] + ("-" + ONES[n % 10] if n % 10 else "")
    return word.capitalize()


def iso(moment: dt.datetime) -> str:
    text = moment.isoformat(timespec="seconds")
    return text[:-6] + "Z" if text.endswith("+00:00") else text


def iso_date(moment: dt.datetime) -> str:
    return moment.date().isoformat()


def long_date(moment: dt.datetime) -> str:
    return f"{moment:%B} {moment.day}, {moment.year}"


def by_month(posts: list[Post]) -> list[dict]:
    """Posts, already newest first, in groups of one calendar month."""
    months: list[dict] = []
    for post in posts:
        key = f"{post.published:%Y-%m}"
        if not months or months[-1]["iso"] != key:
            months.append({"iso": key, "label": f"{post.published:%b %Y}", "posts": []})
        months[-1]["posts"].append(post)
    return months


def json_ld(post: Post, home: dict) -> str:
    konrad = {"@type": "Person", "name": home["name"], "url": SITE_URL + "/"}
    if post.author == "konrad":
        author = konrad
    else:
        author = {"@type": "Thing", "name": "Bridge-2", "description": BRIDGE_2_DESCRIPTION,
                  "url": SITE_URL + AUTHORS["bridge-2"]["url"]}
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": post.title,
        "description": post.excerpt,
        "url": SITE_URL + post.url,
        "mainEntityOfPage": SITE_URL + post.url,
        "datePublished": iso(post.published),
        "dateModified": iso(post.updated or post.published),
        "author": author,
        "publisher": konrad,
    }
    data["image"] = SITE_URL + (post.hero_url or post.share_url)
    text = json.dumps(data, ensure_ascii=False)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


# ---------------------------------------------------------------- share images

def light_tokens(static: Path) -> dict[str, str]:
    """The light-theme colour of each token in site.css, so the pictures use the site's colours."""
    css = (static / "site.css").read_text(encoding="utf-8")
    return dict(re.findall(r"--([a-z0-9-]+):light-dark\((#[0-9a-f]{6}),#[0-9a-f]{6}\)", css))


class Pen:
    """Draws text from the font files in static/fonts/. Raqm layout is asked for by name, so a
    machine without it stops the build instead of spacing the letters differently."""

    def __init__(self, static: Path) -> None:
        self.fonts = static / "fonts"
        self.cache: dict[tuple[str, int, int], ImageFont.FreeTypeFont] = {}

    def font(self, file: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
        key = (file, size, weight)
        if key not in self.cache:
            try:
                font = ImageFont.truetype(str(self.fonts / file), size, layout_engine=ImageFont.Layout.RAQM)
                font.set_variation_by_axes([weight])
            except (OSError, ImportError, KeyError) as error:
                raise BuildError(f"static/fonts/{file}: cannot draw share images with it: {error}") from None
            self.cache[key] = font
        return self.cache[key]

    @staticmethod
    def wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
        lines, line = [], ""
        for word in text.split():
            longer = f"{line} {word}".strip()
            if line and font.getlength(longer) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        return lines + [line]


SERIF_FILE, SANS_FILE = "literata-latin-wght-normal.woff2", "plex-sans.woff2"


def share_image(post: Post, home: dict, pen: Pen, colour: dict[str, str]) -> Image.Image:
    """1200 x 630, in the post's author's treatment: the same faces, colours and band as its page."""
    width, height = SHARE_SIZE
    edge = 80
    bridge = post.author == "bridge-2"
    paper, ink, soft = (colour[("b-" if bridge else "k-") + name] for name in ("paper", "ink", "soft"))
    image = Image.new("RGB", SHARE_SIZE, paper)
    draw = ImageDraw.Draw(image)
    small = pen.font(SERIF_FILE, 28, 400)

    if bridge:
        draw.rectangle((0, 0, width, 104), fill=colour["b-band"])
        label = pen.font(SANS_FILE, 38, 600)
        draw.text((edge, 52), "Bridge-2", font=label, fill=colour["b-band-ink"], anchor="lm")
        draw.text((edge + label.getlength("Bridge-2") + 22, 54), "AI research agent",
                  font=pen.font(SANS_FILE, 30, 400), fill=colour["b-band-ink"], anchor="lm")
        title_top, title_file, title_weight = 160, SANS_FILE, 600
        foot = [f"Written by Bridge-2, an autonomous AI research agent that {home['name']} runs."]
    else:
        draw.text((edge, 86), home["name"], font=pen.font(SERIF_FILE, 38, 650), fill=ink, anchor="ls")
        draw.text((edge, 128), home["role"], font=small, fill=soft, anchor="ls")
        title_top, title_file, title_weight = 190, SERIF_FILE, 580
        foot = []
    foot.append(long_date(post.published))

    foot_top = height - edge - 40 * (len(foot) - 1)
    for size in range(84, 43, -4):
        font = pen.font(title_file, size, title_weight)
        lines = pen.wrap(post.title, font, width - 2 * edge)
        leading = round(size * 1.14)
        if title_top + leading * len(lines) <= foot_top - 60 and all(font.getlength(l) <= width - 2 * edge for l in lines):
            break
    else:
        raise BuildError(f"{post.source}: the title is too long to fit the share image")
    for index, line in enumerate(lines):
        draw.text((edge, title_top + leading * index), line, font=font, fill=ink, anchor="la")

    for index, line in enumerate(foot):
        draw.text((edge, foot_top + 40 * index), line, font=small, fill=ink if bridge and index == 0 else soft, anchor="ls")
    draw.text((width - edge, foot_top + 40 * (len(foot) - 1)), SITE_URL.split("://", 1)[1], font=small, fill=soft, anchor="rs")
    return image


def png(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, format="PNG", optimize=False, compress_level=9)
    return data.getvalue()


def environment(templates: Path) -> Environment:
    env = Environment(
        loader=FileSystemLoader(templates),
        autoescape=select_autoescape(["html", "xml"]),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    env.filters.update(iso=iso, iso_date=iso_date, long_date=long_date, number_word=number_word)
    return env


# ---------------------------------------------------------------- the build

def build(content: Path = ROOT / "content", out: Path = ROOT / "dist",
          templates: Path = ROOT / "templates", static: Path = ROOT / "static") -> dict[str, Path]:
    """Build the site. Returns {address: file written} for everything the build itself makes."""
    home = load_home(content)
    charts.attach(home, content, static, BuildError)   # each Work entry gets its charts from content/charts/
    posts = load_posts(content, static)
    explainer = load_page(content / "bridge-2.md")
    konrad = [p for p in posts if p.author == "konrad"]
    bridge = [p for p in posts if p.author == "bridge-2"]

    out = out.resolve()
    if out in (ROOT, *ROOT.parents) or (out / ".git").exists() or out in (content.resolve(), templates.resolve(), static.resolve()):
        raise BuildError(f"{out}: refusing to empty this folder")

    env = environment(templates)
    policy = content_policy(static)
    shared = {"site_url": SITE_URL, "home": home, "b2_count": len(bridge), "share_size": SHARE_SIZE}
    # Everything is made in memory first. Nothing touches dist/ until every page has passed,
    # and then the writes take a few milliseconds.
    rendered: dict[str, str] = {}
    pen, colour = Pen(static), light_tokens(static)
    pictures = {post.share_url[1:]: png(share_image(post, home, pen, colour)) for post in posts}
    for file in pictures:
        if (static / file).exists():
            raise BuildError(f"{file}: a share image and a file in static/ have the same address")
    written: dict[str, Path] = {}

    def write(file: str, template: str, **values) -> None:
        if (static / file).exists():
            raise BuildError(f"{file}: a page and a file in static/ have the same address")
        text = env.get_template(template).render(**shared, **values)
        if file.endswith(".html"):
            check = scan_page(text, policy)
            source = values["post"].source if "post" in values else template
            if check.problems:
                raise BuildError(f"{source}: {file} would be blocked by the content policy: {'; '.join(check.problems)}")
            if check.leaves:
                raise BuildError(f"{source}: {file} would send the reader elsewhere by itself: {'; '.join(check.leaves)}")
            if "post" in values and (counts := list_counts(text)) != {1}:
                lists = min(counts - {1}) if counts - {1} else 1
                raise BuildError(f"{source}: {file} has {lists} lists of other posts, and the template writes exactly one. "
                                 'A post must not hold a <nav class="after"> element of its own, or open anything that is not closed '
                                 "(a comment, a noscript) before the list.")
        rendered[file] = text
        written[values.get("path") or "/" + file] = out / file

    write("index.html", "home.html", path="/", voice="konrad", body_class="home",
          page_title=f"{home['name']} · {home['role']}", og_title=home["name"],
          description=home["description"], skip="Skip to content",
          konrad_posts=konrad, b2_newest=by_month(bridge[:NEWEST_ON_HOME]),
          b2_newest_count=min(NEWEST_ON_HOME, len(bridge)))

    writing_description = (
        f"{number_word(len(konrad))} posts are by {home['name']}. "
        f"{number_word(len(bridge))} essays are by Bridge-2, the AI research agent he runs."
    )
    write("blog.html", "writing.html", path="/blog", voice="konrad", body_class="",
          page_title=f"Writing · {home['name']}", og_title="Writing",
          description=writing_description, skip="Skip to the lists",
          konrad_posts=konrad, b2_months=by_month(bridge))

    for post in posts:
        mine = post.author == "konrad"
        others = [p for p in (konrad if mine else bridge) if p is not post]
        write(f"blog/{post.slug}.html", "post.html", path=post.url, voice=post.author, body_class="",
              page_title=f"{post.title} · {post.author_name}", og_title=post.title, og_type="article",
              description=post.excerpt, skip="Skip to the post" if mine else "Skip to the essay",
              post=post, json_ld=json_ld(post, home),
              more=others, more_months=by_month(others[:MORE_BY_BRIDGE_2]))

    write("bridge-2.html", "page.html", path="/bridge-2", voice="bridge-2", body_class="",
          page_title=f"{explainer['title']} · {home['name']}", og_title=explainer["title"],
          description=explainer["lede"], skip="Skip to the page",
          page=explainer, b2_months=by_month(bridge))

    write("404.html", "404.html", path=None, voice="konrad", body_class="",
          page_title=f"Page not found · {home['name']}", og_title="Page not found",
          description="There is no page at this address.", skip="Skip to content")

    newest = max(p.updated or p.published for p in posts)  # every list page changes when any post does
    write("feed.xml", "feed.xml", posts=posts, feed_updated=newest)
    entries = [{"path": path, "lastmod": newest} for path in ("/", "/blog", "/bridge-2")]
    entries += [{"path": p.url, "lastmod": p.updated or p.published} for p in posts]
    write("sitemap.xml", "sitemap.xml", entries=entries)

    # Empty the folder but keep the folder itself, so a running `wrangler dev` keeps watching it.
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        shutil.rmtree(old) if old.is_dir() and not old.is_symlink() else old.unlink()
    shutil.copytree(static, out, dirs_exist_ok=True)
    for file, text in rendered.items():
        (out / file).parent.mkdir(parents=True, exist_ok=True)
        (out / file).write_text(text, encoding="utf-8")
    for file, picture in pictures.items():
        (out / file).parent.mkdir(parents=True, exist_ok=True)
        (out / file).write_bytes(picture)
        written["/" + file] = out / file
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        written = build(out=args.out)
    except BuildError as error:
        sys.exit(f"build stopped: {error}")
    count = lambda suffix: sum(1 for file in written.values() if file.suffix == suffix)
    print(f"built {count('.html')} pages, {count('.png')} share images, feed.xml and sitemap.xml into {args.out}")


if __name__ == "__main__":
    main()
