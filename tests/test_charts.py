"""The charts on the home page, as part of the standing gate.

Every number a chart shows is in content/charts/ with the place it was read from, the page
shows those numbers and no others, and the bars are as long as the numbers say.

One test needs a clone of the benchmark repository, to prove that tools/chart_data.py makes
the same files again from the pinned commit. It is skipped, and says so, where there is none:

    git clone https://github.com/konradish/local-llm-benchmarks ../local-llm-benchmarks
    uv run pytest tests/test_charts.py -rs

or set LOCAL_LLM_BENCHMARKS to a clone kept somewhere else.
"""

from __future__ import annotations

import copy
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

import build
import charts
from conftest import ROOT

sys.path.insert(0, str(ROOT / "tools"))

import chart_data  # noqa: E402

FILES = sorted((ROOT / "content" / "charts").glob("*.yaml"))
DATA = {path: yaml.safe_load(path.read_text(encoding="utf-8")) for path in FILES}
CHARTS = [(path, chart) for path, data in DATA.items() for chart in data["charts"]]


def plain(words: str) -> str:
    return " ".join(words.replace("\u00a0", " ").split())


def drawn(site, chart_id: str):
    return site.pages["/"].find(id=f"chart-{chart_id}-t").find_parent("figure")


def number(length: str, unit: str) -> float:
    assert length.endswith(unit), f"{length} is not in {unit}"
    return float(length.removesuffix(unit))


def bars_of(svg) -> tuple[float, list[tuple[float, float]]]:
    """What the page draws: where the bars start, in em, and for each bar (its share of the width
    in percent, how far it is pulled left of the baseline in em). See bars() in charts.py."""
    inner = svg.find("svg")
    return number(inner["x"], "em"), [(number(r["width"], "%"), number(r["x"], "em")) for r in inner.find_all("rect")]


# ---------------------------------------------------------------- the data

def test_there_is_chart_data():
    assert FILES and CHARTS


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_value_names_its_source(path):
    data = charts.load(path, build.BuildError)   # the build's own check: a value without a source stops it
    assert re.fullmatch(r"[0-9a-f]{40}", data["commit"]), "a branch name or a short id is not one state of the repository"
    assert data["repo"].startswith("https://github.com/")
    assert data["seal"] == charts.seal(data)
    measured = [row for chart in data["charts"] for row in chart["rows"]] + data["table"]
    assert measured
    for found in measured:
        source = found["source"]
        assert set(source) == {"path", "line", "run", "key"} and all(source.values()), found
        assert isinstance(source["line"], int) and source["line"] >= 1, found
        assert isinstance(found["value"], (int, float)) and not isinstance(found["value"], bool), found
    for chart in data["charts"]:
        assert set(chart["printed"]) == {"path", "line"}, chart["id"]


@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_every_number_in_a_caption_or_label_is_inside_a_quoted_phrase(path, chart):
    """A caption may carry a number only inside a phrase that names the line it is quoted from."""
    quoted = [plain(word["say"]) for word in chart["words"]]
    for piece in [chart["caption"], *(row["label"] for row in chart["rows"])]:
        left = plain(piece)
        for phrase in sorted(quoted, key=len, reverse=True):
            left = left.replace(phrase, " ")
        assert not re.search(r"\d", left), f"{chart['id']}: a number outside every quoted phrase in {piece!r}"
    assert all(word["path"] and word["line"] >= 1 for word in chart["words"])


@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_chart_words_keep_his_rules(path, chart):
    """Plain labels: no dash used as punctuation, no exclamation mark, no emoji, and one word never."""
    for piece in [chart["caption"], *(row["label"] for row in chart["rows"])]:
        assert not re.search(r"[\u2014\u2013!]", piece), piece
        assert "expert" not in piece.lower(), piece
        assert all(ord(c) < 0x7f or c == "\u00a0" for c in piece), piece
    assert plain(chart["caption"]).lower().count(chart["unit"].lower()) == 1, "the unit is named once"
    assert not any(chart["unit"].lower() in row["label"].lower() for row in chart["rows"])


def test_at_most_two_charts_under_an_entry():
    """They are small and there are few of them. More than two turns the entry into a dashboard."""
    for path, data in DATA.items():
        assert len(data["charts"]) <= 2, path.name


