"""The standing gate. `uv run pytest` builds the site and checks dist/.

A failure here means the tree must not be released.
"""

from __future__ import annotations

import ast
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest
from bs4 import BeautifulSoup, Comment

import build
from conftest import ROOT, SITE_URL, answer

sys.path.insert(0, str(ROOT / "scripts"))

import release as rel  # noqa: E402

ADDRESSES = [
    line.split("\t")
    for line in (ROOT / "tests" / "addresses.txt").read_text().splitlines()
    if line and not line.startswith("#")
]
ATOM = "{http://www.w3.org/2005/Atom}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
BAND = "Bridge-2 AI research agent"


# ---------------------------------------------------------------- addresses

def test_every_address_served_today_has_a_fate():
    assert len(ADDRESSES) == 95
    assert {row[1] for row in ADDRESSES} == {"keep", "redirect", "gone"}
    assert all(len(row) == 3 and row[2] for row in ADDRESSES if row[1] != "keep")


@pytest.mark.parametrize("address", [row[0] for row in ADDRESSES if row[1] == "keep"])
def test_a_kept_address_answers_200(site, address):
    assert answer(site.dist, address)[0] == 200


@pytest.mark.parametrize("address,target", [(row[0], row[2]) for row in ADDRESSES if row[1] == "redirect"])
def test_a_redirected_address_lands_on_a_200(site, address, target):
    assert answer(site.dist, address) == (307, target)
    assert answer(site.dist, target)[0] == 200


@pytest.mark.parametrize("address", [row[0] for row in ADDRESSES if row[1] == "gone"])
def test_a_removed_address_stays_removed(site, address):
    assert answer(site.dist, address)[0] == 404


def test_only_the_root_has_an_index(site):
    """A page is dist/x.html, never dist/x/index.html, so /x answers 200 and /x.html redirects to it."""
    assert [p.relative_to(site.dist).as_posix() for p in site.dist.rglob("index.html")] == ["index.html"]


def test_dist_holds_the_pages_and_static_files_and_nothing_else(site):
    static = {p.relative_to(ROOT / "static").as_posix() for p in (ROOT / "static").rglob("*") if p.is_file()}
    pages = {"index.html", "blog.html", "bridge-2.html", "404.html", "feed.xml", "sitemap.xml"}
    pages |= {f"blog/{slug}.html" for slug in site.records} | {f"og/{slug}.png" for slug in site.records}
    built = {p.relative_to(site.dist).as_posix() for p in site.dist.rglob("*") if p.is_file()}
    assert built == static | pages


# ---------------------------------------------------------------- every page

def test_there_is_a_page_for_everything(site):
    assert len(site.records) >= 30
    expected = {"/", "/blog", "/bridge-2", "/404"} | {f"/blog/{slug}" for slug in site.records}
    assert set(site.pages) == expected


def test_exactly_one_h1_on_each_page(site):
    assert {a: len(p.find_all("h1")) for a, p in site.pages.items() if len(p.find_all("h1")) != 1} == {}


def test_landmarks_and_a_skip_link_on_each_page(site):
    for address, page in site.pages.items():
        for landmark in ("header", "nav", "main", "footer"):
            assert page.body.find(landmark), f"{address}: no <{landmark}>"
        assert len(page.find_all("main")) == 1, address
        assert page.html.get("lang") == "en", address
        first_link = page.body.find("a")
        assert "skip" in first_link.get("class", []), f"{address}: the first link is not the skip link"
        target = first_link["href"]
        assert target.startswith("#") and page.find(id=target[1:]).name == "main", address


def test_no_inline_style_and_no_inline_script(site):
    """The Content-Security-Policy allows styles and scripts from files only.
    A JSON-LD block is data, not a script that runs, and is the one thing allowed."""
    for address, page in site.pages.items():
        assert page.find_all(style=True) == [], f"{address}: inline style attribute"
        assert page.find_all("style") == [], f"{address}: <style> element"
        for script in page.find_all("script"):
            assert script.get("src") or script.get("type") == "application/ld+json", f"{address}: inline script"
        for tag in page.find_all(True):
            handlers = [name for name in tag.attrs if name.lower().startswith("on")]
            assert handlers == [], f"{address}: inline event handler on <{tag.name}>"
            for name in ("href", "src"):
                assert not str(tag.get(name, "")).strip().lower().startswith("javascript:"), address


