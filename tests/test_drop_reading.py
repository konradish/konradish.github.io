"""What a door reads from the file a drop is. These run on short texts, with no door and no site."""

from __future__ import annotations

import datetime as dt
import sys
import time

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import release as rel  # noqa: E402

TODAY = dt.date(2026, 11, 29)


def bomb(levels: int, field: str) -> str:
    """Front matter of a few hundred bytes whose alias is nine times the one before it, `levels` deep. Read as
    text, the value is nine to the power of `levels` items long: 440 bytes at nine levels took 24 seconds and
    2.2 GB to print, and one more level ten times that."""
    lines = ["a0: &a0 [x,x,x,x,x,x,x,x,x]"] + [f"a{i}: &a{i} [{','.join([f'*a{i - 1}'] * 9)}]" for i in range(1, levels)]
    key = f"a{levels - 1}"
    fields = {"date": f"title: t\nexcerpt: e\ndate: *{key}", "slug": f"title: t\nexcerpt: e\ndate: 2026-11-29\nslug: *{key}",
              "tags": f"title: t\nexcerpt: e\ndate: 2026-11-29\ntags: *{key}"}
    return "---\n" + "\n".join(lines) + "\n" + fields[field] + "\n---\n\nbody\n"


@pytest.mark.parametrize("field", ["date", "slug", "tags"])
def test_an_alias_in_the_front_matter_is_refused_and_nothing_is_expanded(field):
    """A drop is read by an unattended publisher that holds its lock while it reads. A few hundred bytes of
    aliases must be refused at once, not printed."""
    text = bomb(9, field)
    assert len(text) < 600
    started = time.monotonic()
    with pytest.raises(ValueError, match="alias") as refused:
        rel.parse_source(text, TODAY)
    assert time.monotonic() - started < 2.0, "the aliases were expanded before they were refused"
    assert len(str(refused.value)) < 400


def test_an_anchor_without_an_alias_is_only_a_label():
    fm, body = rel.parse_source("---\ntitle: &t Words\nexcerpt: e\ndate: 2026-11-29\n---\nBody.\n", TODAY)
    assert fm["title"] == "Words" and body == "Body.\n"


@pytest.mark.parametrize("value", ["[2026, 11, 29]", "{a: b}", "true", "1e400", "2026-11-29T99:00:00", "x" * 5000])
def test_a_date_that_is_not_a_date_is_refused_in_a_few_words(value):
    with pytest.raises(ValueError) as refused:
        rel.parse_source(f"---\ntitle: t\nexcerpt: e\ndate: {value}\n---\nBody.\n", TODAY)
    assert len(str(refused.value)) < 200, str(refused.value)


# --- a folder of pictures is copied under limits ------------------------------------------------------------------

import os  # noqa: E402


def folder_size(folder) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def test_a_folder_nested_far_too_deep_is_refused_without_a_traceback(tmp_path):
    """700 levels of folders gave a RecursionError, every run, for ever: the drop stayed in the inbox and nobody was told."""
    deep = tmp_path / "pictures" / "/".join(["a"] * 700)
    deep.mkdir(parents=True)
    (deep / "x.png").write_bytes(b"x")
    problems = rel.hold_folder(tmp_path / "pictures", tmp_path / "held")
    assert len(problems) == 1 and "more than" in problems[0] and "levels" in problems[0], problems
    assert rel.folder_digest(tmp_path / "pictures") is not None    # and the fingerprint reads it too
    ordinary = tmp_path / "ok" / "out" / "build"
    ordinary.mkdir(parents=True)
    (ordinary / "x.png").write_bytes(b"x")
    assert rel.hold_folder(tmp_path / "ok", tmp_path / "held-ok") == []


def test_a_folder_that_is_too_heavy_is_refused_before_it_is_copied(tmp_path):
    """A folder of 300 MB took 35 copies of itself (10.6 GB of temporary space, which on the host is memory) before the gate
    refused it for its weight. The copy stops at the limit on a post's pictures."""
    folder = tmp_path / "pictures"
    folder.mkdir()
    for number in range(3):
        with open(folder / f"big-{number}.png", "wb") as big:
            big.truncate(200_000_000)           # sparse, so the test costs nothing
    problems = rel.hold_folder(folder, tmp_path / "held")
    assert len(problems) == 1 and f"{rel.PICTURES_COPY_LIMIT:,}" in problems[0] and f"{rel.PICTURES_LIMIT:,}" in problems[0], problems
    assert folder_size(tmp_path / "held") <= rel.PICTURES_COPY_LIMIT + (1 << 16), "the copy went on past the limit"


def test_many_small_files_are_refused_too(tmp_path):
    folder = tmp_path / "pictures"
    folder.mkdir()
    for number in range(rel.PICTURE_FILES_LIMIT + 5):
        (folder / f"p{number}.png").write_bytes(b"x")
    problems = rel.hold_folder(folder, tmp_path / "held")
    assert len(problems) == 1 and "files" in problems[0], problems


@pytest.mark.parametrize("day", ["0001-01-01", "1970-01-01", "1999-12-31"])
def test_a_date_before_the_year_2000_is_refused_as_a_slip(day):
    """No post here is older than the web page it is on. 0001-01-01 and 1970-01-01 were published, and the feed and the site map
    still parsed, which is no reason for them to be a date."""
    with pytest.raises(ValueError, match="before the year 2000"):
        rel.parse_source(f"---\ntitle: t\nexcerpt: e\ndate: {day}\n---\nBody.\n", TODAY)
    assert rel.parse_source("---\ntitle: t\nexcerpt: e\ndate: 2000-01-01\n---\nBody.\n", TODAY)[0]["date"] == dt.date(2000, 1, 1)


@pytest.mark.parametrize("shape", ["[x](", "![x](", "<a "])
def test_an_essay_that_is_slow_to_render_is_refused_in_seconds(shape):
    """Python-Markdown took 192 seconds over a hundred kilobytes of "[x](", and the essay, once published, slowed every
    build after it (61 seconds for a plain build). The door renders a drop once, under a timer."""
    began = time.monotonic()
    with pytest.raises(rel.Refused, match="seconds to turn into a page"):
        rel.render_within(shape * (60_000 // len(shape)), "A title", seconds=1)
    assert time.monotonic() - began < 10, "the timer did not stop the rendering"


def test_an_ordinary_essay_renders_well_inside_the_limit_and_the_timer_is_put_away():
    import signal
    body = (ROOT / "content" / "bridge-2.md").read_text().split("---\n", 2)[2] * 20
    began = time.monotonic()
    rel.render_within(body, "A title")
    assert time.monotonic() - began < rel.RENDER_SECONDS
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0), "the timer was left running"
