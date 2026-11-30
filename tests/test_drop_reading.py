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