def test_pages_fetch_nothing_from_another_site(site):
    """Every picture, script, stylesheet, icon and frame comes from this site, as the policy requires."""
    for address, page in site.pages.items():
        for tag in page.find_all(["img", "script", "source", "iframe", "video", "audio", "track", "embed", "object", "link"]):
            if tag.name == "link" and not {"stylesheet", "icon"} & set(tag.get("rel", [])):
                continue
            targets = [tag.get(name) for name in ("src", "href", "data", "poster")]
            targets += [part.split()[0] for part in tag.get("srcset", "").split(",") if part.strip()]
            for target in filter(None, targets):
                assert target.startswith("data:") or internal(address if address != "/404" else "/", target), \
                    f"{address}: <{tag.name}> loads {target}"


def test_one_stylesheet_and_no_font_preloads(site):
    for address, page in site.pages.items():
        sheets = [link["href"] for link in page.find_all("link", rel="stylesheet")]
        assert sheets == ["/site.css"], address
        assert page.find_all("link", rel="preload") == [], address


def test_head_has_title_description_and_canonical(site):
    titles = {}
    for address, page in site.pages.items():
        title = page.title.string.strip()
        assert title, address
        titles.setdefault(title, []).append(address)
        assert page.find("meta", attrs={"name": "description"})["content"].strip(), address
        assert page.find("meta", attrs={"name": "author"})["content"].strip(), address
        canonical = page.find("link", rel="canonical")
        if address == "/404":
            assert canonical is None
            assert page.find("meta", attrs={"name": "robots"})["content"] == "noindex"
        else:
            assert canonical["href"] == SITE_URL + address
    shared = {t: a for t, a in titles.items() if len(a) > 1}
    assert not shared, "two pages share a title: " + "; ".join(f"{title!r} is the title of {', '.join(addresses)}" for title, addresses in shared.items())


def test_writing_page_description_is_its_opening_sentence(site):
    page = site.pages["/blog"]
    lede = " ".join(page.find(class_="lede").get_text().split())
    assert page.find("meta", attrs={"name": "description"})["content"] == lede
    counts = re.fullmatch(r"(\S+) posts are by Konrad Odell\. (\S+) essays are by Bridge-2, the AI research agent he runs\.", lede)
    assert counts.groups() == (build.number_word(len(site.posts("konrad"))), build.number_word(len(site.posts("bridge-2"))))


# ---------------------------------------------------------------- links

def links_of(page: BeautifulSoup) -> list[tuple[str, bool]]:
    """(address, was it written inside a post body) for each link, image and file a page refers to."""
    found = []
    for tag in page.find_all(["a", "link", "img", "script", "source"]):
        target = tag.get("href") or tag.get("src")
        if target:
            found.append((target, tag.find_parent(class_="prose") is not None))
    return found


def internal(address: str, target: str) -> str | None:
    """The path and fragment a target points to on this site, or None for another site."""
    absolute = urljoin(SITE_URL + address, target)
    parts = urlsplit(absolute)
    if parts.scheme not in ("http", "https") or parts.netloc != urlsplit(SITE_URL).netloc:
        return None
    return parts.path + ("#" + parts.fragment if parts.fragment else "")


def test_every_internal_link_resolves(site):
    broken = []
    for address, page in site.pages.items():
        for target, in_body in links_of(page):
            where = internal(address if address != "/404" else "/", target)
            if where is None:
                continue
            path, _, fragment = where.partition("#")
            status, result = answer(site.dist, path)
            if status == 307:
                # only old links inside post bodies may go through a redirect
                if not in_body:
                    broken.append(f"{address}: {target} is not the canonical form of {result}")
                path = result
                status, result = answer(site.dist, path)
            if status != 200:
                broken.append(f"{address}: {target} answers {status}")
            elif fragment and path in site.pages and not site.pages[path].find(id=fragment):
                broken.append(f"{address}: {target} has no element with id {fragment}")
    # The message is on one line and holds the list, because a door gives it back to the author of a post as the reason: pytest
    # cuts the list inside "assert [...] == []" to a few characters, and nobody could tell which link to fix.
    assert not broken, "internal links that do not work: " + "; ".join(broken)