def test_regenerating_from_the_pinned_commit_gives_the_same_files():
    clone = chart_data.default_clone()
    how = (f"clone {chart_data.REPO} to {clone}, or set LOCAL_LLM_BENCHMARKS to a clone, to run this proof")
    if not (clone / ".git").exists():
        pytest.skip(f"no clone of the benchmark repository at {clone}: {how}")
    has_commit = subprocess.run(["git", "-C", str(clone), "cat-file", "-e", chart_data.COMMIT + "^{commit}"], capture_output=True)
    if has_commit.returncode != 0:
        pytest.skip(f"the clone at {clone} does not have commit {chart_data.COMMIT}: run git fetch there")
    made = chart_data.generate(clone)
    assert sorted(made) == FILES, "a file under content/charts/ with no recipe, or a recipe with no file"
    for path, text in made.items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is not what tools/chart_data.py writes from {chart_data.COMMIT[:7]}"
    assert {data["commit"] for data in DATA.values()} == {chart_data.COMMIT}


# ---------------------------------------------------------------- the page

@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_the_values_on_the_page_are_the_values_in_the_data(site, path, chart):
    figure = drawn(site, chart["id"])
    values = [charts.shown(row["value"], chart["decimals"]) for row in chart["rows"]]
    texts = [text.get_text() for text in figure.svg.find_all("text")]
    assert texts == [piece for row, value in zip(chart["rows"], values) for piece in (row["label"], value)]
    link = figure.figcaption.find("a")
    assert link.get_text() == "Data"
    assert link["href"] == f"{DATA[path]['repo']}/blob/{DATA[path]['commit']}/{chart['data']}"
    link.extract()
    assert plain(figure.figcaption.get_text()) == plain(chart["caption"])


@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_each_bar_is_as_long_as_its_value_says(site, path, chart):
    """One baseline, and lengths in proportion at every width: the longest bar is the largest value."""
    svg = drawn(site, chart["id"]).svg
    start, bars = bars_of(svg)
    values = [row["value"] for row in chart["rows"]]
    assert len(bars) == len(values)
    for (share, pull), value in zip(bars, values):
        assert share == pytest.approx(100 * value / max(values), abs=0.001), value
        assert pull < 0, "a bar that starts right of the baseline"
    for column in (charts.NARROW, charts.WIDE, 2 * charts.WIDE):   # em of the chart's text
        shows = [share / 100 * column + pull for share, pull in bars]
        for length, value in zip(shows, values):
            assert length == pytest.approx(max(shows) * value / max(values), abs=0.01), (column, value)
        assert max(shows) >= charts.SHORTEST and start + max(shows) < column, column


@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_each_value_sits_at_the_tip_of_its_bar(site, path, chart):
    """The value is placed by the same percent as its bar, one gap past the tip, at every width."""
    svg = drawn(site, chart["id"]).svg
    start, bars = bars_of(svg)
    texts = svg.find_all("text", recursive=False)
    labels, values = texts[0::2], texts[1::2]
    assert len(labels) == len(values) == len(bars)
    for label, value, (share, pull) in zip(labels, values, bars):
        assert not label.get("x") and not label.get("dx"), "a label that does not start at the left edge"
        assert number(value["x"], "%") == share
        assert number(value["dx"], "em") == pytest.approx(start + charts.GAP + pull, abs=0.001)
        assert label["y"] == value["y"]


def test_a_chart_has_no_scale_of_its_own(site):
    """No viewBox, and no length in px or bare units: the text is the notes' text at every width
    and text size, and only the bars answer to the width."""
    for figure in site.pages["/"].select("figure.chart"):
        for tag in figure.find_all(["svg", "text", "rect"]):
            assert not tag.get("viewbox"), tag.name
            for name in ("x", "y", "dx", "width", "height", "rx"):
                if tag.get(name):
                    assert re.fullmatch(r"-?\d+(\.\d+)?(em|%)", tag[name]), f"<{tag.name} {name}={tag[name]}>"
        assert figure.find_all(["path", "line", "circle", "g"]) == []


def test_charts_under_one_entry_share_a_baseline(site):
    for path, data in DATA.items():
        starts = {bars_of(drawn(site, chart["id"]).svg)[0] for chart in data["charts"]}
        assert len(starts) == 1, path.name


