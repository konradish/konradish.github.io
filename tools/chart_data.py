"""Write the chart data under content/charts/ from the benchmark repository at a pinned commit.

    uv run tools/chart_data.py --repo ../local-llm-benchmarks            # rewrite content/charts/
    uv run tools/chart_data.py --repo ../local-llm-benchmarks --check    # fail if a file would change

No number on a chart is typed. A recipe below names runs in the repository's data files. This
script reads them at COMMIT with `git show`, so the clone's working tree does not matter, and
writes each value with the file, the line and the key it came from. Before it writes, it checks:

- every value, rounded as the page prints it, is printed that way on the line of the write-up
  the recipe names, so the page rounds no further than the write-up does;
- every phrase a caption or a label quotes is on the line of the repository the recipe names;
- every number in a caption or a label is inside such a phrase (charts.py checks this again
  at every build).

It then seals the file with a digest of what it wrote. The build stops on a file that does not
match its seal, so a value changed by hand is caught where there is no clone to check it against.

The numbers table on the home page stays typed in content/home.yaml, because it is his text.
TABLE names the run behind each of its cells. The value and its place are written next to the
charts, and the gate holds the table to them.

A recipe that fails a check stops the script, and nothing is written.
To move to a newer commit: change COMMIT, run this, read the diff, and check the line numbers
in the recipes still point at the same sentences.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import charts  # noqa: E402

OUT = ROOT / "content" / "charts"
REPO = "https://github.com/konradish/local-llm-benchmarks"
COMMIT = "cc15dd6a04ea50d4d281d40948f6a3e56da4edbb"
LEDGER = "data/hydra-ledger.jsonl"           # one llama-bench run on each line: [mean, deviation] for each test
SCOREBOARD = "data/strata-scoreboard.csv"    # one Strata run on each line
CLIMB = "results/hydra-rtx2080-35b-a3b.md"   # the write-up of the 35B runs
HOME = ROOT / "content" / "home.yaml"


def default_clone() -> Path:
    """Where a clone of the benchmark repository is looked for when none is named."""
    return Path(os.environ.get("LOCAL_LLM_BENCHMARKS") or ROOT.parent / "local-llm-benchmarks")


class Stop(SystemExit):
    def __init__(self, why: str) -> None:
        super().__init__(f"chart data stopped: {why}")


def micro_batch(run: dict) -> str:
    """The micro-batch a run was given. A run with no -ub flag ran at llama.cpp's default,
    which the repository gives as 512 (README.md line 27, scripts/make_table.py line 43)."""
    flag = re.search(r"(?:^|\s)-ub\s+(\S+)", run["flags"])
    return f"-ub {flag.group(1) if flag else 512}"


def quant(run: dict) -> str:
    """The quant in a model's file name: Qwen3.6-35B-A3B-UD-Q4_K_M.gguf -> Q4_K_M."""
    return re.fullmatch(r".*?-(?:UD-)?(Q\d\w*)\.gguf", run["model"]).group(1)