def test_links_written_by_templates_are_root_absolute(site):
    """Internal links outside post bodies are /, /blog, /bridge-2, /blog/<slug> or a same-page #anchor."""
    odd = []
    for address, page in site.pages.items():
        canonical = page.find("link", rel="canonical")
        for target, in_body in links_of(page):
            if in_body or internal(address, target) is None:
                continue
            if canonical is not None and target == canonical["href"]:
                continue  # the canonical link is the one full address a template writes
            if not (target.startswith("/") or target.startswith("#")) or target.endswith(".html"):
                odd.append(f"{address}: {target}")
    assert odd == []


def test_stylesheet_fonts_exist(site):
    css = (site.dist / "site.css").read_text()
    urls = re.findall(r"url\(([^)]+)\)", css)
    assert len(urls) == 4
    for url in urls:
        assert (site.dist / url.strip("\"'")).is_file(), url


# ---------------------------------------------------------------- lists come from the records

def post_links(scope) -> list[str]:
    return [a["href"][len("/blog/"):] for a in scope.select('a[href^="/blog/"]')]


def test_writing_index_lists_every_post_newest_first(site):
    page = site.pages["/blog"]
    assert post_links(page.find(id="konrad")) == site.posts("konrad")
    assert post_links(page.find(id="bridge-2")) == site.posts("bridge-2")


def test_home_lists_his_posts_and_the_newest_three_essays(site):
    page = site.pages["/"]
    assert post_links(page.find(id="writing")) == site.posts("konrad")
    assert post_links(page.find(id="bridge-2")) == site.posts("bridge-2")[:3]
    assert f"Newest 3 of {len(site.posts('bridge-2'))}" in page.find(id="bridge-2").get_text(" ", strip=True)


def test_explainer_lists_every_essay_from_the_records(site):
    listing = site.pages["/bridge-2"].find("nav", class_="after")
    assert post_links(listing) == site.posts("bridge-2")


def test_month_groups_hold_only_their_month(site):
    for li in site.pages["/blog"].select("li.month"):
        month = li.find("time")["datetime"]
        for slug in post_links(li):
            assert site.records[slug]["published"].strftime("%Y-%m") == month


# ---------------------------------------------------------------- who wrote what

