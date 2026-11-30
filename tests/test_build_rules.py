"""What stops the build. Each test builds a small site from records written into a temp folder."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

import build
from conftest import ROOT

GOOD = {
    "title": "A Post",
    "author": "konrad",
    "published": "2026-01-02T12:00:00Z",
    "excerpt": "What it is about.",
    "tags": ["One"],
}
ESSAY = {**GOOD, "title": "An Essay", "author": "bridge-2"}


@pytest.fixture
def content(tmp_path) -> Path:
    folder = tmp_path / "content"
    (folder / "posts").mkdir(parents=True)
    shutil.copy(ROOT / "content" / "home.yaml", folder / "home.yaml")
    shutil.copy(ROOT / "content" / "bridge-2.md", folder / "bridge-2.md")
    return folder


def post(content: Path, name: str, front: dict, body: str = "<p>Words.</p>") -> Path:
    path = content / "posts" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + yaml.safe_dump(front, sort_keys=False) + "---\n" + body + "\n")
    return path


def run(content: Path) -> Path:
    out = content.parent / "out"
    build.build(content=content, out=out)
    return out


def page(out: Path, slug: str) -> BeautifulSoup:
    return BeautifulSoup((out / "blog" / f"{slug}.html").read_text(), "html.parser")


def stops(content: Path) -> str:
    with pytest.raises(build.BuildError) as stopped:
        run(content)
    return str(stopped.value)


def test_a_good_record_builds(content):
    post(content, "a-post.md", GOOD)
    post(content, "an-essay.md", ESSAY)
    out = run(content)
    assert page(out, "a-post").h1.string == "A Post"
    assert page(out, "an-essay").title.string == "An Essay · Bridge-2"


@pytest.mark.parametrize("field", sorted(GOOD))
def test_a_missing_field_stops_the_build_and_names_the_file(content, field):
    path = post(content, "a-post.md", {k: v for k, v in GOOD.items() if k != field})
    message = stops(content)
    assert str(path) in message and f"missing field: {field}" in message


def test_an_unknown_field_stops_the_build(content):
    path = post(content, "a-post.md", {**GOOD, "series": "one"})
    message = stops(content)
    assert str(path) in message and "unknown field: series" in message


@pytest.mark.parametrize("author", ["Konrad", "Bridge-2", "bridge2", "konrad odell", "", None, ["konrad"]])
def test_an_author_other_than_the_two_stops_the_build(content, author):
    path = post(content, "a-post.md", {**GOOD, "author": author})
    message = stops(content)
    assert str(path) in message and "author must be exactly konrad or bridge-2" in message


def test_a_duplicate_slug_stops_the_build_and_names_both_files(content):
    first = post(content, "2026/a-post.md", GOOD)
    second = post(content, "a-post.md", ESSAY)
    message = stops(content)
    assert "duplicate slug 'a-post'" in message and str(first) in message and str(second) in message


def test_a_record_without_front_matter_stops_the_build(content):
    path = content / "posts" / "a-post.md"
    path.write_text("<p>Words.</p>\n")
    assert str(path) in stops(content)


def test_a_file_name_that_is_not_a_slug_stops_the_build(content):
    path = post(content, "A Post.md", GOOD)
    assert str(path) in stops(content)


@pytest.mark.parametrize("published", ["2026-01-02", "2026-01-02T12:00:00", "yesterday", 20260102])
def test_published_needs_a_time_and_a_zone(content, published):
    path = post(content, "a-post.md", {**GOOD, "published": published})
    message = stops(content)
    assert str(path) in message and "published must be a timestamp" in message


def test_updated_before_published_stops_the_build(content):
    post(content, "a-post.md", {**GOOD, "updated": "2026-01-01T12:00:00Z"})
    assert "updated is earlier than published" in stops(content)


@pytest.mark.parametrize("body,problem", [
    ('<p style="color:red">Words.</p>', "inline style attribute"),
    ("<style>p{color:red}</style>\n\n<p>Words.</p>", "<style> element"),
    ("<script>alert(1)</script>\n\n<p>Words.</p>", "inline script"),
    ('<p onclick="go()">Words.</p>', "inline event handler onclick"),
    ('<p><a href="javascript:go()">Words.</a></p>', "javascript: address"),
])
def test_what_the_content_policy_would_block_stops_the_build(content, body, problem):
    path = post(content, "a-post.md", GOOD, body)
    message = stops(content)
    assert str(path) in message and problem in message


@pytest.mark.parametrize("body,address,directive", [
    ('<p><img src="https://example.com/x.png" alt=""></p>', "https://example.com/x.png", "img-src allows only 'self' data:"),
    ('<p><img src="//example.com/x.png" alt=""></p>', "//example.com/x.png", "img-src"),
    ('<p><img src="/x.png" srcset="/x.png 1x, https://example.com/x2.png 2x" alt=""></p>', "https://example.com/x2.png", "img-src"),
    ('<p><img src="http://konradodell.com/x.png" alt=""></p>', "http://konradodell.com/x.png", "img-src"),
    ('<script src="https://example.com/x.js"></script>\n\n<p>Words.</p>', "https://example.com/x.js", "script-src"),
    ('<link rel="stylesheet" href="https://example.com/x.css">\n\n<p>Words.</p>', "https://example.com/x.css", "style-src allows only 'self'"),
    ('<iframe src="https://example.com/" title="x"></iframe>', "https://example.com/", "frame-src allows only 'self'"),
    ('<video src="https://example.com/x.mp4"></video>', "https://example.com/x.mp4", "media-src allows only 'self'"),
])
def test_a_file_from_a_host_the_policy_does_not_name_stops_the_build(content, body, address, directive):
    """The browser would refuse to load it, so the page would be built with a hole in it."""
    path = post(content, "a-post.md", GOOD, body)
    message = stops(content)
    assert str(path) in message and f"loads {address}, and {directive}" in message


@pytest.mark.parametrize("body", [
    '<p><img src="/favicon.svg" alt=""></p>',
    '<p><img src="a-post/x.png" alt=""></p>',
    '<p><img src="https://konradodell.com/favicon.svg" alt=""></p>',
    '<p><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt=""></p>',
    '<script src="https://static.cloudflareinsights.com/beacon.min.js"></script>\n\n<p>Words.</p>',
    '<p><a href="https://example.com/">A link to another site is not a fetch.</a></p>',
])
def test_what_the_policy_allows_builds(content, body):
    post(content, "a-post.md", GOOD, body)
    assert (run(content) / "blog" / "a-post.html").is_file()


def test_the_build_reads_the_policy_from_the_headers_file(content, tmp_path):
    """One place states the policy. Allow a picture host there and the build allows it too."""
    static = tmp_path / "static"
    shutil.copytree(ROOT / "static", static)
    headers = (static / "_headers").read_text()
    (static / "_headers").write_text(headers.replace("img-src 'self' data:", "img-src 'self' data: https://example.com"))
    post(content, "a-post.md", GOOD, '<p><img src="https://example.com/x.png" alt=""></p>')
    build.build(content=content, out=tmp_path / "out", static=static)
    (static / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n")
    with pytest.raises(build.BuildError, match="expected one Content-Security-Policy line"):
        build.build(content=content, out=tmp_path / "out", static=static)


def test_a_script_from_a_file_and_the_json_ld_block_are_allowed(content):
    post(content, "a-post.md", GOOD, '<script src="/x.js"></script>\n\n<p>Words.</p>')
    scripts = page(run(content), "a-post").find_all("script")
    assert [(s.get("src"), s.get("type")) for s in scripts] == [(None, "application/ld+json"), ("/x.js", None)]


@pytest.mark.parametrize("front", [GOOD, ESSAY])
def test_updated_shows_an_updated_line(content, front):
    post(content, "a-post.md", {**front, "updated": "2026-01-09T08:00:00-06:00"})
    top = page(run(content), "a-post").article.find(class_="top")
    assert "Updated January 9, 2026" in top.get_text(" ", strip=True)
    assert [t["datetime"] for t in top.find_all("time")] == ["2026-01-02", "2026-01-09"]
    assert top.find("a") is None


@pytest.mark.parametrize("front", [GOOD, ESSAY])
def test_updated_anchor_links_the_updated_line_to_a_place_in_the_body(content, front):
    post(content, "a-post.md", {**front, "updated": "2026-01-09T08:00:00-06:00", "updated_anchor": "fix"},
         '<p>Words.</p>\n<blockquote id="fix">\n<p>Corrected.</p>\n</blockquote>')
    link = page(run(content), "a-post").article.find(class_="top").find("a")
    assert link["href"] == "#fix" and link.get_text(" ", strip=True) == "Updated January 9, 2026"


def test_updated_anchor_must_exist_in_the_body(content):
    path = post(content, "a-post.md", {**GOOD, "updated": "2026-01-09T08:00:00Z", "updated_anchor": "fix"})
    message = stops(content)
    assert str(path) in message and "#fix" in message


def test_updated_anchor_needs_updated(content):
    post(content, "a-post.md", {**GOOD, "updated_anchor": "fix"}, '<p id="fix">Words.</p>')
    assert "updated_anchor needs updated" in stops(content)


def test_only_a_scanned_essay_says_it_was_scanned(content):
    post(content, "by-hand.md", ESSAY)
    post(content, "scanned.md", {**ESSAY, "scanned": True})
    out = run(content)
    claim = "Published automatically after a secrets and personal-data scan"
    assert claim in page(out, "scanned").article.get_text(" ", strip=True)
    by_hand = " ".join(page(out, "by-hand").article.find(class_="top").get_text().split())
    assert claim not in by_hand and by_hand.endswith("that Konrad Odell runs. Published January 2, 2026.")


@pytest.mark.parametrize("front,message", [
    ({**GOOD, "scanned": True}, "scanned is for essays that came through the Bridge-2 publisher"),
    ({**ESSAY, "scanned": False}, "scanned can only be true"),
    ({**ESSAY, "scanned": "yes"}, "scanned can only be true"),
])
def test_scanned_cannot_be_claimed_loosely(content, front, message):
    post(content, "a-post.md", front)
    assert message in stops(content)


TABLE = "<table>\n<tbody>\n<tr>\n<td>What he said</td>\n<td>What it did</td>\n</tr>\n</tbody>\n</table>"


def test_tables_dialogue_puts_the_layout_on_the_post_body_and_leaves_the_body_alone(content):
    post(content, "a-post.md", {**GOOD, "tables": "dialogue"}, TABLE)
    post(content, "b-post.md", GOOD, TABLE)
    out = run(content)
    assert page(out, "a-post").find(class_="prose")["class"] == ["col", "prose", "dialogue"]
    assert page(out, "b-post").find(class_="prose")["class"] == ["col", "prose"]
    for slug in ("a-post", "b-post"):
        assert TABLE in (out / "blog" / f"{slug}.html").read_text()


@pytest.mark.parametrize("front,body,message", [
    ({**GOOD, "tables": "striped"}, TABLE, "tables can only be dialogue"),
    ({**GOOD, "tables": True}, TABLE, "tables can only be dialogue"),
    ({**GOOD, "tables": ["dialogue"]}, TABLE, "tables can only be dialogue"),
    ({**GOOD, "tables": "dialogue"}, "<p>Words.</p>", "the body has no table"),
])
def test_tables_takes_one_word_and_needs_a_table(content, front, body, message):
    path = post(content, "a-post.md", front, body)
    stopped = stops(content)
    assert str(path) in stopped and message in stopped


def test_a_hero_image_must_be_in_static(content):
    path = post(content, "a-post.md", {**GOOD, "hero": "hero.png"})
    message = stops(content)
    assert str(path) in message and "static/blog/a-post/hero.png" in message


def test_a_markdown_body_is_rendered(content):
    post(content, "a-post.md", GOOD, "## A heading\n\nSome *emphasis* and a \"quote\".")
    prose = page(run(content), "a-post").find(class_="prose")
    assert prose.h2["id"] == "a-heading" and prose.em.string == "emphasis"
    assert "“quote”" in prose.get_text()


@pytest.mark.parametrize("body,part", [
    ('<meta http-equiv="refresh" content="0; url=https://example.com/">', '<meta http-equiv="refresh"> at line'),
    ('<META HTTP-EQUIV="Refresh" content="5">', '<meta http-equiv="refresh"> at line'),
    ('<base href="https://example.com/">', "<base> at line"),
    ('<p>Words.</p>\n<base target="_blank">', "<base> at line"),
])
def test_a_page_that_would_send_the_reader_elsewhere_by_itself_stops_the_build(content, body, part):
    """The content policy has no word for these two, and a browser obeys both inside a post body."""
    path = post(content, "a-post.md", GOOD, body)
    message = stops(content)
    assert str(path) in message and "blog/a-post.html would send the reader elsewhere by itself" in message and part in message


def test_a_comment_that_holds_the_markup_of_the_list_of_other_posts_builds(content):
    post(content, "a-post.md", GOOD, '<p>Words.</p>\n<!-- <nav class="after"></nav> -->')
    out = run(content)
    assert len(page(out, "a-post").find_all("nav", class_="after")) == 1
    assert '<!-- <nav class="after"></nav> -->' in (out / "blog" / "a-post.html").read_text()


def test_a_post_with_a_list_of_other_posts_of_its_own_stops_the_build(content):
    post(content, "a-post.md", GOOD, '<p>Words.</p>\n<nav class="after"><p>Another list.</p></nav>')
    message = stops(content)
    assert "blog/a-post.html has 2 lists of other posts" in message and 'must not hold a <nav class="after">' in message


ALIGNED = """| left | middle | right |
|:---|:---:|---:|
| a | b | c |
"""


def test_a_table_with_aligned_columns_builds_and_keeps_its_alignment_as_classes(content):
    """Python-Markdown writes a column's alignment as an inline style, which the content policy blocks. The build
    writes it as a class instead, and the stylesheet has the rules."""
    post(content, "a-post.md", GOOD, ALIGNED)
    post(content, "an-essay.md", ESSAY, "| x | y |\n|---|---:|\n| a | b |\n")
    out = run(content)
    html = (out / "blog" / "a-post.html").read_text()
    assert "style=" not in html and "align=" not in html
    cells = [(cell.name, cell.get("class")) for cell in page(out, "a-post").find_all(["th", "td"])]
    assert cells == [(tag, [f"align-{side}"]) for tag in ("th", "td") for side in ("left", "center", "right")]
    assert [c.get("class") for c in page(out, "an-essay").find_all("td")] == [None, ["align-right"]]
    css = (ROOT / "static" / "site.css").read_text()
    for alignment in ("left", "center", "right"):
        assert f".prose .align-{alignment}{{text-align:{alignment}}}" in css, alignment


def test_an_inline_style_on_a_cell_still_stops_the_build(content):
    """The style check is not loosened: only what the table extension writes is rewritten."""
    post(content, "a-post.md", GOOD, '<table><tr><td style="text-align: right">a</td></tr></table>')
    assert "inline style attribute on <td>" in stops(content)


def test_a_level_1_heading_in_a_body_becomes_level_2_and_one_that_repeats_the_title_is_left_out(content):
    """The template prints the title as the one h1 of the page."""
    body = "# It's \"A Post\" -- again\n\nFirst words.\n\n# A later part\n\nMore.\n\n<h1 class=\"x\">Typed as HTML</h1>\n"
    post(content, "a-post.md", {**GOOD, "title": "It's \"A Post\" -- again"}, body)
    built = page(run(content), "a-post")
    assert [h.get_text() for h in built.find_all("h1")] == ["It’s “A Post” -- again"]
    prose = built.find(class_="prose")
    assert [(h.get_text(), h.get("id"), h.get("class")) for h in prose.find_all("h2")] == [
        ("A later part", "a-later-part", None), ("Typed as HTML", None, ["x"])]
    assert prose.find("p").get_text() == "First words."


def test_a_heading_inside_a_code_block_is_left_alone(content):
    post(content, "a-post.md", GOOD, "```\n# A Post\n<h1>A Post</h1>\n```\n")
    code = page(run(content), "a-post").find("pre").get_text()
    assert code == "# A Post\n<h1>A Post</h1>\n"


def test_title_and_excerpt_get_curly_quotes(content):
    post(content, "a-post.md", {**GOOD, "title": "I'm \"Here\"", "excerpt": "It's the agents' turn."})
    built = page(run(content), "a-post")
    assert built.h1.string == "I’m “Here”"
    assert built.find("meta", attrs={"name": "description"})["content"] == "It’s the agents’ turn."


@pytest.mark.parametrize("n,word", [(1, "One"), (4, "Four"), (13, "Thirteen"), (20, "Twenty"), (26, "Twenty-six"),
                                    (27, "Twenty-seven"), (40, "Forty"), (99, "Ninety-nine"), (100, "100")])
def test_counts_are_written_as_words(n, word):
    assert build.number_word(n) == word


def test_share_images_are_the_same_on_every_build(content):
    post(content, "a-post.md", GOOD)
    post(content, "an-essay.md", {**ESSAY, "title": "An Essay With a Title Long Enough to Wrap Onto a Second Line"})
    first = {p.name: p.read_bytes() for p in (run(content) / "og").glob("*.png")}
    second = {p.name: p.read_bytes() for p in (run(content) / "og").glob("*.png")}
    assert sorted(first) == ["a-post.png", "an-essay.png"]
    assert first == second
    assert first["a-post.png"] != first["an-essay.png"]


def test_a_title_too_long_for_the_share_image_stops_the_build(content):
    path = post(content, "a-post.md", {**GOOD, "title": "word " * 120})
    message = stops(content)
    assert str(path) in message and "too long to fit the share image" in message


def test_the_output_folder_is_emptied_first(content):
    post(content, "a-post.md", GOOD)
    out = content.parent / "out"
    (out / "blog").mkdir(parents=True)
    (out / "blog" / "left-over.html").write_text("old")
    run(content)
    assert not (out / "blog" / "left-over.html").exists()
    assert (out / "blog" / "a-post.html").exists()


def test_a_build_that_stops_leaves_the_output_folder_as_it_was(content):
    post(content, "a-post.md", GOOD)
    out = run(content)
    before = (out / "blog" / "a-post.html").read_text()
    post(content, "b-post.md", GOOD, '<p style="color:red">Words.</p>')
    stops(content)
    assert (out / "blog" / "a-post.html").read_text() == before and not (out / "blog" / "b-post.html").exists()


def test_the_build_will_not_empty_a_folder_that_is_not_an_output_folder(content, tmp_path):
    post(content, "a-post.md", GOOD)
    repo = tmp_path / "some-repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "keep.txt").write_text("keep")
    for out in (repo, content):
        with pytest.raises(build.BuildError, match="refusing to empty"):
            build.build(content=content, out=out)
    assert (repo / "keep.txt").read_text() == "keep" and (content / "home.yaml").exists()