def test_the_charts_sit_under_their_entry_and_his_sentence_is_whole(site):
    page = site.pages["/"]
    for path, data in DATA.items():
        entry = next(a for a in page.select("article.work") if a.h3.get_text() == data["work"])
        figures = entry.select("figure.chart")
        assert [f.svg.title["id"] for f in figures] == [f"chart-{c['id']}-t" for c in data["charts"]]
    assert len(page.select("figure.chart")) == len(CHARTS), "a chart outside the entries the files name"
    sentence = ("raising the micro-batch size from the default 512 to 2048 took prompt reading from 445 to 1,087 tokens/s, "
                "with no change in writing speed from an empty context.")
    assert sentence in plain(page.get_text())
    assert not page.select(".step")


@pytest.mark.parametrize("path,chart", CHARTS, ids=lambda v: v["id"] if isinstance(v, dict) else v.name)
def test_each_chart_has_a_title_and_a_description(site, path, chart):
    page = site.pages["/"]
    svg = drawn(site, chart["id"]).svg
    assert svg["role"] == "img"
    title, description = svg.find("title", recursive=False), svg.find("desc", recursive=False)
    assert plain(title.get_text()) == plain(chart["caption"])
    for row in chart["rows"]:   # the values are in the description too, for a reader who gets the picture as one image
        assert f"{row['label']}: {charts.shown(row['value'], chart['decimals'])}." in description.get_text()
    # The picture is named by its values. The figure's caption is read just before it, so a name
    # that repeated the caption would be heard twice.
    assert svg["aria-labelledby"] == description["id"]
    assert plain(chart["caption"]) not in plain(description.get_text())
    assert svg.find_parent("figure").figcaption is not None
    for name in (title["id"], description["id"]):
        assert len(page.find_all(id=name)) == 1, name


def test_no_inline_style_or_script_in_a_chart_and_no_colour_of_its_own(site):
    """Colour comes from the tokens in site.css through the .chart rules, so both themes work."""
    for figure in site.pages["/"].select("figure.chart"):
        for tag in [figure, *figure.find_all(True)]:
            assert tag.name not in ("style", "script"), tag.name
            for name, value in tag.attrs.items():
                assert name != "style" and not name.startswith("on"), f"<{tag.name} {name}>"
                assert name not in ("fill", "stroke", "color"), f"<{tag.name} {name}>"
                assert name == "href" or "#" not in str(value), f"<{tag.name} {name}>"
    css = (ROOT / "static" / "site.css").read_text()
    assert css.count("/* Charts under a Work entry") == 1
    block = re.sub(r"/\*.*?\*/", "", css[css.index("/* Charts under a Work entry"):], flags=re.S)
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b", block) == []
    assert ".chart rect{fill:var(--soft)}" in block and "fill:currentColor" in block
    assert f"max-width:{charts.WIDE:g}em" in block, "charts.py and site.css disagree on how wide a drawing may grow"
    # the chart styles are one block at the end of the stylesheet, and every rule in it is a chart's
    selectors = [s.strip() for s in re.findall(r"([^{}]+)\{", block) if not s.strip().startswith("@")]
    assert selectors and all(s.startswith(".chart") for s in selectors), selectors


def test_the_marks_stand_out_from_the_ground_in_both_themes():
    """The bars are filled with --soft. A mark needs 3:1 against the ground it is drawn on."""
    css = (ROOT / "static" / "site.css").read_text()
    tokens = dict((name, (light, dark)) for name, light, dark in
                  re.findall(r"--([a-z0-9-]+):light-dark\((#[0-9a-f]{6}),(#[0-9a-f]{6})\)", css))

    def luminance(colour: str) -> float:
        channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    for theme in (0, 1):
        light, dark = sorted((luminance(tokens["k-soft"][theme]), luminance(tokens["k-paper"][theme])), reverse=True)
        assert (light + 0.05) / (dark + 0.05) >= 3, "dark" if theme else "light"