# The posts Konrad Odell wrote. A record's `author` field alone decides whose name a page carries,
# so the gate keeps a second copy for his posts in tests/konrad-posts.txt: one moves into or out of
# his name only when that list changes too. His door (scripts/publish_post.py) adds a new post's
# slug to it in the commit that adds the post. Everything else is Bridge-2's.
KONRAD_POSTS = {
    line.strip()
    for line in (ROOT / "tests" / "konrad-posts.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
}


def test_konrads_posts_are_the_listed_ones_and_the_rest_are_bridge_2s(site):
    authors = {slug: front["author"] for slug, front in site.records.items()}
    assert {slug for slug, author in authors.items() if author == "konrad"} == KONRAD_POSTS
    assert {author for slug, author in authors.items() if slug not in KONRAD_POSTS} == {"bridge-2"}


def test_a_bridge_2_page_says_so_and_one_of_konrads_does_not(site):
    for slug, front in site.records.items():
        page = site.pages[f"/blog/{slug}"]
        band = page.find(class_="band")
        title = page.title.string
        author = page.find("meta", attrs={"name": "author"})["content"]
        if front["author"] == "bridge-2":
            assert band and band.get_text(" ", strip=True).startswith(BAND), slug
            assert title.endswith(" · Bridge-2"), slug
            assert author.startswith("Bridge-2"), slug
            assert "b2" in page.main.get("class", []), slug
            assert "Written by Bridge-2" in page.find(class_="note").get_text(" ", strip=True), slug
            assert "Written by Bridge-2" in page.footer.get_text(" ", strip=True), slug
        else:
            assert front["author"] == "konrad"
            assert band is None, slug
            assert title.endswith(" · Konrad Odell") and "Bridge-2" not in title, slug
            assert author == "Konrad Odell", slug
            assert "b2" not in page.main.get("class", []), slug
            assert page.find(class_="by").get_text(" ", strip=True).startswith("Konrad Odell"), slug
            assert "Bridge-2" not in page.find("article").find(class_="top").get_text(), slug


def test_only_scanned_essays_claim_the_scan(site):
    claim = "Published automatically after a secrets and personal-data scan"
    for slug, front in site.records.items():
        top = site.pages[f"/blog/{slug}"].find("article").find(class_="top").get_text(" ", strip=True)
        assert (claim in top) == bool(front.get("scanned")), slug
    assert "reviews every essay" not in " ".join(p.get_text(" ") for p in site.pages.values())


def test_a_note_above_a_list_of_essays_claims_no_scan(site):
    """A note above a list speaks for every essay under it, and the essays published by hand
    before the publisher existed were not scanned. Only an essay's own page may say it was."""
    for address in ("/", "/blog"):
        note = site.pages[address].find(id="bridge-2").find(class_="note").get_text(" ", strip=True)
        assert note == "Written by Bridge-2, an autonomous AI research agent that Konrad Odell runs.", address


def test_a_post_shows_its_dates(site):
    for slug, front in site.records.items():
        top = site.pages[f"/blog/{slug}"].find("article").find(class_="top")
        stamps = [t["datetime"] for t in top.find_all("time")]
        expected = [front["published"].date().isoformat()]
        if "updated" in front:
            expected.append(front["updated"].date().isoformat())
            assert "Updated" in top.get_text()
        else:
            assert "Updated" not in top.get_text()
        assert stamps == expected, slug


def test_post_metadata(site):
    for slug, front in site.records.items():
        address = f"/blog/{slug}"
        page = site.pages[address]
        og = {m["property"]: m["content"] for m in page.find_all("meta", property=True)}
        assert og["og:type"] == "article" and og["og:url"] == SITE_URL + address, slug
        assert og["og:title"] and og["og:description"], slug
        data = json.loads(page.find("script", type="application/ld+json").string)
        assert data["@type"] == "Article" and data["url"] == SITE_URL + address, slug
        assert data["publisher"] == {"@type": "Person", "name": "Konrad Odell", "url": SITE_URL + "/"}
        if front["author"] == "konrad":
            assert data["author"] == data["publisher"], slug
        else:
            assert data["author"]["name"] == "Bridge-2" and data["author"]["description"], slug
            assert data["author"]["@type"] not in ("Person", "Organization", "SoftwareApplication"), slug


def test_every_post_has_a_share_image(site):
    for slug in site.records:
        page = site.pages[f"/blog/{slug}"]
        og = {m["property"]: m["content"] for m in page.find_all("meta", property=True)}
        assert og["og:image"] == f"{SITE_URL}/og/{slug}.png", slug
        assert answer(site.dist, f"/og/{slug}.png") == (200, f"og/{slug}.png"), slug
        header = (site.dist / "og" / f"{slug}.png").read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n", slug
        size = struct.unpack(">II", header[16:24])
        assert size == (1200, 630) == (int(og["og:image:width"]), int(og["og:image:height"])), slug
        assert page.find("meta", attrs={"name": "twitter:card"})["content"] == "summary_large_image", slug


# ---------------------------------------------------------------- feed and site map

def test_feed_has_one_entry_for_each_post_with_its_author(site):
    feed = ET.parse(site.dist / "feed.xml").getroot()
    assert feed.tag == ATOM + "feed"
    entries = feed.findall(ATOM + "entry")
    ids = [entry.find(ATOM + "id").text for entry in entries]
    assert ids == [f"{SITE_URL}/blog/{slug}" for slug in site.posts()]
    names = {"konrad": "Konrad Odell", "bridge-2": "Bridge-2"}
    for entry, slug in zip(entries, site.posts()):
        front = site.records[slug]
        assert [n.text for n in entry.findall(f"{ATOM}author/{ATOM}name")] == [names[front["author"]]], slug
        assert entry.find(ATOM + "updated").text == (front.get("updated") or front["published"]).isoformat().replace("+00:00", "Z")
        assert entry.find(ATOM + "published").text == front["published"].isoformat().replace("+00:00", "Z")
        assert entry.find(ATOM + "title").text and entry.find(ATOM + "summary").text, slug
    text = (site.dist / "feed.xml").read_text()
    assert "<email>" not in text and not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), "the feed carries an email address"


def test_sitemap_lists_every_page(site):
    urls = [loc.text for loc in ET.parse(site.dist / "sitemap.xml").getroot().iter(SITEMAP + "loc")]
    assert sorted(urls) == sorted(SITE_URL + address for address in site.pages if address != "/404")


# ---------------------------------------------------------------- weight

