"""Shared by the standing gate: build the site once, then read dist/ the way a host and a browser would."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

SITE_URL = "https://konradodell.com"


def answer(dist: Path, path: str) -> tuple[int, str | None]:
    """What Cloudflare answers for a request path with html_handling "auto-trailing-slash"
    and not_found_handling "404-page": (200, file), (307, where it sends you) or (404, None).

    This is Cloudflare's published table written out for the shapes this site builds:
    files, pages as x.html, and one index.html at the root. test_only_the_root_has_an_index
    keeps that assumption true. The real answers are checked against `wrangler dev`.
    """
    assert path.startswith("/"), path
    rel = path[1:]
    if rel == "":
        return 200, "index.html"
    if rel in ("index", "index.html"):
        return 307, "/"
    if rel.endswith("/"):
        return (307, "/" + rel[:-1]) if (dist / (rel[:-1] + ".html")).is_file() else (404, None)
    if rel.endswith(".html"):
        return (307, "/" + rel[: -len(".html")]) if (dist / rel).is_file() else (404, None)
    if (dist / (rel + ".html")).is_file():
        return 200, rel + ".html"
    if (dist / rel).is_file() and rel != "_headers":
        return 200, rel
    return 404, None


@dataclass
class Site:
    dist: Path
    pages: dict[str, BeautifulSoup] = field(default_factory=dict)   # address -> parsed page
    files: dict[str, Path] = field(default_factory=dict)            # address -> html file
    records: dict[str, dict] = field(default_factory=dict)          # slug -> front matter

    def posts(self, author: str | None = None) -> list[str]:
        """Slugs, newest first, as the records say."""
        slugs = [s for s, f in self.records.items() if author in (None, f["author"])]
        return sorted(slugs, key=lambda s: (self.records[s]["published"], s), reverse=True)


@pytest.fixture(scope="session")
def site() -> Site:
    dist = ROOT / "dist"
    build.build(out=dist)
    found = Site(dist)
    for file in sorted(dist.rglob("*.html")):
        rel = file.relative_to(dist).as_posix()
        address = "/" if rel == "index.html" else "/" + rel[: -len(".html")]
        found.files[address] = file
        found.pages[address] = BeautifulSoup(file.read_text(encoding="utf-8"), "html.parser")
    for record in sorted((ROOT / "content" / "posts").glob("*.md")):
        front = record.read_text(encoding="utf-8").split("---\n", 2)[1]
        found.records[record.stem] = yaml.safe_load(front)
    return found