FILES = [{
    "file": "local-llm-benchmarks.yaml",
    "work": "Local LLM benchmarks",
    "charts": [
        {
            # README.md line 27 and section 1 of the write-up: the pair at the same layer count.
            "id": "prompt-reading",
            "kind": "bars",
            "unit": "tokens/s",
            "decimals": 0,
            # The page's sentence says "one batch-size setting" and the bars are labelled with the flag.
            # "micro-batch" is his name for it, and ties the two. The flag is not spelled in the
            # caption: a browser may break a line after its hyphen.
            "caption": "Prompt reading, tokens/s, by micro-batch. The 35B model on the RTX\u00a02080\u00a08\u00a0GB.",
            "data": LEDGER,
            "test": "pp4096",
            "label": micro_batch,
            "runs": ["N33-ub512", "U-n33-ub2048"],
            "printed": (CLIMB, 35),
            "words": [
                ("Prompt reading", "README.md", 27),
                ("tokens/s", "README.md", 27),
                ("micro-batch", "README.md", 27),
                ("The 35B model", "README.md", 27),
                ("RTX\u00a02080\u00a08\u00a0GB", "README.md", 5),
                ("512", "README.md", 27),
                ("-ub 2048", "README.md", 27),
            ],
        },
        {
            # README.md line 30 and section 5 of the write-up: the best fitting split of each quant.
            "id": "write-speed-by-quant",
            "kind": "bars",
            "unit": "tokens/s",
            "decimals": 1,
            # tg128 is writing from an empty context (methodology.md line 10). These runs sit in the
            # setup that holds a 64K context, but "at 64K context" would name another measurement:
            # with 65,000 tokens in the context the same four runs wrote 38.1, 34.7, 34.3, 31.8.
            "caption": "Each step up in quant costs 6 to 14% of write speed. "
                       "Tokens/s from an empty context for the 35B model on the 8\u00a0GB card.",
            "data": LEDGER,
            "test": "tg128",
            "label": quant,
            "runs": ["C64-n36-ub2048-kvf16", "C64-Q5XL-n37", "C64-Q6K-n37", "C64-Q80-n38"],
            "printed": (CLIMB, 129),
            "words": [
                ("Each step up in quant costs 6 to 14% of write speed", "README.md", 30),
                ("Tokens/s", "README.md", 27),
                ("the 35B model", "README.md", 27),
                ("from an empty context", "methodology.md", 10),
                ("8\u00a0GB card", "README.md", 31),
                ("Q4_K_M", "methodology.md", 36),
                ("Q5_K_XL", "methodology.md", 37),
                ("Q6_K", "methodology.md", 38),
                ("Q8_0", "methodology.md", 39),
            ],
        },
    ],
    # (row, column) of the numbers table in content/home.yaml -> (file, run, test or column)
    "table": {
        ("35B model at 64K context", "writes"): (LEDGER, "C64-n36-ub2048-kvf16", "tg128"),
        ("35B model at 64K context", "reads"): (LEDGER, "C64-n36-ub2048-kvf16", "pp4096"),
        ("125B model", "writes"): (SCOREBOARD, "E4-fb-mp08-pf02", "decode_tok_s"),
        ("125B model", "reads"): (SCOREBOARD, "E4-fb-mp08-pf02", "read_tok_s"),
        ("highest quant that fits (Q8_0)", "writes"): (LEDGER, "C64-Q80-n38", "tg128"),
    },
}]


class Repository:
    """The benchmark repository at one commit."""

    def __init__(self, clone: Path, commit: str) -> None:
        self.clone, self.commit = clone, commit
        self.files: dict[str, list[str]] = {}
        if subprocess.run(["git", "-C", str(clone), "cat-file", "-e", commit + "^{commit}"],
                          capture_output=True).returncode != 0:
            raise Stop(f"{clone} is not a clone that has commit {commit}. Clone {REPO} and pass it with --repo")

    def lines(self, path: str) -> list[str]:
        if path not in self.files:
            shown = subprocess.run(["git", "-C", str(self.clone), "show", f"{self.commit}:{path}"],
                                   capture_output=True, text=True, encoding="utf-8")
            if shown.returncode != 0:
                raise Stop(f"{path} is not in the repository at {self.commit}")
            self.files[path] = shown.stdout.splitlines()
        return self.files[path]

    def written(self, path: str, line: int) -> str:
        """A line of a write-up as it reads: Markdown's marks out."""
        lines = self.lines(path)
        if not 1 <= line <= len(lines):
            raise Stop(f"{path} has no line {line}")
        return re.sub(r"[*`]", "", lines[line - 1])

    def run(self, path: str, label: str) -> tuple[int, dict]:
        """A run by its label, and the line it is on. The last run of a label wins, which is how
        the repository's own scripts/make_table.py reads the ledger."""
        lines = self.lines(path)
        if path.endswith(".csv"):
            rows = list(csv.reader(lines))
            runs = [(number, dict(zip(rows[0], row))) for number, row in enumerate(rows[1:], 2)]
        else:
            runs = [(number, json.loads(line)) for number, line in enumerate(lines, 1) if line.strip()]
        found = [(number, run) for number, run in runs if run["label"] == label]
        if not found:
            raise Stop(f"{path} has no run called {label}")
        return found[-1]

    def value(self, path: str, label: str, test: str) -> tuple[float, dict]:
        """A run's result for one test, and where it is: (value, source)."""
        line, run = self.run(path, label)
        if path.endswith(".csv"):
            value, key = float(run[test]), test
        else:
            if not run["result"].get(test):
                raise Stop(f"{path} line {line}: the run {label} has no result for {test}")
            value, key = run["result"][test][0], f"result.{test}[0]"   # [mean of the repetitions, deviation]
        return value, Flow(path=path, line=line, run=label, key=key)


class Flow(dict):
    """A small group of fields written on one line."""


class Dumper(yaml.SafeDumper):
    pass


Dumper.add_representer(Flow, lambda dumper, data: dumper.represent_mapping("tag:yaml.org,2002:map", data, flow_style=True))


def stands_alone(number: str, line: str) -> bool:
    """Is this number on the line as a number of its own, not as part of a longer one?"""
    return re.search(rf"(?<![\d.,]){re.escape(number)}(?![\d]|[.,]\d)", line) is not None