SERIF, SERIF_ITALIC = "fonts/literata-latin-wght-normal.woff2", "fonts/literata-latin-wght-italic.woff2"
SANS, SANS_ITALIC = "fonts/plex-sans.woff2", "fonts/plex-sans-italic.woff2"
ITALIC_TAGS = {"em", "i", "cite", "dfn", "var", "address"}


def fonts_fetched(page: BeautifulSoup) -> set[str]:
    """The font files a browser fetches for a page: one for each face some visible text is set in.

    This follows site.css: body is serif, .b2 and .band are sans, .k is serif again, code is
    the system's monospace. test_css_sets_faces_where_the_weight_check_expects fails if the
    stylesheet stops matching these rules. Checked against a real browser's request log
    when the site was built.
    """
    used = set()
    for text in page.body.find_all(string=True):
        if not text.strip() or isinstance(text, Comment):
            continue
        chain = [text.parent, *text.parent.parents]
        if any(el.name in ("script", "style", "code", "pre") for el in chain):
            continue
        sans = False
        for el in chain:  # nearest first
            classes = el.get("class") or []
            if "k" in classes:
                break
            if "b2" in classes or "band" in classes or (el.name == "h3" and el.find_parent(class_="month")):
                sans = True
                break
        italic = any(
            el.name in ITALIC_TAGS
            or "poem" in (el.get("class") or [])
            or (el.name in ("td", "th") and el.find_previous_sibling(["td", "th"]) is None and el.find_parent(class_="dialogue"))
            for el in chain
        )
        used.add({(False, False): SERIF, (False, True): SERIF_ITALIC, (True, False): SANS, (True, True): SANS_ITALIC}[(sans, italic)])
    return used


def picture_files(site, address: str) -> set[str]:
    """The picture files of a post: those its page shows, and every file in its own folder under
    blog/<slug>/ (a stray picture there is in the repository and on the host, shown or not)."""
    files = set()
    for img in site.pages[address].find_all("img"):
        where = internal(address, img["src"])
        assert where is not None, f"{address}: a picture from another site"
        files.add(answer(site.dist, where)[1])
    folder = site.dist / address[1:]
    if address.startswith("/blog/") and folder.is_dir():
        files |= {path.relative_to(site.dist).as_posix() for path in folder.rglob("*") if path.is_file()}
    return {name for name in files if name}


def pictures_weight(site, address: str) -> int:
    """Bytes of a post's picture files."""
    return sum((site.dist / file).stat().st_size for file in picture_files(site, address))


def markup_weight(site, address: str) -> int:
    """What a first visit downloads to show the page, pictures apart: its HTML, the stylesheet, and the
    font files it sets text in."""
    return (
        site.files[address].stat().st_size
        + (site.dist / "site.css").stat().st_size
        + sum((site.dist / font).stat().st_size for font in fonts_fetched(site.pages[address]))
    )


# The limits exist to catch template bloat, a font or a stylesheet that grew, and stray large files. They
# are not a limit on how long an essay is: Bridge-2's pages set text in the sans faces, so 160 KB of
# every essay page is its own stylesheet and fonts, and the longest essay so far is about 3,000 words.
HOME_LIMIT = 150_000                              # the home page, its pictures (it has none) included
PAGE_LIMITS = {"konrad": 200_000, "bridge-2": 300_000}   # a post's HTML, stylesheet and fonts
PICTURES_LIMIT = 1_000_000                        # the picture files of one post


def test_the_door_stops_copying_a_folder_of_pictures_at_the_limit_the_gate_has():
    assert rel.PICTURES_LIMIT == PICTURES_LIMIT


def test_home_page_weighs_under_150_kb(site):
    assert fonts_fetched(site.pages["/"]) == {SERIF, SANS}
    weight = markup_weight(site, "/") + pictures_weight(site, "/")
    assert weight < HOME_LIMIT, f"the home page, the stylesheet, the fonts and the pictures weigh {weight:,} bytes; the limit is {HOME_LIMIT:,}"


def test_every_post_page_weighs_under_its_limit(site):
    over = []
    for slug, front in sorted(site.records.items()):
        weight, limit = markup_weight(site, f"/blog/{slug}"), PAGE_LIMITS[front["author"]]
        if weight >= limit:
            over.append(f"{slug}: the page, the stylesheet and the fonts it loads weigh {weight:,} bytes; "
                        f"the limit for a post by {front['author']} is {limit:,}")
    assert not over, "; ".join(over)


