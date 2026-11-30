"""Charts under a Work entry on the home page, drawn at build time from sourced numbers.

    content/charts/<name>.yaml  ->  the charts under one Work entry

A chart file is written by tools/chart_data.py from a repository at a pinned commit. It is
not edited by hand. It names the Work entry it sits under and, for each chart, a kind, the
unit, a caption and rows of label and value. Every value names the file, line and key it was
read from. Every number in a caption or a label is inside a phrase that names the line of the
write-up it is quoted from. A value or a number with no source stops the build. So does a file
that is not as the script wrote it: the script seals each file, and a value changed by hand
breaks the seal.

This module checks the file and does the arithmetic: where each mark goes. The markup is
templates/_chart.html. The styles are the last block of static/site.css.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import yaml
from PIL import ImageFont

FILE_FIELDS = {"work", "repo", "commit", "seal", "charts"}
TABLE_FIELDS = {"row", "column", "value", "source"}   # one cell of the entry's numbers table
CHART_FIELDS = {"id", "kind", "unit", "decimals", "caption", "data", "rows", "printed", "words"}
ROW_FIELDS = {"label", "value", "source"}
SOURCE_FIELDS = {"path", "line", "run", "key"}
ID = re.compile(r"[a-z][a-z0-9-]{2,40}")
COMMIT = re.compile(r"[0-9a-f]{40}")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

# The drawing has no scale of its own. Its text is the text of the notes around it (.889rem in
# site.css), every length that belongs to the text is in em of that text, and only the bars are
# in percent of the width. So a narrower column shortens the bars and nothing else, and a reader
# who sets a larger text size gets larger labels and values, as in the notes.
TYPE = 16            # px the labels are measured at; every length below is in em of the chart's text
ROW = 1.625          # one bar and its label
BAR = .5
END = .125           # the bar's far end is rounded by this much; the end on the baseline is square
GAP = .5             # label to bar, and bar to value
NARROW = 18          # the text column of a 320 px phone: 288 px of 16 px text
WIDE = 22.375        # the text column of a 390 px phone; site.css lets the drawing grow no wider
SHORTEST = 7.5       # on the narrow column the longest bar may not be shorter than this
SLACK = 1.04         # room for a fallback face, which sets a little wider
FACE = "literata-latin-wght-normal.woff2"


def text(where: str, name: str, value: object, stop) -> str:
    if not isinstance(value, str) or not value.strip():
        raise stop(f"{where}: {name} must be text")
    return value


def fields(where: str, found: object, expected: set[str], stop, optional: frozenset = frozenset()) -> dict:
    if not isinstance(found, dict):
        raise stop(f"{where}: must be a list of fields")
    missing, unknown = sorted(expected - set(found)), sorted(set(found) - expected - optional)
    if missing:
        raise stop(f"{where}: missing field: {', '.join(missing)}")
    if unknown:
        raise stop(f"{where}: unknown field: {', '.join(unknown)}")
    return found


def cited(where: str, found: object, expected: set[str], stop) -> dict:
    """A source: a file in the repository and a line in it."""
    source = fields(where, found, expected, stop)
    text(where, "path", source["path"], stop)
    if type(source["line"]) is not int or source["line"] < 1:
        raise stop(f"{where}: line must be a line number")
    return source


def measured(where: str, found: dict, stop) -> None:
    """A value and where it was read: the file, the line, the run and the key."""
    if type(found["value"]) not in (int, float) or not found["value"] > 0:
        raise stop(f"{where}: value must be a number above zero")
    source = cited(f"{where}: source", found["source"], SOURCE_FIELDS, stop)
    text(f"{where}: source", "run", source["run"], stop)
    text(f"{where}: source", "key", source["key"], stop)


def seal(found: dict) -> str:
    """What tools/chart_data.py seals a chart file with: a digest of everything in it but the seal.
    A file changed by hand no longer matches its seal, so a wrong value under a true source stops
    the build even where there is no clone of the repository to read it against. This catches a
    slip. It does not catch someone who also writes a new seal; the proof against the repository
    is the script's --check and the test that runs it."""
    rest = {name: value for name, value in found.items() if name != "seal"}
    return hashlib.sha256(json.dumps(rest, sort_keys=True).encode()).hexdigest()


