"""Derive every address GitHub Pages serves at a commit, and give each one a fate.

    uv run tools/addresses.py            # rewrite tests/addresses.txt
    uv run tools/addresses.py --check    # fail if tests/addresses.txt is out of date

The served set is: tracked files, minus what Jekyll leaves out (the `exclude`
list in _config.yml and any path with a part that starts with . _ # or ~),
plus the extensionless twin GitHub Pages answers for each .html file, plus "/".

Each address gets one fate on the new site:

    keep      answers 200 at the same address
    redirect  answers a 3xx that lands on a 200 (the target is written out)
    gone      removed on purpose; a 404 is correct (the reason is written out)

An address that no rule covers stops the script.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "addresses.txt"
DEFAULT_REF = "last-github-pages"

# Files a page at the ref must still be able to fetch, or that are linked from outside.
KEEP_FILES = {
    "/resume.pdf",
    "/resume.json",
    "/favicon.ico",
    "/favicon.svg",
    "/blog/rutter-pattern/hero.png",
}
HEAD_3D = "the 3D head is off the home page"
UNREFERENCED = "no page at the tag refers to it"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    ).stdout


def commit_of(ref: str) -> str:
    """The commit a ref names. Stops with a message when this clone has no such ref."""
    found = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        capture_output=True, text=True,
    )
    if found.returncode == 0:
        return found.stdout.strip()
    lines = [f"no commit named {ref!r} in this clone."]
    if ref == DEFAULT_REF:
        lines.append(f"`{DEFAULT_REF}` is a local tag on the last commit GitHub Pages served. It is never pushed.")
        made_from = re.search(r"^# commit ([0-9a-f]{40})$", OUT.read_text(), re.M) if OUT.exists() else None
        if made_from:
            lines.append(f"{OUT.relative_to(ROOT)} was made from {made_from.group(1)}. To tag that commit:")
            lines.append(f"    git tag {DEFAULT_REF} {made_from.group(1)}")
        lines.append("Or pass --ref <commit>.")
    sys.exit("\n".join(lines))


def tracked(ref: str) -> list[str]:
    return [p for p in git("ls-tree", "-r", "--name-only", ref).splitlines() if p]


def jekyll_excludes(ref: str) -> list[str]:
    config = yaml.safe_load(git("show", f"{ref}:_config.yml")) or {}
    return [str(e).rstrip("/") for e in config.get("exclude", [])]


def is_served(path: str, excludes: list[str]) -> bool:
    if any(part[0] in "._#~" for part in path.split("/")):
        return False
    for entry in excludes:
        if path == entry or path.startswith(entry + "/") or fnmatch.fnmatch(path, entry):
            return False
    return True


def served_files(ref: str) -> list[str]:
    excludes = jekyll_excludes(ref)
    return sorted(p for p in tracked(ref) if is_served(p, excludes))


def addresses(files: list[str]) -> list[str]:
    found = {"/"}
    for path in files:
        found.add("/" + path)
        if path.endswith(".html"):
            found.add("/" + path[: -len(".html")])
    return sorted(found)


def referenced_assets(ref: str, files: list[str]) -> set[str]:
    """Paths under /assets/ that a served page or script at the ref names."""
    assets = [p for p in files if p.startswith("assets/")]
    readers = [p for p in files if p.endswith((".html", ".js", ".json", ".svg"))]
    used: set[str] = set()
    for reader in readers:
        text = git("show", f"{ref}:{reader}")
        for asset in assets:
            if asset != reader and asset in text:
                used.add("/" + asset)
    return used


def fate(address: str, files: set[str], used_assets: set[str]) -> tuple[str, str] | None:
    """Return (fate, detail) for one address, or None when no rule covers it."""
    if address == "/":
        return "keep", ""
    if address in ("/index.html", "/index"):
        return "redirect", "/"
    path = address[1:]
    if path.endswith(".html") and path in files:
        return "redirect", address[: -len(".html")]
    if path + ".html" in files:
        return "keep", ""
    if address in KEEP_FILES:
        return "keep", ""
    if address == "/CNAME":
        return "gone", "GitHub Pages domain file, not a page"
    if address.startswith("/assets/"):
        if address.endswith(".glb") or address == "/assets/hero.wireframe.js":
            return "gone", HEAD_3D
        if address not in used_assets:
            return "gone", UNREFERENCED
        if re.fullmatch(r"/assets/favicon/favicon-\d+\.png", address):
            return "keep", ""
    return None


def render(ref: str) -> str:
    commit = commit_of(ref)
    files = served_files(ref)
    used = referenced_assets(ref, files)
    rows, unmarked = [], []
    for address in addresses(files):
        result = fate(address, set(files), used)
        if result is None:
            unmarked.append(address)
            continue
        kind, detail = result
        rows.append("\t".join(part for part in (address, kind, detail) if part))
    if unmarked:
        sys.exit("no fate for: " + ", ".join(unmarked) + "\nadd a rule to fate() in tools/addresses.py")
    counts = {k: sum(1 for r in rows if r.split("\t")[1] == k) for k in ("keep", "redirect", "gone")}
    header = [
        "# Every address GitHub Pages serves at the commit below, and what the new site does with it.",
        "# Written by tools/addresses.py. Do not edit by hand; change the rules there and run it again.",
        f"# commit {commit}",
        f"# {len(rows)} addresses: {counts['keep']} keep, {counts['redirect']} redirect, {counts['gone']} gone",
        "# columns (tab-separated): address, fate, redirect target or reason",
    ]
    return "\n".join(header + rows) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", default=DEFAULT_REF)
    parser.add_argument("--check", action="store_true", help="compare with the file, write nothing")
    args = parser.parse_args()
    text = render(args.ref)
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT.relative_to(ROOT)} is out of date; run: uv run tools/addresses.py")
        print(f"{OUT.relative_to(ROOT)} is up to date")
        return
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text)
    print(text.splitlines()[3][2:])


if __name__ == "__main__":
    main()