def test_every_posts_pictures_weigh_under_1_mb(site):
    over = []
    for slug in sorted(site.records):
        weight = pictures_weight(site, f"/blog/{slug}")
        if weight >= PICTURES_LIMIT:
            over.append(f"{slug}: its pictures weigh {weight:,} bytes; the limit is {PICTURES_LIMIT:,} for each post")
    assert not over, "; ".join(over)


def test_each_voice_fetches_only_its_own_faces(site):
    for slug, front in site.records.items():
        fonts = fonts_fetched(site.pages[f"/blog/{slug}"])
        if front["author"] == "konrad":
            assert fonts <= {SERIF, SERIF_ITALIC}, slug
        else:
            assert SERIF_ITALIC not in fonts and {SERIF, SANS} <= fonts, slug


# ---------------------------------------------------------------- the stylesheet

def css_rules(css: str) -> list[tuple[str, str]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", css)]


def test_css_sets_faces_where_the_weight_check_expects():
    rules = css_rules((ROOT / "static" / "site.css").read_text())
    family = {
        sel: re.search(r"var\(--(serif|sans|mono)\)", body).group(1)
        for sel, body in rules
        if re.search(r"(?:^|;)\s*font(?:-family)?\s*:[^;]*var\(--(?:serif|sans|mono)\)", body)
    }
    assert family == {
        "body": "serif", ".b2": "sans", ".k": "serif", ".band": "sans", ".month h3": "sans",
        ".prose code": "mono", ".prose pre": "mono",
    }
    italic = sorted(sel for sel, body in rules if "font-style:italic" in body and "font-family" not in body)
    assert italic == [".dialogue tr>:first-child", ".prose .poem"]


def test_each_table_layout_has_rules_in_the_stylesheet():
    """`tables: dialogue` in a record puts the class `dialogue` on the post body; site.css must style it."""
    css = (ROOT / "static" / "site.css").read_text()
    for layout in build.TABLE_LAYOUTS:
        assert f".{layout} table" in css and f".prose:not(.{layout}) table" in css, layout


def luminance(colour: str) -> float:
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def mix(ink: str, paper: str, share: float) -> str:
    """color-mix(in srgb, ink share, transparent) painted over paper."""
    return "#" + "".join(
        f"{round(int(ink[i:i + 2], 16) * share + int(paper[i:i + 2], 16) * (1 - share)):02x}" for i in (1, 3, 5)
    )


# every text colour and the ground it is read on
TEXT_ON_GROUND = [("k-ink", "k-paper"), ("k-soft", "k-paper"), ("b-ink", "b-paper"), ("b-soft", "b-paper"),
                  ("b-band-ink", "b-band")]


def test_text_colours_meet_4_5_to_1_in_both_themes():
    css = (ROOT / "static" / "site.css").read_text()
    tokens = dict(
        (name, (light, dark))
        for name, light, dark in re.findall(r"--([a-z0-9-]+):light-dark\((#[0-9a-f]{6}),(#[0-9a-f]{6})\)", css)
    )
    # every colour on the site is one of these tokens; a new one needs a pair in TEXT_ON_GROUND
    assert set(tokens) == {"k-paper", "k-ink", "k-soft", "k-rule", "b-paper", "b-ink", "b-soft", "b-rule",
                           "b-band", "b-band-ink"}
    assert len(re.findall(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S))) == 2 * len(tokens)
    assert not re.search(r"\b(?:rgb|hsl|oklch|oklab|lab|lch)a?\(", css)
    low = {}
    for theme in (0, 1):
        for text, ground in TEXT_ON_GROUND:
            pairs = {f"{text} on {ground}": (tokens[text][theme], tokens[ground][theme])}
            if text.endswith("-ink") and ground.endswith("-paper"):
                # code sits on the ink mixed into the paper at 8%
                pairs[f"{text} on code ground"] = (tokens[text][theme], mix(tokens[text][theme], tokens[ground][theme], 0.08))
            for name, (a, b) in pairs.items():
                if contrast(a, b) < 4.5:
                    low[f"{name} ({'dark' if theme else 'light'})"] = round(contrast(a, b), 2)
    assert low == {}