def test_the_numbers_table_says_what_its_sources_say(site):
    """The table is his text and stays typed in home.yaml. Each cell is held to the run it came from."""
    page = site.pages["/"]
    for path, data in DATA.items():
        entry = next(a for a in page.select("article.work") if a.h3.get_text() == data["work"])
        columns = [th.get_text() for th in entry.select("table.figs thead th")]
        shown = {}
        for tr in entry.select("table.figs tbody tr"):
            for column, td in zip(columns, tr.find_all("td")):
                if td.get_text():
                    shown[(plain(tr.th.get_text()), column)] = td.get_text()
        sourced = {(cell["row"], cell["column"]): charts.shown(cell["value"], 0) for cell in data["table"]}
        assert shown == sourced, path.name


def test_the_home_page_with_its_charts_stays_under_150_kb(site):
    """HTML, the stylesheet and the two font files the home page sets text in; it shows no pictures.
    tests/test_site.py works out which fonts a page fetches; this is the plain sum for the page as it is."""
    assert site.pages["/"].find_all("img") == []
    files = ["index.html", "site.css", "fonts/literata-latin-wght-normal.woff2", "fonts/plex-sans.woff2"]
    assert sum((site.dist / file).stat().st_size for file in files) < 150_000


# ---------------------------------------------------------------- what stops the build

@pytest.fixture
def tree(tmp_path) -> Path:
    """The real home page and its charts, and one post, in a folder a test may change."""
    content = tmp_path / "content"
    shutil.copytree(ROOT / "content", content, ignore=shutil.ignore_patterns("posts"))
    (content / "posts").mkdir()
    front = {"title": "A Post", "author": "konrad", "published": "2026-01-02T12:00:00Z", "excerpt": "About.", "tags": []}
    (content / "posts" / "a-post.md").write_text("---\n" + yaml.safe_dump(front) + "---\n<p>Words.</p>\n")
    return content


def change(tree: Path, how) -> Path:
    path = tree / "charts" / FILES[0].name
    data = copy.deepcopy(DATA[FILES[0]])
    how(data)
    data["seal"] = charts.seal(data)   # as the script would write it, so the rule under test is the one that speaks
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def stops(tree: Path) -> str:
    with pytest.raises(build.BuildError) as stopped:
        build.build(content=tree, out=tree.parent / "out")
    return str(stopped.value)


def test_the_copied_tree_builds_with_its_charts(tree):
    build.build(content=tree, out=tree.parent / "out")
    assert (tree.parent / "out" / "index.html").read_text().count('<figure class="chart">') == len(CHARTS)


def test_a_home_page_with_no_chart_files_builds_without_charts(tree):
    shutil.rmtree(tree / "charts")
    build.build(content=tree, out=tree.parent / "out")
    assert "<svg" not in (tree.parent / "out" / "index.html").read_text()


def test_two_charts_under_one_entry_start_their_bars_on_one_line(site, tree):
    """The label column is the widest label of the entry, so the charts of an entry share a baseline."""
    def second(data):
        more = copy.deepcopy(data["charts"][0])
        more["id"] = "with-a-wider-label"
        more["rows"][0]["label"] = "micro-batch"
        more["words"] = [word for word in more["words"] if word["say"] != "512"]
        data["charts"].append(more)

    change(tree, second)
    build.build(content=tree, out=tree.parent / "out")
    page = BeautifulSoup((tree.parent / "out" / "index.html").read_text(), "html.parser")
    one, two = (figure.svg for figure in page.select("figure.chart"))
    alone = site.pages["/"].select_one("figure.chart").svg   # the first chart as the real page draws it
    assert bars_of(one)[0] == bars_of(two)[0] > bars_of(alone)[0]
    assert [text.get_text() for text in two.find_all("text")][0] == "micro-batch"