def chart(repo: Repository, recipe: dict) -> dict:
    where = recipe["id"]
    rows = []
    for label in recipe["runs"]:
        value, source = repo.value(recipe["data"], label, recipe["test"])
        _, run = repo.run(recipe["data"], label)
        rows.append({"label": recipe["label"](run), "value": value, "source": source})
    path, line = recipe["printed"]
    for row in rows:
        printed = charts.shown(row["value"], recipe["decimals"])
        if not stands_alone(printed, repo.written(path, line)):
            raise Stop(f"{where}: {row['value']} would be printed as {printed}, and {path} line {line} does not print it that way")
    for say, path, line in recipe["words"]:
        if charts.plain(say).lower() not in repo.written(path, line).lower():
            raise Stop(f"{where}: {say!r} is not on line {line} of {path}")
    made = {
        "id": recipe["id"], "kind": recipe["kind"], "unit": recipe["unit"], "decimals": recipe["decimals"],
        "caption": recipe["caption"], "data": recipe["data"], "rows": rows,
        "printed": Flow(path=recipe["printed"][0], line=recipe["printed"][1]),
        "words": [Flow(say=say, path=path, line=line) for say, path, line in recipe["words"]],
    }
    return charts.check(where, made, Stop)


def table(repo: Repository, cells: dict) -> list[dict]:
    """The run behind each cell of the numbers table, after checking the cell says that run's value."""
    home = yaml.safe_load(HOME.read_text(encoding="utf-8"))
    typed = {}
    for item in home["work"]:
        figures = item.get("figures")
        for row in figures["rows"] if figures else []:
            for column, cell in zip(figures["columns"], row[1:]):
                if cell != "":
                    typed[(row[0], column)] = cell
    if set(typed) != set(cells):
        odd = sorted(set(typed) ^ set(cells))
        raise Stop(f"the numbers table in {HOME.name} and TABLE do not name the same cells: {odd}")
    made = []
    for (row, column), (path, label, test) in cells.items():
        value, source = repo.value(path, label, test)
        if charts.shown(value, 0) != typed[(row, column)]:
            raise Stop(f"{HOME.name} says {row}, {column}: {typed[(row, column)]}, and {path} line {source['line']} has {value}")
        made.append(Flow(row=row, column=column, value=value, source=source))
    return made


HEAD = """\
# Written by tools/chart_data.py. Do not edit: change the recipe there and run it again.
# Every value was read from the repository below at this commit. `source` is where:
# the file, the line, the run's label, and the key or column on that line.
# `printed` is the line of the write-up that prints the values rounded as the page prints them.
# `words` are the phrases the captions and labels quote, each with the line it is on.
# `table` is the run behind each cell of the numbers table in content/home.yaml.
# `seal` is a digest of the rest. The build stops when the file no longer matches it.
"""


def generate(clone: Path) -> dict[Path, str]:
    """{file under content/charts/: its text}, from the clone at COMMIT."""
    repo = Repository(clone, COMMIT)
    made = {}
    for recipe in FILES:
        data = {
            "work": recipe["work"], "repo": REPO, "commit": COMMIT, "seal": "",
            "charts": [chart(repo, one) for one in recipe["charts"]],
            "table": table(repo, recipe["table"]),
        }
        data["seal"] = charts.seal(data)
        body = yaml.dump(data, Dumper=Dumper, sort_keys=False, allow_unicode=False, width=1000)
        made[OUT / recipe["file"]] = HEAD + body
    return made


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=default_clone(),
                        help="a clone of the benchmark repository (default: $LOCAL_LLM_BENCHMARKS, or ../local-llm-benchmarks)")
    parser.add_argument("--check", action="store_true", help="write nothing; fail if a file would change")
    args = parser.parse_args()
    made = generate(args.repo)
    stale = sorted(set(OUT.glob("*.yaml")) - set(made)) if OUT.is_dir() else []
    changed = 0
    for path, text in made.items():
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if old == text:
            continue
        changed += 1
        if args.check:
            sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), text.splitlines(True), f"{path} (in the tree)", f"{path} (from {COMMIT[:7]})"))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    for path in stale:
        print(f"{path} has no recipe here; delete it or add one")
    if args.check and (changed or stale):
        sys.exit(f"chart data is out of date: {changed} file(s) differ from {COMMIT[:7]}")
    if stale:
        sys.exit(1)
    print(f"{'checked' if args.check else 'wrote'} {len(made)} file(s) from {REPO} at {COMMIT[:7]}")


if __name__ == "__main__":
    main()