def test_headers_file_sets_the_policy_for_every_address():
    lines = [line for line in (ROOT / "static" / "_headers").read_text().splitlines() if line and not line.startswith("#")]
    assert lines[0] == "/*"
    headers = dict(line.strip().split(": ", 1) for line in lines[1:])
    assert set(headers) == {"Content-Security-Policy", "Strict-Transport-Security", "X-Content-Type-Options", "Referrer-Policy"}
    policy = dict(part.strip().split(" ", 1) for part in headers["Content-Security-Policy"].split(";"))
    assert policy == {
        "default-src": "'self'",
        "script-src": "'self' https://static.cloudflareinsights.com",
        "style-src": "'self'",
        "img-src": "'self' data:",
        "connect-src": "'self' https://cloudflareinsights.com",
        "frame-ancestors": "'none'",
        "form-action": "'none'",     # these two do not fall back to default-src
        "base-uri": "'none'",
    }
    assert "unsafe-inline" not in headers["Content-Security-Policy"]


def test_wrangler_config_serves_dist_with_cloudflares_default_html_handling():
    text = (ROOT / "wrangler.jsonc").read_text()
    config = json.loads(re.sub(r"^\s*//.*$", "", text, flags=re.M))
    assert config["name"] == "konradodell-site"
    assert config["assets"] == {"directory": "./dist", "html_handling": "auto-trailing-slash",
                                "not_found_handling": "404-page"}
    assert "routes" not in config and "route" not in config and "main" not in config


# ---------------------------------------------------------------- what the publishing doors rely on
#
# A door runs this file's tests on a tree before it commits (scripts/release.py, GATE), and the host
# runs them with every other test when it builds. The tests in tests/test_doors.py start the doors
# themselves, so a door leaves them out; nothing in that file may depend on the posts, or a post could
# pass the door's gate and fail the host's build. The next three tests keep that so.

def test_every_post_page_has_one_list_of_other_posts(site):
    """A post may change another post's page only inside this block (build.other_posts_spans). If the
    template stops writing it, every new essay would be refused; this test says so first."""
    posts = [address for address in site.files if address.startswith("/blog/")]
    assert len(posts) == len(site.records)
    for address in posts:
        assert len(site.pages[address].find_all("nav", class_="after")) == 1, address
        assert len(build.other_posts_spans(site.files[address].read_text())) == 1, address


def test_the_lists_a_post_may_change_are_built_pages(site):
    assert all((site.dist / name).is_file() for name in rel.LISTS)
    assert {"index", "blog", "bridge-2", "404", "feed", "sitemap", "og", "site", "resume"} <= rel.reserved_names(site.dist)


def test_no_test_the_doors_leave_out_reads_the_built_site():
    """The doors file is marked `doors` and a door's gate leaves it out. A test there that takes the `site`
    fixture would read the posts, and a post could then fail the host's build and not the door's gate."""
    tree = ast.parse((ROOT / "tests" / "test_doors.py").read_text())
    reading = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
               and any(arg.arg == "site" for arg in node.args.args)]
    assert reading == [], f"move these into tests/test_site.py: {reading}"

    def marked_doors(path: Path) -> bool:
        return any(isinstance(node, ast.Attribute) and node.attr == "doors" for node in ast.walk(ast.parse(path.read_text())))

    assert marked_doors(ROOT / "tests" / "test_doors.py")
    for name in ("test_site.py", "test_build_rules.py"):
        assert not marked_doors(ROOT / "tests" / name), f"{name} would be left out by a door's gate"


@pytest.mark.parametrize("page,cut,count", [
    ('x<nav class="after"><p>a</p></nav>y', "xy", 1),
    ('<nav class="x after y">a<nav>inner</nav></nav><nav class="after">b</nav>', "", 2),
    ('<!-- <nav class="after"></nav> --><nav class="after">a</nav>', '<!-- <nav class="after"></nav> -->', 1),
    ('<p title=\'<nav class="after">\'>a</p><nav class="after">b</nav>', '<p title=\'<nav class="after">\'>a</p>', 1),
    ('<script>var a = \'<nav class="after"></nav>\';</script>', '<script>var a = \'<nav class="after"></nav>\';</script>', 0),
    ('<nav class="before">a</nav>', '<nav class="before">a</nav>', 0),
    ('a<NAV CLASS="after">a</NAV >b', "ab", 1),
])
def test_a_list_of_other_posts_is_found_by_reading_the_page(page, cut, count):
    """What a browser would read as a nav element with the class `after`, not the same letters inside a
    comment, a script or an attribute."""
    assert build.split_other_posts(page) == (cut, count)