def plain(words: str) -> str:
    """Words as they are compared: a no-break space is a space."""
    return words.replace("\u00a0", " ")


def shown(value: float, decimals: int) -> str:
    """A value as the page prints it: 1086.91 -> 1,087."""
    return format(value, f",.{decimals}f")


def check(where: str, chart: object, stop) -> dict:
    """One chart as its file gives it, or the build stops and says why."""
    fields(where, chart, CHART_FIELDS, stop)
    if not isinstance(chart["id"], str) or not ID.fullmatch(chart["id"]):
        raise stop(f"{where}: id must be lower-case letters, digits and hyphens")
    where = f"{where}: {chart['id']}"
    if chart["kind"] not in KINDS:
        raise stop(f"{where}: kind must be one of: {', '.join(sorted(KINDS))}")
    caption, unit = text(where, "caption", chart["caption"], stop), text(where, "unit", chart["unit"], stop)
    if caption.lower().count(unit.lower()) != 1:
        raise stop(f"{where}: the caption must name the unit, {unit}, once")
    if type(chart["decimals"]) is not int or not 0 <= chart["decimals"] <= 3:
        raise stop(f"{where}: decimals must be 0 to 3")
    text(where, "data", chart["data"], stop)
    cited(f"{where}: printed", chart["printed"], {"path", "line"}, stop)

    rows = chart["rows"]
    if not isinstance(rows, list) or len(rows) < 2:
        raise stop(f"{where}: a chart compares at least two rows")
    for number, row in enumerate(rows, 1):
        at = f"{where}: row {number}"
        if not isinstance(row, dict) or "source" not in row:
            raise stop(f"{at}: a value without a source")
        fields(at, row, ROW_FIELDS, stop)
        text(at, "label", row["label"], stop)
        measured(at, row, stop)

    said = [caption, *(row["label"] for row in rows)]
    words = chart["words"]
    if not isinstance(words, list):
        raise stop(f"{where}: words must be a list")
    for number, word in enumerate(words, 1):
        at = f"{where}: words {number}"
        cited(at, word, {"say", "path", "line"}, stop)
        if not any(plain(text(at, "say", word["say"], stop)) in plain(piece) for piece in said):
            raise stop(f"{at}: {word['say']!r} is in no caption or label")
    for piece in said:
        covered = [False] * len(piece)
        for word in words:
            for match in re.finditer(re.escape(plain(word["say"])), plain(piece)):
                covered[match.start():match.end()] = [True] * (match.end() - match.start())
        for match in NUMBER.finditer(piece):
            if not all(covered[match.start():match.end()]):
                raise stop(f"{where}: the number {match.group()} in {piece!r} is in no quoted phrase, so it has no source")
    return chart


class Ruler:
    """The width of a piece of text in the page's own face, so a label is never clipped by its mark."""

    def __init__(self, static: Path, stop) -> None:
        try:
            self.font = ImageFont.truetype(str(static / "fonts" / FACE), TYPE, layout_engine=ImageFont.Layout.RAQM)
            self.font.set_variation_by_axes([400])
        except (OSError, ImportError, KeyError) as error:
            raise stop(f"static/fonts/{FACE}: cannot measure chart labels with it: {error}") from None

    def __call__(self, words: str) -> float:
        """In em of the chart's text."""
        return math.ceil(self.font.getlength(words, features=["tnum", "lnum"]) * SLACK) / TYPE


def em(length: float) -> str:
    return f"{round(length, 4):g}em"