def drop_source(data): del data["charts"][0]["rows"][0]["source"]
def drop_line(data): del data["charts"][0]["rows"][1]["source"]["line"]
def drop_table_source(data): del data["table"][0]["source"]
def branch_name(data): data["commit"] = "main"
def short_commit(data): data["commit"] = data["commit"][:7]
def typed_number(data): data["charts"][0]["caption"] += " Three runs, 2 repeats."
def typed_label(data): data["charts"][0]["rows"][1]["label"] += " x2"
def unused_phrase(data): data["charts"][0]["words"].append({"say": "about 450", "path": "README.md", "line": 27})
def unit_twice(data): data["charts"][0]["caption"] += " In tokens/s."
def no_unit(data): data["charts"][0]["caption"] = data["charts"][0]["caption"].replace("tokens/s", "speed")
def unknown_kind(data): data["charts"][0]["kind"] = "pie"
def zero_value(data): data["charts"][0]["rows"][0]["value"] = 0
def text_value(data): data["charts"][0]["rows"][0]["value"] = "445"
def one_row(data): del data["charts"][0]["rows"][1:]
def other_entry(data): data["work"] = "Benchmarks"
def same_id(data): data["charts"].append(copy.deepcopy(data["charts"][0]))
def long_label(data): data["charts"][0]["rows"][1]["label"] += ", the bigger micro-batch that more than doubled prompt reading"
def extra_field(data): data["charts"][0]["colour"] = "red"


@pytest.mark.parametrize("how,why", [
    (drop_source, "row 1: a value without a source"),
    (drop_line, "row 2: source: missing field: line"),
    (drop_table_source, "table 1: a value without a source"),
    (branch_name, "commit must be a full commit id"),
    (short_commit, "commit must be a full commit id"),
    (typed_number, "the number 2 in"),
    (typed_label, "the number 2 in '-ub 2048 x2' is in no quoted phrase, so it has no source"),
    (unused_phrase, "'about 450' is in no caption or label"),
    (unit_twice, "the caption must name the unit, tokens/s, once"),
    (no_unit, "the caption must name the unit, tokens/s, once"),
    (unknown_kind, "kind must be one of: bars"),
    (zero_value, "value must be a number above zero"),
    (text_value, "value must be a number above zero"),
    (one_row, "a chart compares at least two rows"),
    (other_entry, "there is no Work entry called 'Benchmarks' in home.yaml"),
    (same_id, "is already used by"),
    (long_label, "shorten a label"),
    (extra_field, "unknown field: colour"),
], ids=lambda v: v.__name__ if callable(v) else None)
def test_a_chart_file_that_breaks_a_rule_stops_the_build_and_names_the_file(tree, how, why):
    path = change(tree, how)
    message = stops(tree)
    assert str(path) in message and why in message


@pytest.mark.parametrize("old,new", [
    ("value: 444.61", "value: 450.0"),          # a wrong value under a true source
    ("line: 7,", "line: 8,"),                   # a true value under another line
    ("model on the RTX", "model on my RTX"),    # a joining word changed, which no other rule reads
], ids=["value", "source", "caption"])
def test_a_chart_file_changed_by_hand_stops_the_build(tree, old, new):
    """The build has no clone to read. The seal is how it knows the file is not what the script wrote."""
    path = tree / "charts" / FILES[0].name
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")
    message = stops(tree)
    assert str(path) in message and "changed by hand" in message


def test_the_seal_does_not_change_with_the_order_of_the_fields():
    data = copy.deepcopy(DATA[FILES[0]])
    assert charts.seal(dict(reversed(list(data.items())))) == data["seal"]
    data["charts"][0]["rows"][0]["value"] += 0.01
    assert charts.seal(data) != data["seal"]


def test_values_are_printed_as_the_owner_prints_them():
    assert [charts.shown(v, d) for v, d in ((444.61, 0), (1086.91, 0), (48.16, 1), (39.51, 1), (1039.83, 0))] == \
        ["445", "1,087", "48.2", "39.5", "1,040"]


def test_the_generator_refuses_a_recipe_the_repository_does_not_bear_out():
    """Without the clone only the pure checks can run: a number that is part of a longer one is not that number."""
    assert chart_data.stands_alone("445", "read 445 to 1,087 (+144%)")
    assert chart_data.stands_alone("1,087", "read 445 to 1,087 (+144%)")
    assert not chart_data.stands_alone("087", "read 445 to 1,087 (+144%)")
    assert not chart_data.stands_alone("445", "read 1445 to 2,087")
    assert not chart_data.stands_alone("48", "48.2 (Q4_K_M) to 42.1")
    assert chart_data.micro_batch({"flags": "-ngl 99 --n-cpu-moe 33 -b 4096 -ub 2048"}) == "-ub 2048"
    assert chart_data.micro_batch({"flags": "-ngl 99 --n-cpu-moe 33 -fa on"}) == "-ub 512"
