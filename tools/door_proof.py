"""Proof of the Bridge-2 door against real history.

    uv run tools/door_proof.py --sources <folder of the 16 dropped .md files> [--deny-count-file <path>] [--check]

The sixteen essays that went through the old publisher still exist as the Markdown files
Bridge-2 dropped. This tool puts each one through the new door twice, in scratch folders,
and writes what happened to tools/door-proof.md.

  As new    The essay's record is removed from a scratch copy of this branch, the file is
            dropped, and the door publishes it. The article of the page the door's record
            builds is compared with the article the migrated record builds on this branch.
  Again     The file is dropped on the branch as it is, record present. The door must answer
            SKIP or UPDATED, never PUBLISHED and never a reject.

Nothing real is touched. Each run has its own bare repository as the remote, its own inbox,
a deny list with one made-up term, a recorder where the chat would be, and "wait until live" is a build of
what the scratch remote holds. gitleaks and the gate are the real ones, with one exception
that the report states: a tree with one record removed cannot pass the gate (the address
list expects that page), so in the "as new" runs the gate is run on the tree with the essay
and not on the tree without it.

--deny-count-file names a deny list to count with as well: how many hits it has in what
each essay adds to the built site. Only the counts are written, never a term.

--check runs everything again and compares the result with tools/door-proof.md as committed,
leaving the file alone. Only the first line under the title (the commit, the date and the
versions) may differ.

The last section of the report, "What the differences are, and why", is written by hand.
The tool keeps it as it is and --check does not compare it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import b2_publish  # noqa: E402
import release as rel  # noqa: E402
from release import Settings, sh  # noqa: E402

GIT = ["git", "-c", "user.name=door-proof", "-c", "user.email=contact@konradodell.com", "-c", "commit.gpgsign=false"]
REPORT = ROOT / "tools" / "door-proof.md"
# The report ends with a section written by hand: what each difference is and the evidence for it.
# The tool writes everything above this heading and keeps what is below it.
BY_HAND = "## What the differences are, and why"


def article(page: str) -> tuple[str, str]:
    """(the lines above the body: title and dates, the body) of a built post page."""
    top = re.search(r'<div class="col top">\n(.*?)\n  </div>\n  <div class="col prose', page, re.S).group(1)
    body = re.search(r'<div class="col prose[^"]*">\n(.*?)\n  </div>\n</article>', page, re.S).group(1)
    return top, body


def shown_dates(top: str) -> list[str]:
    return re.findall(r'<time datetime="([^"]+)"', top)


def built_page(tree: Path, out: Path, slug: str) -> str:
    rel.build_tree(tree, out)
    return (out / "blog" / f"{slug}.html").read_text()


class Run:
    """One scratch set-up for one source: remote, inbox, recorders."""

    def __init__(self, folder: Path, head: str, source: Path, *, without_record: bool) -> None:
        self.folder, self.slug = folder, source.stem
        self.origin = folder / "origin.git"
        sh(["git", "clone", "-q", "--bare", str(ROOT), str(self.origin)])
        sh(["git", "-C", str(self.origin), "branch", "-q", "-f", "master", head])
        sh(["git", "-C", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/master"])
        if without_record:
            work = folder / "remove"
            sh(["git", "clone", "-q", str(self.origin), str(work)])
            sh(["git", "rm", "-q", f"content/posts/{self.slug}.md"], cwd=work)
            sh([*GIT, "commit", "-q", "-m", f"remove {self.slug} for the proof"], cwd=work)
            sh(["git", "push", "-q", "origin", "HEAD:master"], cwd=work)
        self.start = sh(["git", "-C", str(self.origin), "rev-parse", "master"]).strip()
        inbox = folder / "inbox"
        inbox.mkdir()
        shutil.copy(source, inbox / source.name)
        self.folders = b2_publish.Folders(inbox=inbox, published=inbox / "published", rejected=inbox / "rejected",
                                          lock=folder / "lock", settle=0)
        deny = folder / "deny-terms.txt"
        # one made-up term that no essay holds: a list with no term parks the run. The real list is counted against separately.
        deny.write_text("# made up, for this proof only\nzz-proof-placeholder-term\n")
        self.said: list[str] = []
        self.logged: list[str] = []
        gate = (lambda tree: [] if not (tree / "content/posts" / f"{self.slug}.md").exists() else rel.run_gate(tree)) \
            if without_record else rel.run_gate
        self.settings = Settings(
            site_dir=folder / "publisher", remote=str(self.origin), branch="master", site_url=rel.build.SITE_URL,
            deny_file=deny, state_file=folder / "state.json", chat=self.said.append, push=rel.git_push,
            wait_live=self.live, gate=gate, gitleaks=rel.gitleaks_scan,
            now=lambda: dt.datetime.now().astimezone(), log=self.logged.append,
        )

    def live(self, url: str, needles: list[str]) -> bool:
        """In place of the web: build what the scratch remote now holds and read the page there."""
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            rel.export(self.origin, "master", Path(tmp) / "tree")
            rel.build_tree(Path(tmp) / "tree", Path(tmp) / "dist")
            page = Path(tmp) / "dist" / (url[len(rel.build.SITE_URL) + 1:] + ".html")
            return rel.wait_until_live(url, needles, limit=0, fetch=lambda _: (200, page.read_text()) if page.is_file() else (404, ""))

    def go(self) -> tuple[int, str]:
        code = b2_publish.run(self.folders, self.settings, dry_run=False)
        words = [line.split()[0] for line in self.logged if line.split()[0] in ("PUBLISHED", "UPDATED", "SKIP", "REJECT", "PARKED", "PUSHED", "ERROR")]
        return code, " ".join(words) or "nothing"

    def tree(self, name: str, rev: str = "master") -> Path:
        path = self.folder / name
        rel.export(self.origin, rev, path)
        return path

    def record(self) -> dict:
        text = sh(["git", "-C", str(self.origin), "show", f"master:content/posts/{self.slug}.md"])
        return rel.yaml.safe_load(text.split("---\n", 2)[1])


def difference(old: str, new: str, limit: int = 12) -> list[str]:
    lines = [line for line in difflib.unified_diff(old.splitlines(), new.splitlines(), "migrated", "door", lineterm="", n=0)
             if not line.startswith(("---", "+++", "@@"))]
    shown = [line[:260] + (" ..." if len(line) > 260 else "") for line in lines[:limit]]
    return shown + ([f"... and {len(lines) - limit} more lines"] if len(lines) > limit else [])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sources", type=Path, required=True, help="a folder holding copies of the dropped .md files")
    parser.add_argument("--deny-count-file", type=Path, help="count hits of this deny list in what each essay adds; counts only")
    parser.add_argument("--check", action="store_true", help="compare the result with the committed report; write nothing")
    parser.add_argument("--only", nargs="*", help="slugs to run, for a quick look; the report is not written")
    args = parser.parse_args()

    if sh(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT).strip():
        sys.exit("a tracked file has uncommitted changes; the proof clones the last commit, so commit first")
    head = sh(["git", "rev-parse", "HEAD"], cwd=ROOT).strip()
    sources = sorted(p for p in args.sources.glob("*.md") if not args.only or p.stem in args.only)
    real_terms = rel.load_deny_terms(args.deny_count_file) if args.deny_count_file else None

    rows_new, rows_again, details = [], [], []
    with tempfile.TemporaryDirectory(prefix="door-proof-") as scratch:
        base = Path(scratch)
        migrated_tree = base / "branch"
        rel.export(ROOT, head, migrated_tree)
        rel.build_tree(migrated_tree, base / "branch-dist")
        for number, source in enumerate(sources, 1):
            slug = source.stem
            print(f"[{number}/{len(sources)}] {slug}", flush=True)
            migrated_page = (base / "branch-dist" / "blog" / f"{slug}.html").read_text()
            migrated_top, migrated_body = article(migrated_page)
            was = rel.yaml.safe_load((migrated_tree / "content/posts" / f"{slug}.md").read_text().split("---\n", 2)[1])

            # as new
            run = Run(base / f"new-{slug}", head, source, without_record=True)
            code, said = run.go()
            row = {"slug": slug, "said": said, "code": code}
            if said == "PUBLISHED":
                after = run.tree("after")
                top, body = article(built_page(after, run.folder / "after-dist", slug))
                now = run.record()
                row["body"] = "same" if body == migrated_body else "differs"
                row["date"] = "same" if shown_dates(top)[0] == shown_dates(migrated_top)[0] else f"{shown_dates(migrated_top)[0]} -> {shown_dates(top)[0]}"
                row["published"] = f"{rel.build.iso(was['published'])} -> {rel.build.iso(now['published'])}"
                row["stamp"] = "same" if now["published"] == was["published"] else ("later" if now["published"] > was["published"] else "EARLIER")
                row["source_date"] = rel.parse_source(source.read_text(), dt.date.today())[0]["date"].isoformat()
                row["author"] = now["author"]
                row["mapped"] = "; ".join(line.split("(mapped: ")[1].rstrip(")") for line in run.logged if "(mapped: " in line) or "none"
                if body != migrated_body:
                    details.append((slug, "as new", difference(migrated_body, body)))
                if real_terms is not None:
                    before = run.tree("before", run.start)
                    rel.build_tree(before, run.folder / "before-dist")
                    changes = rel.compare(run.folder / "before-dist", run.folder / "after-dist")
                    added = rel.what_is_added(run.folder / "before-dist", run.folder / "after-dist", changes, run.folder / "added")
                    hits = [hit for name, text in added.items() for hit in rel.pii_scan(text, real_terms, name)]
                    row["real"] = f"{len(hits)} in {len(added)} files"
                    row["real_source"] = len(rel.pii_scan(source.read_text(), real_terms, "markdown"))
            else:
                row["reasons"] = [line for line in run.logged if line.startswith("   - ") or line.startswith("PARKED")]
            rows_new.append(row)

            # again, record present
            run = Run(base / f"again-{slug}", head, source, without_record=False)
            code, said = run.go()
            row = {"slug": slug, "said": said, "code": code, "commits": int(sh(["git", "-C", str(run.origin), "rev-list", "--count", f"{run.start}..master"]))}
            if said == "UPDATED":
                after = run.tree("after")
                top, body = article(built_page(after, run.folder / "after-dist", slug))
                now = run.record()
                row["kept"] = "kept" if now["published"] == was["published"] else "CHANGED"
                age = abs((dt.datetime.now(dt.timezone.utc) - now["updated"]).total_seconds())
                row["updated"] = "set by the door, now" if age < 600 else f"WRONG: {rel.build.iso(now['updated'])}"
                row["why"] = "the article differs" if body != migrated_body else "the article is the same; something else on the page differs"
                details.append((slug, "again", difference(migrated_body, body) if body != migrated_body else difference(migrated_top, top)))
            elif said != "SKIP":
                row["reasons"] = [line for line in run.logged if line.startswith("   - ") or line.startswith("PARKED")]
            rows_again.append(row)
            print(f"      as new: {rows_new[-1]['said']} ({rows_new[-1].get('body', '-')})   again: {said}", flush=True)

    if args.only:
        for row in rows_new + rows_again:
            print(row)
        for slug, part, lines in details:
            print(slug, part, *lines, sep="\n   ")
        return

    import markdown
    out = [
        "# Proof of the Bridge-2 door against real history",
        "",
        f"Written by `tools/door_proof.py` on {dt.date.today().isoformat()} from commit `{head[:7]}`. "
        f"Python {sys.version.split()[0]}, Python-Markdown {markdown.__version__}, "
        f"gitleaks {subprocess.run(['gitleaks', 'version'], capture_output=True, text=True).stdout.strip()}.",
        "",
        f"The {len(sources)} sources are the Markdown files Bridge-2 dropped: the last drop of each essay, as the old "
        "publisher left them in its `published/` folder. Each was run through `scripts/b2_publish.py` in scratch folders: "
        "a bare repository as the remote, a scratch inbox, a deny list with one made-up term, a recorder where the chat would be, and "
        "\"wait until live\" as a build of what the scratch remote holds. gitleaks and the gate are the real ones.",
        "",
        "## As new: the record removed, the file dropped",
        "",
        "The gate is run on the tree with the essay and not on the tree without it: with one record removed the gate "
        "cannot pass, because `tests/addresses.txt` expects that essay's page and the gate expects at least 30 records.",
        "",
        "`Article` compares the body of the page the door's record builds with the body the migrated record builds on "
        "this branch, byte for byte. `Date shown` compares the publication date printed above it. `published` is the "
        "time in the migrated record and the time the door stamped: the drop's date at 12:00 UTC, moved past the records "
        "already on that date.",
        "",
        "| Essay | Door said | Author | Article | Date shown | published: migrated -> door | Mapped |" + (" Real deny list: hits in what it adds |" if real_terms is not None else ""),
        "|---|---|---|---|---|---|---|" + ("---|" if real_terms is not None else ""),
    ]
    for row in rows_new:
        if row["said"] == "PUBLISHED":
            out.append(f"| {row['slug']} | {row['said']} | {row['author']} | {row['body']} | {row['date']} | {row['published']} | {row['mapped']} |"
                       + (f" {row['real']} |" if real_terms is not None else ""))
        else:
            out.append(f"| {row['slug']} | {row['said']} | | | | {'; '.join(row['reasons'])[:300]} | |" + (" |" if real_terms is not None else ""))
    same = sum(1 for row in rows_new if row.get("body") == "same")
    out += ["", f"{sum(1 for row in rows_new if row['said'] == 'PUBLISHED')} of {len(rows_new)} published as new. "
                f"{same} articles are the same as the migrated page; {len(rows_new) - same} differ."]
    stamps = {word: sum(1 for row in rows_new if row.get("stamp") == word) for word in ("same", "later", "EARLIER")}
    out += ["", f"`published`: {stamps['same']} stamps equal the migrated record's, {stamps['later']} are later by a second "
                f"or two, {stamps['EARLIER']} are earlier. A later stamp is the rule at work: an essay dropped now for an "
                "earlier date goes after every essay already on that date, and in the migrated records these essays were "
                "not the last of their day."]
    moved = [row for row in rows_new if row.get("date", "same") != "same"]
    for row in moved:
        out += ["", f"Date shown, {row['slug']}: the dropped file says `date: {row['source_date']}`, and the door shows the "
                    f"date the drop carries. The migrated record shows {row['date'].split(' -> ')[0]}."]
    if real_terms is not None:
        out += ["", f"The last column was counted with a deny list of {len(real_terms)} terms given on the command line, "
                    "held in memory only. The same list has "
                    f"{sum(row.get('real_source', 0) for row in rows_new)} hits in the {len(rows_new)} source files."]
    out += [
        "",
        "## Again: the record present, the file dropped",
        "",
        "The real gate runs on both trees. `Commits` is how many commits the door pushed.",
        "",
        "| Essay | Door said | Commits | published | updated | Why |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows_again:
        if row["said"] == "UPDATED":
            out.append(f"| {row['slug']} | UPDATED | {row['commits']} | {row['kept']} | {row['updated']} | {row['why']} |")
        elif row["said"] == "SKIP":
            out.append(f"| {row['slug']} | SKIP | {row['commits']} | | | the site would not change |")
        else:
            out.append(f"| {row['slug']} | {row['said']} | {row['commits']} | | | {'; '.join(row['reasons'])[:300]} |")
    counts = {word: sum(1 for row in rows_again if row["said"] == word) for word in ("SKIP", "UPDATED")}
    other = len(rows_again) - counts["SKIP"] - counts["UPDATED"]
    out += ["", f"SKIP {counts['SKIP']}, UPDATED {counts['UPDATED']}, anything else {other}."]
    out += ["", "## Every difference", ""]
    if not details:
        out.append("None.")
    for slug, part, lines in details:
        out += [f"### {slug} ({part})", "", "Lines starting `-` are the migrated page, `+` the page from the door.", "", "```diff", *lines, "```", ""]
    text = "\n".join(out).rstrip("\n") + "\n"
    by_hand = ""
    if REPORT.is_file() and BY_HAND in REPORT.read_text():
        by_hand = "\n" + BY_HAND + REPORT.read_text().split(BY_HAND, 1)[1]
    bad = [row for row in rows_new if row["said"] != "PUBLISHED"] + [row for row in rows_again if row["said"] not in ("SKIP", "UPDATED")]
    if args.check:
        stated = lambda report: [line for line in report.split(BY_HAND, 1)[0].rstrip("\n").splitlines()
                                 if not line.startswith("Written by `tools/door_proof.py`")]
        committed = stated(REPORT.read_text())
        if stated(text) != committed:
            print(*difflib.unified_diff(committed, stated(text), "tools/door-proof.md", "this run", lineterm="", n=0), sep="\n")
            sys.exit("this run does not give the committed report (made with the same options?)")
        print(f"tools/door-proof.md still holds: {len(committed)} lines the same on this run, from commit {head[:7]}")
    else:
        REPORT.write_text(text + by_hand)
        print(f"wrote {REPORT}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
