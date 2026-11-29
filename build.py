"""Build konradodell.com: content/ + templates/ + static/ -> dist/.

    uv run build.py

Every page is rendered and checked first. Then dist/ is emptied, static/ is
copied in whole and the pages are written, so a build that stops leaves dist/
as it was. The build stops, naming the file, when a record is wrong (a missing
or unknown field, an author other than konrad or bridge-2, two posts with one
slug) or when a built page carries an inline style or an inline script, which
the Content-Security-Policy in static/_headers would block.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://konradodell.com"

AUTHORS = {
    "konrad": {"name": "Konrad Odell", "url": "/"},
    "bridge-2": {"name": "Bridge-2", "url": "/bridge-2"},
}
# What a schema.org reader is told Bridge-2 is: a named thing with a description, not a person.
BRIDGE_2_DESCRIPTION = "An autonomous AI research agent that Konrad Odell runs."

POST_REQUIRED = {"title", "author", "published", "excerpt", "tags"}
POST_OPTIONAL = {"updated", "updated_anchor", "hero", "scanned"}
PAGE_FIELDS = {"title", "lede", "essay_list"}
HOME_FIELDS = {"name", "role", "description", "bio", "links", "work", "earlier"}
HOME_LINKS = {"github", "linkedin", "email", "resume"}
WORK_FIELDS = {"name", "url", "text", "notes", "figures"}
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{2,80}")
MARKDOWN_EXTENSIONS = ["fenced_code", "tables", "toc", "smarty"]  # the set the old publish.py used
NEWEST_ON_HOME = 3
MORE_BY_BRIDGE_2 = 3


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


def render_markdown(body: str) -> str:
    return markdown.Markdown(extensions=MARKDOWN_EXTENSIONS).convert(body)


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
    html: str

    @property
    def url(self) -> str:
        return post_url(self.slug)

    @property
    def hero_url(self) -> str | None:
        return f"{self.url}/{self.hero}" if self.hero else None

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
        if not (static / "blog" / slug / hero).is_file():
            raise BuildError(f"{path}: hero image not found at static/blog/{slug}/{hero}")
    html = render_markdown(body)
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
        hero=hero, scanned=scanned, html=html,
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
                check_fields(path, note, {"lead", "text"}, {"step", "text_after"})
                if ("step" in note) != ("text_after" in note):
                    raise BuildError(f"{path}: {item['name']}: step and text_after go together")
            for name in ("html", "step"):
                note.setdefault(name, None)
        if "figures" in item:
            check_fields(path, item["figures"], {"lead", "caption", "columns", "rows"})
        for name in ("url", "figures"):
            item.setdefault(name, None)
    return home


def load_page(path: Path) -> dict:
    front, body = split_front_matter(path)
    check_fields(path, front, PAGE_FIELDS)
    return {**front, "html": render_markdown(body)}


# ---------------------------------------------------------------- what a page may not contain

class PageCheck(HTMLParser):
    """Finds what the Content-Security-Policy would block, and collects ids."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        where = f"line {self.getpos()[0]}"
        if "id" in a and a["id"]:
            self.ids.add(a["id"])
        if "style" in a:
            self.problems.append(f"inline style attribute on <{tag}> at {where}")
        if tag == "style":
            self.problems.append(f"<style> element at {where}")
        if tag == "script" and not a.get("src") and (a.get("type") or "").lower() != "application/ld+json":
            self.problems.append(f"inline script at {where}")
        for name, value in attrs:
            if name.startswith("on"):
                self.problems.append(f"inline event handler {name} on <{tag}> at {where}")
            if name in ("href", "src", "action") and (value or "").strip().lower().startswith("javascript:"):
                self.problems.append(f"javascript: address on <{tag}> at {where}")

    handle_startendtag = handle_starttag


def scan_page(html: str) -> PageCheck:
    check = PageCheck()
    check.feed(html)
    check.close()
    return check


def ids_in(html: str) -> set[str]:
    return scan_page(html).ids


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
    if post.hero:
        data["image"] = SITE_URL + post.hero_url
    text = json.dumps(data, ensure_ascii=False)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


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
    """Build the site. Returns {address: file written} for the pages."""
    home = load_home(content)
    posts = load_posts(content, static)
    explainer = load_page(content / "bridge-2.md")
    konrad = [p for p in posts if p.author == "konrad"]
    bridge = [p for p in posts if p.author == "bridge-2"]

    out = out.resolve()
    if out in (ROOT, *ROOT.parents) or (out / ".git").exists() or out in (content.resolve(), templates.resolve(), static.resolve()):
        raise BuildError(f"{out}: refusing to empty this folder")

    env = environment(templates)
    shared = {"site_url": SITE_URL, "home": home, "b2_count": len(bridge)}
    rendered: dict[str, str] = {}   # file -> text; nothing touches dist/ until every page has passed
    written: dict[str, Path] = {}

    def write(file: str, template: str, **values) -> None:
        if (static / file).exists():
            raise BuildError(f"{file}: a page and a file in static/ have the same address")
        text = env.get_template(template).render(**shared, **values)
        if file.endswith(".html"):
            problems = scan_page(text).problems
            if problems:
                source = values["post"].source if "post" in values else template
                raise BuildError(f"{source}: {file} would be blocked by the content policy: {'; '.join(problems)}")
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

    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(static, out)
    for file, text in rendered.items():
        (out / file).parent.mkdir(parents=True, exist_ok=True)
        (out / file).write_text(text, encoding="utf-8")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        written = build(out=args.out)
    except BuildError as error:
        sys.exit(f"build stopped: {error}")
    pages = sum(1 for file in written.values() if file.suffix == ".html")
    print(f"built {pages} pages, feed.xml and sitemap.xml into {args.out}")


if __name__ == "__main__":
    main()