def bars(chart: dict, values: list[str], labels: float, ruler: Ruler, where: str, stop) -> dict:
    """Horizontal bars from one baseline: a few values of one metric. The label sits left of
    its bar and the value at its tip.

    The bars start `start` em in, and the longest ends where its value still fits: it is the
    width less `taken` em. A bar for a share of the largest value is that share of it. No one
    length says "a share of the width less so many em", so the bar is drawn in an inner drawing
    that starts on the baseline: as wide as that share of the whole width, and pulled left by the
    same share of `taken`. The inner drawing cuts off what falls left of the baseline, which also
    leaves that end square. The value is placed the same way: a percent of the width and a shift in em."""
    start = labels + GAP
    taken = start + GAP + max(ruler(value) for value in values)
    if NARROW - taken < SHORTEST:
        raise stop(f"{where}: on a 320 px phone the labels leave {em(NARROW - taken)} for the bars, "
                   f"and they need {em(SHORTEST)}; shorten a label")
    top = max(row["value"] for row in chart["rows"])
    marks = []
    for index, (row, value) in enumerate(zip(chart["rows"], values)):
        share = row["value"] / top
        marks.append({
            "label": row["label"],
            "value": value,
            "baseline": em(index * ROW + ROW / 2 + 5.5 / TYPE),   # centres the figures on the bar
            "share": f"{round(100 * share, 3):g}%",
            "value_dx": em(start + GAP - share * taken),
            "bar_x": em(-share * taken),
            "bar_y": em(index * ROW + (ROW - BAR) / 2),
        })
    return {"height": em(len(marks) * ROW), "start": em(start), "bar": em(BAR), "end": em(END), "marks": marks}


KINDS = {"bars": bars}


def load(path: Path, stop) -> dict:
    try:
        found = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise stop(f"{path}: not valid YAML: {error}") from None
    fields(str(path), found, FILE_FIELDS, stop, optional=frozenset({"table"}))
    text(str(path), "work", found["work"], stop)
    if not isinstance(found["repo"], str) or not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", found["repo"]):
        raise stop(f"{path}: repo must be the address of a repository on github.com")
    if not isinstance(found["commit"], str) or not COMMIT.fullmatch(found["commit"]):
        raise stop(f"{path}: commit must be a full commit id, so every number is pinned to one state of the repository")
    if not isinstance(found["charts"], list) or not found["charts"]:
        raise stop(f"{path}: no charts")
    for chart in found["charts"]:
        check(str(path), chart, stop)
    sealed = seal(found)
    # The cells of the entry's numbers table, which stays typed in home.yaml. The build draws
    # nothing from them; the gate holds the table to them.
    if not isinstance(found.setdefault("table", []), list):
        raise stop(f"{path}: table must be a list")
    for number, cell in enumerate(found["table"], 1):
        at = f"{path}: table {number}"
        if not isinstance(cell, dict) or "source" not in cell:
            raise stop(f"{at}: a value without a source")
        fields(at, cell, TABLE_FIELDS, stop)
        text(at, "row", cell["row"], stop)
        text(at, "column", cell["column"], stop)
        measured(at, cell, stop)
    if found["seal"] != sealed:
        raise stop(f"{path}: this is not the file tools/chart_data.py wrote. Something in it was changed by hand, "
                   "so it has no source. Change the recipe in the script and run it")
    return found


def attach(home: dict, content: Path, static: Path, stop) -> None:
    """Give each Work entry its charts, ready for templates/_chart.html. An entry with none gets
    an empty list; a chart file that names no Work entry stops the build."""
    work = {item["name"]: item for item in home["work"]}
    for item in home["work"]:
        item["charts"] = []
    folder = content / "charts"
    seen: dict[str, Path] = {}
    ruler = None
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        found = load(path, stop)
        if found["work"] not in work:
            raise stop(f"{path}: there is no Work entry called {found['work']!r} in home.yaml")
        ruler = ruler or Ruler(static, stop)
        charts = found["charts"]
        # one label column for the charts of an entry, so their bars start on one line
        labels = max(ruler(row["label"]) for chart in charts for row in chart["rows"])
        for chart in charts:
            if chart["id"] in seen:
                raise stop(f"{path}: the chart id {chart['id']!r} is already used by {seen[chart['id']]}")
            seen[chart["id"]] = path
            where = f"{path}: {chart['id']}"
            values = [shown(row["value"], chart["decimals"]) for row in chart["rows"]]
            work[found["work"]]["charts"].append({
                "id": "chart-" + chart["id"],
                "kind": chart["kind"],
                "caption": chart["caption"],
                "described": " ".join(f"{row['label']}: {value}." for row, value in zip(chart["rows"], values)),
                "data_url": f"{found['repo']}/blob/{found['commit']}/{chart['data']}",
                **KINDS[chart["kind"]](chart, values, labels, ruler, where, stop),
            })
