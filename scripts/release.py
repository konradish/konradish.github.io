"""The release steps that the two publishing doors share.

A door reads one post from wherever its author keeps it and hands it to release() as a
Source. The doors differ in three things only: who the author is, where the source comes
from, and whether a person looks at a preview first. Everything else is here, once:

  1. export master into a scratch folder, build it and run the gate on it. A failure is
     the site's fault, not the post's: Parked, and the source stays where it is
  2. refuse a slug the site itself uses, and a slug that is a post of the other author
  3. stamp the record: the door's author, and `published` (new) or `updated` (again)
  4. build master plus the post into a second scratch folder
  5. scan what the second build adds to the first, and refuse anything it adds or
     changes outside the post's own files and the lists of posts
  6. run the gate on the second tree. A failure now is the post's fault: Refused
  7. commit the post's files only, after checking that what git has staged is the tree
     that was built and gated; tell the door; push; wait until the page answers; announce

Nothing is built from a work tree: both builds start from `git archive` of master, each
into an empty folder, so a file left behind by an earlier run cannot be in either.

Everything a release touches outside its scratch folders is a field of Settings, and no
field has a default. Settings.real() is the one place the real values are written.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zlib
from urllib.parse import unquote
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build  # noqa: E402

# The code this process is running, read once as it started. release() compares master's own copy with
# these bytes and not with the files on disk: a door that resets its own clone to master after it started
# would otherwise find the files equal to master whatever it is running.
RUNNING = {name: (ROOT / name).read_bytes() for name in
           ("build.py", "scripts/release.py", "scripts/b2_publish.py", "scripts/publish_post.py") if (ROOT / name).is_file()}

UTC = dt.timezone.utc
FIRST_DATE = dt.date(2000, 1, 1)    # 0001-01-01 and 1970-01-01 were published; they are slips, not dates
HOME = Path.home()
SITE_REMOTE = "https://github.com/konradish/konradish.github.io.git"
CHAT_URL = "http://127.0.0.1:8772/call"
CHAT_CHANNEL = "bridge"
CHAT_FROM = "site-publisher"
ALLOWED_EMAILS = {"contact@konradodell.com", "me@konradodell.com", "bridge-2@konradodell.com"}

# --- PII patterns (fail closed; a false positive costs one human look) ---------------
PII_PATTERNS = {
    "phone": re.compile(r"(?<!\d)\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?!\d)"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "email": re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "private-ipv4": re.compile(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}(?:\.\d{1,3}){1,2}\b"),
    "tailscale-ipv4": re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"),
    "lan-host": re.compile(r"\b[\w-]{1,100}\.(?:lan|local|localhost)\b", re.I),   # bounded: a name is at most 63 characters a label
    "street-address": re.compile(r"\b\d{2,5}\s+(?:[A-Z][a-z]+\s){1,3}(?:Ln|Lane|St|Street|Dr|Drive|Rd|Road|Ct|Court|Ave|Avenue|Blvd|Cir|Circle|Way|Trl|Trail)\b"),
    "home-path": re.compile(r"/home/[a-z][\w-]*/"),
    # vault-only tail leaking into a post (GH #4 shape): Obsidian wiki-links never belong on the site
    "wiki-link": re.compile(r"\[\[[^\]\n]{1,120}\]\]"),
}

# An HTML comment that holds these two words, in capitals, ends the text a door may publish. The
# comment may run over any number of lines. Anything that looks like the words in another spelling, or
# that is not in a comment the door can read, stops the door: a note that was meant to stay private is
# worse to publish than a post that has to be changed.
BOUNDARY_WORDS = "PUBLISH BOUNDARY"
LOOSE_BOUNDARY = re.compile(r"publish[\s_-]*bound\w*", re.I)   # "bound" so that a slip in the rest of the word is read too

# The pages that list posts. A post changes them; that is what they are for.
LISTS = ("index.html", "blog.html", "bridge-2.html", "feed.xml", "sitemap.xml")
# Every post page ends with a list of other posts by the same author (build.other_posts_spans finds
# it). Outside this block a post may not change another post's page. templates/post.html writes it;
# the build stops on a post page that has any other number of them.

# The legacy wrapper the old site told authors to put around a poem.
POEM_STYLE = {"white-space": "pre-line", "font-style": "italic", "line-height": "1.9"}
POEM_TAG = re.compile(r'^( {0,3})<div\s+style="([^"]*)"\s*>')
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif"}
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}")
# A folder inside an image folder has no dot in its name: a folder called x.html would be taken for a page.
FOLDER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,100}")
# The hero is a file in the post's own folder, never a path.
HERO_NAME = build.HERO_NAME
# What a YAML record cannot carry: the reader refuses these (other control characters, the private-use and
# surrogate halves, and the two characters that are not characters).
UNKEEPABLE = re.compile("[^\t\n\r\x20-\x7e\x85\xa0-퟿-�\U00010000-\U0010ffff]")

# What a door runs for "the standing gate on a tree": the tree's own tests against its own
# build. The tests of the doors themselves are left out (they would start the doors again),
# and so is the one-time migration proof, which reads git history that an export does not have.
GATE = ["-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "not migration and not doors",
        "--ignore=tests/test_migration.py"]

LIVE_WAIT = 600   # seconds to wait for a pushed post to answer
LIVE_EVERY = 15


def for_a_commit(text: str) -> str:
    """A title for the subject of a public commit. GitHub closes an issue of the repository from a commit that says "Fixes #4"
    or "closes GH-4" on its default branch, so a number is not left as one: `#4` is written `# 4`."""
    return re.sub(r"(?i)\bgh-(?=\d)", "GH - ", re.sub(r"#(?=\d)", "# ", text))


def one_line(text: str) -> str:
    """A message as one line. What git, a parser or a build says can run over several, and a
    reason is one line of a reason file, a log line or a chat line."""
    return re.sub(r"\s*[\r\n]+\s*", " ", str(text)).strip()


def shorter(text: str, most: int = 500) -> str:
    """What a parser says about a drop can echo the drop back, many times over (a few hundred bytes of
    YAML made a reason file of five million). A reason is a few hundred characters at most."""
    return text if len(text) <= most else text[:most - 1] + "\u2026"


class Refused(Exception):
    """The post is at fault. Nothing was committed. Each reason names what to fix."""

    def __init__(self, reasons: list[str]) -> None:
        self.reasons = [shorter(one_line(reason)) for reason in reasons]
        super().__init__("; ".join(self.reasons))


class Parked(Exception):
    """Something other than the post is at fault: the site on master, git, or the network.
    The source stays where it is, and the next run tries again."""

    def __init__(self, kind: str, message: str) -> None:
        self.kind, self.message = kind, one_line(message)
        super().__init__(self.message)


# ---------------------------------------------------------------- small tools

def log(msg: str) -> None:
    # stdout only: the cron line redirects stdout into the log file, so writing
    # the file here too doubled every line (seen 2026-09-22).
    print(f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def sh(args: list[str], cwd: Path | None = None) -> str:
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} -> rc={r.returncode}: {r.stderr.strip()[:400]}")
    return r.stdout


def load_deny_terms(path: Path) -> list[str]:
    """The terms in the deny list, one to a line. A list that is not there, or that has no term in it (only comments
    and blank lines, an empty file), is the site's host at fault and not the essay: a list with nothing in it
    would let every essay through. It parks the run, which says so once in the chat."""
    if not path.exists():
        raise Parked("deny list", f"the deny list {path.name} is not at {path.parent}, so nothing can be checked against it")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise Parked("deny list", f"the deny list {path.name} cannot be read ({type(error).__name__})") from None
    terms = [t for t in (ln.strip() for ln in lines) if t and not t.startswith("#")]
    if not terms:
        raise Parked("deny list", f"the deny list {path.name} has no term in it (only comments and blank lines), which would let every essay through")
    return terms


# ---------------------------------------------------------------- what a scan reads

# A reader sees a page, not the bytes that make it. A term written with an entity, a soft hyphen, a
# zero-width space, full-width letters, emphasis or an empty tag in the middle is on the page all the
# same. So every text is scanned as written and again as a reader sees it, in more than one reading.
# The gaps are bounded. A drop is read by an unattended publisher that holds the lock while it reads, and a pattern
# that looks to the end of the text for each of ten thousand openings it never finds an end for takes minutes.
MARKDOWN_LINK = re.compile(r"""!?\[([^\]\n]{0,300})\]\(\s*([^)\s]{0,500})(?:\s+(?:"([^"]{0,300})"|'([^']{0,300})'))?\s*\)""")
EMPHASIS = re.compile(r"[*_~`\\]")
SEPARATORS = re.compile(r"[-_./\\:']+")
# The marks a text uses for an apostrophe. A name written with the curly one is the name written with the straight one.
APOSTROPHES = {ord(ch): "'" for ch in "\u2018\u2019\u201b\u02bc\u02b9\u2032\u00b4\uff07"}
# Invisible characters that are not format characters (category Cf is removed whole): fillers and
# the combining grapheme joiner. Variation selectors change how a letter is drawn, not what it is.
INVISIBLE = set("\u034f\u115f\u1160\u17b4\u17b5\u3164\uffa0") | {chr(c) for c in range(0xFE00, 0xFE10)}
# The dashes and minus signs that compatibility folding leaves as they are, read as a hyphen.
DASHES = {ord(ch): "-" for ch in "\u058a\u2010\u2011\u2012\u2013\u2014\u2015\u2043\u2212\ufe58\ufe63"}
# Cyrillic and Greek letters that are drawn the same as a Latin one. A name written with one of them is the name to a reader.
LOOKALIKES = {ord(letter): latin for letter, latin in (
    ("\u0430", "a"), ("\u0435", "e"), ("\u043e", "o"), ("\u0440", "p"), ("\u0441", "c"), ("\u0443", "y"), ("\u0445", "x"),
    ("\u0456", "i"), ("\u0458", "j"), ("\u0455", "s"), ("\u04bb", "h"), ("\u0501", "d"), ("\u04cf", "l"),
    ("\u0410", "a"), ("\u0412", "b"), ("\u0415", "e"), ("\u041a", "k"), ("\u041c", "m"), ("\u041d", "h"), ("\u041e", "o"),
    ("\u0420", "p"), ("\u0421", "c"), ("\u0422", "t"), ("\u0425", "x"), ("\u0423", "y"),
    ("\u03bf", "o"), ("\u03bd", "v"), ("\u0391", "a"), ("\u0392", "b"), ("\u0395", "e"), ("\u0396", "z"), ("\u0397", "h"),
    ("\u0399", "i"), ("\u039a", "k"), ("\u039c", "m"), ("\u039d", "n"), ("\u039f", "o"), ("\u03a1", "p"), ("\u03a4", "t"),
    ("\u03a5", "y"), ("\u03a7", "x"),
    # a letter with a stroke or no dot, and the small capitals, which are drawn as capitals of a smaller size
    ("\u0131", "i"), ("\u0142", "l"), ("\u00f8", "o"), ("\u0111", "d"), ("\u0127", "h"), ("\u0167", "t"), ("\u0261", "g"),
    ("\u1d00", "a"), ("\u0299", "b"), ("\u1d04", "c"), ("\u1d05", "d"), ("\u1d07", "e"), ("\ua730", "f"), ("\u0262", "g"),
    ("\u029c", "h"), ("\u026a", "i"), ("\u1d0a", "j"), ("\u1d0b", "k"), ("\u029f", "l"), ("\u1d0d", "m"), ("\u0274", "n"),
    ("\u1d0f", "o"), ("\u1d18", "p"), ("\u0280", "r"), ("\ua731", "s"), ("\u1d1b", "t"), ("\u1d1c", "u"), ("\u1d20", "v"),
    ("\u1d21", "w"), ("\u028f", "y"), ("\u1d22", "z"))}
# Text laid out right to left by an override is read backwards by a person; a name written backwards that way is the name.
RIGHT_TO_LEFT = re.compile("[\u202b\u202e\u2067]")
# Anything that is a control character and not a line end or a tab. A drop holds none of these.
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def unescaped(text: str) -> str:
    """HTML entities read, until none is left (&amp;shy; is one more layer of the same thing)."""
    for _ in range(4):
        again = html.unescape(text)
        if again == text:
            break
        text = again
    return text


def tidy(text: str) -> str:
    """Entities read, compatibility forms folded (full-width letters, ligatures, odd spaces), every character
    that takes no room taken out (a control character too: a browser drops a NUL from a text, and the letters on either side are one
    word), and the marks put on a letter taken off it, so that the letters a reader sees
    are next to each other: a name with an accent laid inside it, or with a Cyrillic letter drawn like a Latin
    one, is the name."""
    folded = unicodedata.normalize("NFKD", unescaped(text).translate(APOSTROPHES)).translate(DASHES)
    shown = "".join(ch for ch in folded if ch not in INVISIBLE and unicodedata.category(ch) not in ("Cf", "Mn")
                    and not (unicodedata.category(ch) == "Cc" and not ch.isspace()))   # a control takes no room: NUL, backspace, DEL, C1
    return shown.translate(LOOKALIKES)


# The tags that start a new line or a new box: what is on either side of one is two words. A tag that is not here (a, b, em,
# span, code, a tag the page made up) sets its text in the line, so that what is on either side of it is one word.
BLOCK = frozenset(("address article aside blockquote body br caption center col colgroup dd details dialog dir div dl dt "
                   "fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 head header hgroup hr html legend li main menu "
                   "nav ol optgroup option p pre section summary table tbody td tfoot th thead title tr ul").split())


def control_character(text: str) -> tuple[str, int] | None:
    """The first control character in a text that is not a line end or a tab, as ("U+0000", its line), or None."""
    found = CONTROL.search(text)
    return (f"U+{ord(found.group(0)):04X}", text.count("\n", 0, found.start()) + 1) if found else None


def markup_out(text: str, carried: list[str]) -> list[str]:
    """The text of some markup as a reader sees it, read as a browser reads it: three ways. One lays the text out as
    the tags do (a block tag is a gap, an inline tag is nothing, a comment is nothing), and two are the extremes (every tag
    nothing, every tag a space). The strings the markup carries (attribute values, comments, a doctype's name) go
    into `carried`, to be read each on its own."""
    forms = []
    for tokens in build.read_both_ways(text, fragment=True):
        exact: list[str] = []
        joined: list[str] = []
        spaced: list[str] = []
        for token in tokens:
            if token.kind == "text":
                for form in (exact, joined, spaced):
                    form.append(token.data)
            elif token.kind in ("start", "end"):
                exact.append(" " if token.name in BLOCK else "")
                joined.append("")
                spaced.append(" ")
                if token.kind == "start":
                    carried += [value for value in token.data.values() if value]
            else:
                if token.kind == "comment":
                    carried.append(token.data)
                elif token.name:
                    carried.append(token.name)
                exact.append("")
                joined.append("")
                spaced.append(" ")
        forms += ["".join(form) for form in (exact, joined, spaced)]
    return forms


def readings(text: str) -> list[str]:
    """The text as written, and as a reader sees it: read as a browser reads it (entities decoded, markup out, joined as
    the tags lay it out, and joined with nothing and with a space, so that a word split by a tag is whole and two words kept
    apart by a tag stay two), and the strings the markup carries, each on its own: attribute values, link addresses and
    titles, comments (a comment is read for its own markup too)."""
    carried: list[str] = []

    def link(match: re.Match) -> str:
        carried.extend(part for part in match.groups()[1:] if part)
        return match.group(1)

    out = [text]
    for form in markup_out(text, carried):
        out.append(tidy(MARKDOWN_LINK.sub(link, form)))
    for piece in list(carried):
        if "<" in piece:   # a comment, or an attribute value, with markup of its own
            carried += markup_out(piece, [])
    out += [tidy(form) for piece in carried for form in (piece, unquote(piece))]   # an address may spell a letter as %7A
    if RIGHT_TO_LEFT.search(text):
        out += [form[::-1] for form in out[1:]]
    return list(dict.fromkeys(piece for piece in out if piece.strip()))


def deny_forms(texts: list[str]) -> list[str]:
    """Each reading again for the deny list: emphasis marks out or read as spaces, then the same with
    hyphens, dots, slashes and underscores read as spaces too (a name in a file name, an address, or
    Quillon-Street), then folded to one case with each run of space as one."""
    out: set[str] = set()
    for text in texts:
        for base in (text, EMPHASIS.sub("", text), EMPHASIS.sub(" ", text)):
            for form in with_separators_read(base):
                out.add(" ".join(form.casefold().split()))
    return sorted(out)


def with_separators_read(text: str) -> tuple[str, str, str, str]:
    """A text as it is, with hyphens, dots, slashes, underscores and apostrophes read as spaces, with the
    apostrophes left out, and both. O'Brien, O Brien and OBrien are one name, and so are St. Louis and St.Louis."""
    bare = text.replace("'", "")
    return text, SEPARATORS.sub(" ", text), bare, SEPARATORS.sub(" ", bare)


def has_term(text: str, term: str) -> bool:
    """The term as a whole word. A hyphen or an underscore beside it does not make it another word:
    zebrafish-like and non_zebrafish are the name too."""
    start = text.find(term)
    while start != -1:
        end = start + len(term)
        before_ok = start == 0 or not text[start - 1].isalnum()
        after_ok = end == len(text) or not text[end].isalnum()
        if before_ok and after_ok:
            return True
        start = text.find(term, start + 1)
    return False


# --- a picture is read as bytes ---------------------------------------------------------------------------------------
# A name can sit in a picture's metadata: a text chunk of a PNG, the comment of a JPEG or GIF, a WebP's EXIF. The text
# rule (a whole word, with no letter next to it) does not fit bytes: the four bytes after a PNG chunk are its checksum,
# a letter or a digit about half the time, so a name at the end of a chunk was found in only 92 of 200 pictures.
# A name of five letters or more is a match wherever its bytes are, and chance puts one in the pixels of a picture
# about once in a hundred thousand. A shorter name could not be told from noise that way (a three-letter one turns up in a
# picture of a hundred kilobytes every few dozen), so it must still stand free of letters, or at the edge of a PNG chunk.
SHORT_NAME = 5
BYTE_GAP = rb"[\x00-\x20_.\-/\\]{1,3}"
MAX_INFLATED = 1 << 20


def png_metadata(data: bytes) -> tuple[set[int], list[bytes]]:
    """What a PNG says about itself: the offsets where a chunk's data starts or ends (a name that ends there is
    a whole word, whatever the checksum that follows), and the text read out of each compressed text chunk."""
    edges: set[int] = set()
    texts: list[bytes] = []
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return edges, texts
    at = 8
    while at + 8 <= len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        start, end = at + 8, at + 8 + size
        if end > len(data):
            break
        edges |= {start, end}
        body = data[start:end]
        packed = {b"zTXt": body.split(b"\0", 1)[1][1:] if b"\0" in body else b"",
                  b"iCCP": body.split(b"\0", 1)[1][1:] if b"\0" in body else b"",
                  b"iTXt": body.split(b"\0", 4)[4] if body.count(b"\0") >= 4 else b""}.get(kind)
        if packed:
            try:
                texts.append(zlib.decompressobj().decompress(packed, MAX_INFLATED))
            except zlib.error:
                pass
        at = end + 4
    return edges, texts


def deny_hits_in_bytes(data: bytes, deny_terms: list[str]) -> list[str]:
    """The deny-list terms in the bytes of a file that is not text (a picture), each once, as the list has them:
    as ASCII or UTF-8 or UTF-16 either way round, in one case, with a space, a dot, a hyphen, an underscore, a slash or a
    zero byte between the words of a name. The text of a compressed PNG chunk is read as well."""
    edges, inflated = png_metadata(data)

    def free(buffer: bytes, start: int, end: int, ends: set[int]) -> bool:
        """The match has no letter or digit next to it, or it begins or ends where a chunk does."""
        before = start == 0 or start in ends or not chr(buffer[start - 1]).isalnum()
        after = end == len(buffer) or end in ends or not chr(buffer[end]).isalnum()
        return before and after

    found = []
    for term in deny_terms:
        words = " ".join(tidy(term).casefold().split()).split(" ")
        if not words[0]:
            continue
        patterns = [re.compile(BYTE_GAP.join(re.escape(word.encode("utf-8")) for word in words), re.I)]
        patterns += [re.compile(re.escape(" ".join(words).encode(encoding)), re.I) for encoding in ("utf-16le", "utf-16be")]
        short = len("".join(words)) < SHORT_NAME
        if any(not short or free(data, m.start(), m.end(), edges) for pattern in patterns for m in pattern.finditer(data)) \
                or any(not short or free(text, m.start(), m.end(), set()) for text in inflated
                       for pattern in patterns for m in pattern.finditer(text)):
            found.append(term)
    return found


def pii_scan(text: str, deny_terms: list[str], label: str) -> list[str]:
    """Why a text may not be published: personal-data patterns and the deny list, each looked for in the
    text as written and as a reader sees it. A reason names the label, the kind and what matched."""
    reasons: list[str] = []
    seen_texts = readings(text)
    for form in seen_texts:
        for name, rx in PII_PATTERNS.items():
            for m in rx.finditer(form):
                hit = m.group(0)
                if name == "email" and hit.lower() in ALLOWED_EMAILS:
                    continue
                reason = f"{label}: {name} -> {hit!r}"
                if reason not in reasons:
                    reasons.append(reason)
    reasons += [f"{label}: deny-term -> {term!r}" for term in deny_hits(seen_texts, deny_terms)]
    return reasons


def deny_hits(texts: list[str], deny_terms: list[str]) -> list[str]:
    """The deny-list terms found in any reading of the texts, each once, as the list has them."""
    forms = deny_forms(texts)
    found = []
    for term in deny_terms:
        # the term gets the readings the text gets: a name listed as "St. Louis" or "Mary-Ann" is also "St Louis" and "Mary Ann"
        wanted = {" ".join(form.casefold().split()) for form in with_separators_read(tidy(term))}
        wanted.discard("")
        if any(has_term(form, want) for want in wanted for form in forms):
            found.append(term)
    return found


def gitleaks_scan(path: Path, label: str) -> list[str]:
    """Run gitleaks over a directory or file. Returns reasons (empty = clean)."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        report = Path(tf.name)
    try:
        try:
            r = subprocess.run(
                ["gitleaks", "dir", str(path), "--no-banner", "--redact", "--ignore-gitleaks-allow", "--exit-code", "0", "-r", str(report)],
                capture_output=True, text=True, timeout=120,
            )
        except FileNotFoundError as e:
            # not on this run's PATH (a cron PATH has its own): the scan cannot say anything about the drop, and the
            # drop is not at fault. It must not be rejected for it.
            raise Parked("gitleaks", f"gitleaks cannot be run, so no drop can be scanned for secrets: {e}") from None
        except (OSError, subprocess.TimeoutExpired) as e:
            return [f"{label}: gitleaks failed to run: {e}"]
        if r.returncode != 0:
            return [f"{label}: gitleaks failed to run (rc={r.returncode}): {r.stderr.strip()[:200]}"]
        findings = json.loads(report.read_text() or "[]")
        # name the file inside the scanned folder; the folder itself is a scratch path
        return [f"{label}: gitleaks {f.get('RuleID')} in {str(f.get('File', '')).replace(str(path) + '/', '')}:{f.get('StartLine')}"
                for f in findings]
    finally:
        report.unlink(missing_ok=True)


def chat_hook(address: str) -> Callable[[str], None]:
    """Where announcements go. An http address is the chat server; `file:<path>` appends each
    line to that file instead, which is how a run outside the tests is pointed at a recorder."""
    if address.startswith("file:"):
        record = Path(address[len("file:"):])

        def note(body: str) -> None:
            record.parent.mkdir(parents=True, exist_ok=True)
            with record.open("a", encoding="utf-8") as out:
                out.write(body + "\n")
        return note

    def post(body: str) -> None:
        try:
            payload = json.dumps({"name": "chat__send", "arguments": {"from": CHAT_FROM, "channel": CHAT_CHANNEL, "body": body}}).encode()
            req = urllib.request.Request(address, data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:  # chat is best-effort; the log is the record
            log(f"chat post failed: {e}")
    return post


def git_push(site_dir: Path, branch: str) -> None:
    sh(["git", "push", "-q", "origin", f"HEAD:{branch}"], cwd=site_dir)


def fetch_page(url: str) -> tuple[int, str]:
    """(status, body) after following redirects. 0 when nothing answered."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "site-publisher", "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=20) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def wait_until_live(url: str, needles: list[str], *, limit: float = LIVE_WAIT, every: float = LIVE_EVERY,
                    fetch: Callable[[str], tuple[int, str]] = fetch_page,
                    sleep: Callable[[float], None] = time.sleep,
                    clock: Callable[[], float] = time.monotonic) -> bool:
    """True once the address answers 200 with every needle in its text; False after the limit."""
    deadline = clock() + limit
    attempt = 0
    while True:
        attempt += 1
        status, text = fetch(f"{url}?cb={attempt}")
        if status == 200 and all(needle in html.unescape(text) for needle in needles):
            return True
        if clock() >= deadline:
            return False
        sleep(every)


def run_gate(tree: Path, only: list[str] | None = None) -> list[str]:
    """The standing gate on a tree. Empty when it passes, else what failed. `only` adds pytest
    arguments, for a check of a door that wants one rule of the gate and not all of it."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["COLUMNS"] = "400"   # pytest cuts each line of its summary to the terminal's width, and the reason is at the end
    try:
        r = subprocess.run([sys.executable, *GATE, *(only or [])], cwd=tree, capture_output=True, text=True, timeout=900, env=env)
    except subprocess.TimeoutExpired:
        return ["the gate did not finish in 15 minutes"]
    if r.returncode == 0:
        return []
    failed = [ln.replace(str(tree) + "/", "")[:400] for ln in r.stdout.splitlines() if ln.startswith(("FAILED ", "ERROR "))]
    last = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or ["no output"])[-1]
    return failed[:10] or [f"pytest ended with code {r.returncode}: {last.replace(str(tree) + '/', '')[:300]}"]


def read_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    return state if isinstance(state, dict) else {}


def write_state(path: Path, state: dict) -> None:
    """Whole or not at all: a run that stops while writing leaves the file as it was."""
    text = json.dumps(state, indent=1, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    with fresh.open("w", encoding="utf-8") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    os.replace(fresh, path)


# ---------------------------------------------------------------- settings

# Every name a real run reads from the environment: the first seven here, the last four in
# b2_publish.Folders.real. A test keeps this list equal to the names the two files read.
ENV_NAMES = ("SITE_PUBLISH_SITE_DIR", "SITE_PUBLISH_REMOTE", "SITE_PUBLISH_BRANCH", "SITE_PUBLISH_SITE_URL",
             "SITE_PUBLISH_DENY_FILE", "SITE_PUBLISH_STATE_FILE", "SITE_PUBLISH_CHAT_URL",
             "SITE_PUBLISH_INBOX", "SITE_PUBLISH_PUBLISHED", "SITE_PUBLISH_REJECTED", "SITE_PUBLISH_LOCK")


def known_names_only(env) -> None:
    """Stop when the environment holds a SITE_PUBLISH_ name that nothing reads. Each setting falls
    back to its real value when its name is absent, so a misspelled name meant to point a trial
    run at a scratch folder would point it at the real one without a word."""
    unknown = sorted(name for name in env if name.startswith("SITE_PUBLISH_") and name not in ENV_NAMES)
    if unknown:
        raise SystemExit(f"unknown name in the environment: {', '.join(unknown)}. Nothing was run, because the real value "
                         f"would have been used in its place. The names are: {', '.join(ENV_NAMES)}")


@dataclass
class Settings:
    """Everything a release touches outside its scratch folders. No field has a default, so a
    test, a dry run or a proof has to name every one and cannot reach a real folder by leaving
    one out."""
    site_dir: Path                                  # the checkout the door commits in
    remote: str                                     # what that checkout's origin must be
    branch: str
    site_url: str
    deny_file: Path
    state_file: Path                                # what was parked or pushed and not yet seen live
    chat: Callable[[str], None]
    push: Callable[[Path, str], None]
    wait_live: Callable[[str, list[str]], bool]
    gate: Callable[[Path], list[str]]
    gitleaks: Callable[[Path, str], list[str]]
    now: Callable[[], dt.datetime]                  # the host's clock, with its time zone
    log: Callable[[str], None]

    @classmethod
    def real(cls, env: dict[str, str] | None = None, **changes) -> "Settings":
        """The values the publisher runs with. Each path, the remote, the site address and
        the chat hook can be changed by an environment variable."""
        env = os.environ if env is None else env
        known_names_only(env)
        config = HOME / ".config/site-publish"
        values = dict(
            site_dir=Path(env.get("SITE_PUBLISH_SITE_DIR", HOME / "src/konradish.github.io-publish")),
            remote=env.get("SITE_PUBLISH_REMOTE", SITE_REMOTE),
            branch=env.get("SITE_PUBLISH_BRANCH", "master"),
            site_url=env.get("SITE_PUBLISH_SITE_URL", build.SITE_URL),
            deny_file=Path(env.get("SITE_PUBLISH_DENY_FILE", config / "deny-terms.txt")),
            state_file=Path(env.get("SITE_PUBLISH_STATE_FILE", config / "state.json")),
            chat=chat_hook(env.get("SITE_PUBLISH_CHAT_URL", CHAT_URL)),
            push=git_push,
            wait_live=wait_until_live,
            gate=run_gate,
            gitleaks=gitleaks_scan,
            now=lambda: dt.datetime.now().astimezone(),
            log=log,
        )
        values.update(changes)
        return cls(**values)


# ---------------------------------------------------------------- the source of a post

@dataclass
class Source:
    """One post as a door read it. The door has not decided anything about the site yet."""
    name: str                       # the file's name, for log lines
    slug: str
    title: str
    excerpt: str
    tags: list[str]
    date: dt.date                   # the date the source carries; a new post shows it
    hero: str | None
    body: str
    images: Path | None = None      # a folder of pictures for static/blog/<slug>/
    mapped: list[str] = field(default_factory=list)   # what the door changed in the body, for the log line


@dataclass
class Door:
    """What differs between the doors."""
    author: str                                     # the record says this, whatever the source says
    committer: tuple[str, str] | None               # (name, email) for the commit; None = the checkout's own
    message: Callable[[Source, bool], str]          # the commit message, given the source and whether it is new
    pii: bool                                       # scan what the post adds for personal data and deny terms
    scanned: bool                                   # the record may say the post went through that scan
    code: tuple[str, ...]                           # this door's own files, which must be the ones on master
    extra: Callable[[Path, Source, bool], list[str]] | None = None   # other files the door writes; returns their paths


@dataclass
class Outcome:
    kind: str                       # published, updated, skip, dry-run, preview or not-live
    slug: str
    title: str
    url: str
    new: bool
    commit: str | None = None
    needles: list[str] = field(default_factory=list)
    changes: "Changes | None" = None
    files: list[str] = field(default_factory=list)   # the source files the release wrote
    mapped: list[str] = field(default_factory=list)
    front: dict = field(default_factory=dict)        # the record's front matter as stamped


class FrontMatterLoader(yaml.SafeLoader):
    """YAML for the front matter of a drop, without aliases. An alias is a name for a value written earlier, and a
    few hundred bytes of aliases that name aliases are a value of billions of items: printing it, to put it in a
    message, filled the host's memory. Nothing a front matter says needs one. An anchor (&name) with no alias to it
    is only a label and is read."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise ValueError("the front matter has an alias (*name), which a drop may not use; write the value out")
        return super().compose_node(parent, index)


def source_date(value: object) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str) and len(value) <= 64:
        try:
            return dt.datetime.strptime(value[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    raise ValueError("frontmatter 'date' must be a date written year-month-day, like 2026-11-29")


def parse_source(text: str, today: dt.date) -> tuple[dict, str]:
    """Front matter and body of a Markdown source in the drop format. Raises ValueError with
    the reason when the front matter is missing, lacks a required key or is dated in the future."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        raise ValueError("no YAML frontmatter")
    fm = yaml.load(m.group(1), Loader=FrontMatterLoader) or {}
    if not isinstance(fm, dict):
        raise ValueError("frontmatter is not a list of keys")
    for k in ("title", "date", "excerpt"):
        if not fm.get(k):
            raise ValueError(f"frontmatter missing '{k}'")
    d = source_date(fm["date"])
    if d < FIRST_DATE:
        raise ValueError(f"frontmatter date {d} is before the year 2000, which is a slip: write the day the essay is dated")
    if d > today:
        raise ValueError(f"frontmatter date {d} is in the future (The Guard shipped 9/23 dated 9/24)")
    for k in ("title", "excerpt"):
        if isinstance(fm[k], (bool, list, dict)):
            raise ValueError(f"frontmatter '{k}' must be text")
        fm[k] = " ".join(str(fm[k]).split())   # one line: these go into lists, log lines and announcements
    tags = fm.get("tags") or []
    tags = [tags] if isinstance(tags, str) else tags
    if not isinstance(tags, list) or any(isinstance(t, (list, dict)) for t in tags):
        raise ValueError("frontmatter 'tags' must be a list of words")
    fm["tags"] = [str(t) for t in tags]
    fm["date"] = d
    if fm.get("hero") is not None and not isinstance(fm["hero"], str):
        raise ValueError("frontmatter 'hero' must be a file name")
    if fm.get("hero") is not None and not HERO_NAME.fullmatch(fm["hero"]):
        raise ValueError(f"frontmatter 'hero' must be the name of a picture in the post's folder (letters, digits, dot, hyphen, "
                         f"underscore), not {shorter(repr(fm['hero']), 60)}")
    for k, value in [("title", fm["title"]), ("excerpt", fm["excerpt"]), ("hero", fm.get("hero")), *(("tags", t) for t in fm["tags"])]:
        odd = UNKEEPABLE.search(value or "")
        if odd:
            raise ValueError(f"frontmatter '{k}' holds a character a record cannot keep (U+{ord(odd.group(0)):04X}); use plain text")
    return fm, text[m.end():]


# How long a drop may take to be turned into a page. An essay takes a tenth of a second. Python-Markdown is slow on long runs of
# unfinished links and tags (a hundred kilobytes of "[x](" took three minutes), and an essay that was slow went onto master and
# slowed every build after it, the host's build and every later door run included. The drop's size limit bounds the time but
# does not make it short; this does.
RENDER_SECONDS = 5


class _TooSlow(BaseException):
    """Raised by the timer, and not an Exception, so that nothing in the Markdown library catches it."""


def render_within(body: str, title: str, seconds: float | None = None) -> None:
    """Turn a body into a page the way the build does, and refuse it if that takes longer than the limit. A timer that runs out
    stops pure Python, which is all the library is. Where signals are not usable (a thread that is not the main one) the body
    is rendered without a limit."""
    seconds = RENDER_SECONDS if seconds is None else seconds
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "setitimer"):
        return

    def run_out(signum, frame):
        raise _TooSlow

    before = signal.signal(signal.SIGALRM, run_out)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        build.render_markdown(body, title)
    except _TooSlow:
        raise Refused([f"the essay takes more than {seconds:g} seconds to turn into a page; an ordinary one takes a tenth of a second. "
                       "Long runs of unfinished links or tags make the Markdown library slow, and a page that is slow stays slow "
                       "in every build after it. Close them, or take them out"]) from None
    except Exception:
        pass     # what else is wrong with the body, the build says in its own words
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def fenced_spans(text: str) -> list[tuple[int, int]]:
    """The stretches of a Markdown text that are fenced code, fence lines included, as offsets. An
    opening fence with no closing one runs to the end."""
    spans, start, fence, offset = [], 0, None, 0
    for line in text.splitlines(keepends=True):
        mark = FENCE.match(line)
        if mark and fence is None:
            fence, start = mark.group(1), offset
        elif mark and fence is not None and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) \
                and line.strip().strip(fence[0]) == "":
            spans.append((start, offset + len(line)))
            fence = None
        offset += len(line)
    if fence is not None:
        spans.append((start, len(text)))
    return spans


def cut_at_boundary(text: str) -> tuple[str, int | None]:
    """The text above the publish boundary, and how many lines the boundary left out (the lines of the
    comment itself and everything after it). The boundary is the first HTML comment outside a code
    fence that holds the words PUBLISH BOUNDARY, in capitals, on one line or over several; everything
    from the start of that comment is left out. Without the words anywhere the text is returned whole,
    with None.

    Fail closed, with Refused: the words in any spelling and no comment the door reads as the boundary
    (lower case, PUBLISH-BOUNDARY, inside a code fence, or in a comment that is never closed); or a
    comment that is opened and, before it is closed, another one opens, with the words in it, so that
    the door cannot tell where the boundary starts."""
    fenced = fenced_spans(text)
    line_of = lambda offset: text.count("\n", 0, offset) + 1
    at, unclosed = 0, None
    while (start := text.find("<!--", at)) != -1:
        if any(a <= start < b for a, b in fenced):
            at = start + 4
            continue
        end = text.find("-->", start + 4)
        if end == -1:
            unclosed = start
            break
        inside = text[start + 4:end]
        if BOUNDARY_WORDS in inside:
            if "<!--" in inside:
                raise Refused([f"the comment that opens on line {line_of(start)} is not closed before another one opens "
                               f"(line {line_of(start + 4 + inside.index('<!--'))}), and the words {BOUNDARY_WORDS} are in it. "
                               "The door cannot tell where the boundary starts. Close the first comment, or take it out. "
                               "Nothing was published, because the lines below might be private"])
            return text[:start], len(text[start:].splitlines())
        at = end + 3
    loose = LOOSE_BOUNDARY.search(text)
    where = f"are on line {line_of(loose.start())}" if loose else ""
    if not loose:
        # the same words as a reader sees them: an entity, an invisible character, or a comment end between the two words
        loose = LOOSE_BOUNDARY.search(re.sub(r"<!--|--!?>", " ", tidy(text)))
        where = "are in the text, written with an entity, an invisible character, or split by comment marks"
    if loose:
        raise Refused([f"the words {BOUNDARY_WORDS} (as {loose.group(0)!r}) {where}, but not in an HTML comment "
                       f"that the door reads as the boundary. It reads a comment outside a code fence, closed, that holds the words "
                       f"{BOUNDARY_WORDS} in capitals, on one line or over several. Everything from the start of that comment is left out."
                       + (f" A comment that opens on line {line_of(unclosed)} is never closed." if unclosed is not None else "")
                       + " Nothing was published, because the lines below might be private"])
    return text, None


def map_poem(body: str) -> tuple[str, int]:
    """The one change a door makes to a body: the inline-styled poem wrapper the old site asked
    for becomes the site's poem class, which has the same three declarations. The build refuses
    every inline style, so any other one is left for it to refuse. Code blocks are not touched."""
    out, fence, count = [], None, 0
    for line in body.splitlines(keepends=True):
        mark = FENCE.match(line)
        if mark and fence is None:
            fence = mark.group(1)[0]
        elif mark and mark.group(1)[0] == fence and line.strip().strip(fence) == "":
            fence = None
        elif fence is None:
            tag = POEM_TAG.match(line)
            if tag:
                declared = dict(
                    (part.split(":", 1)[0].strip().lower(), part.split(":", 1)[1].strip().lower())
                    for part in tag.group(2).split(";") if ":" in part
                )
                if declared == POEM_STYLE:
                    line = f'{tag.group(1)}<div class="poem">' + line[tag.end():]
                    count += 1
        out.append(line)
    return "".join(out), count


def read_regular(path: Path | str, dir_fd: int | None = None, limit: int | None = None) -> bytes:
    """The bytes of a regular file, opened so that a symbolic link is refused, not followed. With
    dir_fd the name is read inside the folder that handle stands for. With a limit, no more than that
    many bytes are read: a file that is longer comes back one byte over the limit, which says so."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as file:
            return file.read() if limit is None else file.read(limit + 1)
    finally:
        os.close(fd)


# What a folder of pictures may hold when a door copies it. The gate's own limit for one post's pictures
# (tests/test_site.py has the same number, and a test says so) is what a post may have: a heavier folder is refused by it
# after the copy, and 300 MB took 35 copies of itself, 10.6 GB of temporary space (memory, on the host), to get there. Nothing a post needs is more than a few folders deep or a few hundred files.
PICTURES_LIMIT = 1_000_000
# A folder up to five times that is still copied, so that the gate can say what it weighs and by how much it is over (a
# reason that names no number is one the agent cannot act on); one that is heavier than that stops the copy.
PICTURES_COPY_LIMIT = 5 * PICTURES_LIMIT
PICTURE_FILES_LIMIT = 200
FOLDER_DEPTH_LIMIT = 5


class _TooMuch(Exception):
    """The folder is over a limit: the copy stops here, and the reason is in the problems."""


def printable(name: str) -> str:
    """A file name fit for a reason, a log line and a chat line: printable ASCII only. The agent chooses these names, and a name
    that is not valid UTF-8 cannot be written to a reason file or printed."""
    return re.sub(r"[^ -~]", "?", name)


def hold_folder(source: Path | str, target: Path, dir_fd: int | None = None) -> list[str]:
    """Copy a dropped folder into a place only the publisher writes, and say what is wrong with
    it. Every folder and file is opened without following a symbolic link, so a link put there
    at any moment is refused, never read. What is scanned afterwards is this copy, and so is
    what is published; a file swapped in the drop folder later changes nothing. With dir_fd the
    source is a name inside the folder that handle stands for. The copy stops at once when the folder
    is nested too deep, holds too many files or more bytes than the limit for one post's pictures."""
    problems: list[str] = []
    used = {"bytes": 0, "files": 0}

    def copy(folder_fd: int, into: Path, shown: str, depth: int) -> None:
        if depth > FOLDER_DEPTH_LIMIT:
            problems.append(f"image folder: folders are nested more than {FOLDER_DEPTH_LIMIT} levels deep, at {shown}")
            raise _TooMuch
        into.mkdir()
        for entry in sorted(os.scandir(folder_fd), key=lambda e: e.name):
            rel_name = f"{shown}{printable(entry.name)}"
            try:
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder_fd)
            except OSError:
                problems.append(f"image folder: {rel_name} is a symbolic link or cannot be opened")
                continue
            try:
                mode = os.fstat(fd).st_mode
                if stat.S_ISDIR(mode):
                    if not FOLDER_NAME.fullmatch(entry.name):
                        problems.append(f"image folder: the folder name {rel_name!r} must be letters, digits, hyphen and underscore (no dot)")
                    else:
                        copy(fd, into / entry.name, rel_name + "/", depth + 1)
                elif not stat.S_ISREG(mode):
                    problems.append(f"image folder: {rel_name} is not a regular file")
                elif Path(entry.name).suffix.lower() not in IMAGE_TYPES or not IMAGE_NAME.fullmatch(entry.name):
                    problems.append(f"image folder: {rel_name} is not a picture this site publishes "
                                    f"(allowed: {' '.join(sorted(IMAGE_TYPES))}; names of letters, digits, dot, hyphen, underscore)")
                else:
                    used["files"] += 1
                    if used["files"] > PICTURE_FILES_LIMIT:
                        problems.append(f"image folder: more than {PICTURE_FILES_LIMIT} files")
                        raise _TooMuch
                    with os.fdopen(fd, "rb", closefd=False) as file, (into / entry.name).open("wb") as out:
                        for block in iter(lambda: file.read(1 << 16), b""):
                            used["bytes"] += len(block)
                            if used["bytes"] > PICTURES_COPY_LIMIT:
                                problems.append(f"image folder: more than {PICTURES_COPY_LIMIT:,} bytes of pictures; the most one post may have is "
                                                f"{PICTURES_LIMIT:,} (the copy stopped at {rel_name})")
                                raise _TooMuch
                            out.write(block)
            finally:
                os.close(fd)

    try:
        top = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=dir_fd)
    except OSError:
        return [f"image folder {Path(source).name}/ is a symbolic link or not a folder"]
    try:
        copy(top, target, "", 0)
    except _TooMuch:
        pass
    finally:
        os.close(top)
    return problems


def folder_digest(source: Path | str, dir_fd: int | None = None) -> str | None:
    """A fingerprint of a dropped folder: every name in it, every kind of entry and every byte of every file, read
    the way hold_folder reads it (no link is followed; a link is a mark of its own). None when there is no folder
    of that name, so that "there was none" and "there is none" are equal. A door takes one when it copies the folder
    and one before it moves the folder away, and moves it only if the two are equal."""
    try:
        top = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=dir_fd)
    except FileNotFoundError:
        return None
    except OSError:
        return "a link, or not a folder"
    digest = hashlib.sha256()

    def walk(folder_fd: int, depth: int) -> None:
        for entry in sorted(os.scandir(folder_fd), key=lambda e: e.name):
            name = entry.name.encode("utf-8", "surrogateescape")
            try:
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder_fd)
            except OSError:
                digest.update(b"L%d:%s" % (len(name), name))      # a link, or something that cannot be opened
                continue
            try:
                mode = os.fstat(fd).st_mode
                if stat.S_ISDIR(mode):
                    digest.update(b"D%d:%s" % (len(name), name))
                    if depth < 64:
                        walk(fd, depth + 1)
                    else:
                        digest.update(b"deep")
                    digest.update(b"/")
                elif stat.S_ISREG(mode):
                    digest.update(b"F%d:%s%d:" % (len(name), name, os.fstat(fd).st_size))
                    with os.fdopen(fd, "rb", closefd=False) as file:
                        for block in iter(lambda: file.read(1 << 20), b""):
                            digest.update(block)
                else:
                    digest.update(b"O%d:%s" % (len(name), name))
            finally:
                os.close(fd)

    try:
        walk(top, 0)
    finally:
        os.close(top)
    return digest.hexdigest()


def image_problems(folder: Path) -> list[str]:
    """Why a folder of pictures cannot be published as it is. Only picture files go to the
    site through a post: a page or a script in that folder would be served as one."""
    problems = []
    if folder.is_symlink():
        return [f"image folder {folder.name}/ is a symbolic link"]
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder).as_posix()
        if path.is_symlink():
            problems.append(f"image folder: {rel} is a symbolic link")
        elif path.is_dir():
            if not FOLDER_NAME.fullmatch(path.name):
                problems.append(f"image folder: the folder name {rel!r} must be letters, digits, hyphen and underscore (no dot)")
        elif not path.is_file():
            problems.append(f"image folder: {rel} is not a regular file")
        elif path.suffix.lower() not in IMAGE_TYPES or not IMAGE_NAME.fullmatch(path.name):
            problems.append(f"image folder: {rel} is not a picture this site publishes "
                            f"(allowed: {' '.join(sorted(IMAGE_TYPES))}; names of letters, digits, dot, hyphen, underscore)")
    return problems


# ---------------------------------------------------------------- two builds and their difference

def export(site_dir: Path, rev: str, dest: Path) -> None:
    """The tree of one commit: no .git, and nothing a work tree has collected."""
    done = subprocess.run(["git", "-C", str(site_dir), "archive", "--format=tar", rev], capture_output=True, timeout=300)
    if done.returncode != 0:
        raise RuntimeError(f"git archive {rev} -> rc={done.returncode}: {done.stderr.decode('utf-8', 'replace').strip()[:400]}")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        tar.extractall(dest, filter="data")


def build_tree(tree: Path, out: Path) -> None:
    """Build one exported tree into an empty folder. A stop is reported without the scratch path."""
    try:
        build.build(content=tree / "content", out=out, templates=tree / "templates", static=tree / "static")
    except build.BuildError as error:
        raise build.BuildError(str(error).replace(str(tree) + "/", "")) from None
    except Exception as error:  # a broken template or a missing file: still a stopped build
        raise build.BuildError(f"{type(error).__name__}: {str(error).replace(str(tree) + '/', '')}") from None


@dataclass
class Changes:
    """What a second build has that a first does not, by file name inside dist/."""
    added: list[str]
    changed: list[str]
    removed: list[str]

    def __bool__(self) -> bool:
        return bool(self.added or self.changed or self.removed)

    def every(self) -> list[str]:
        return self.added + self.changed + self.removed


def files_in(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() or p.is_symlink()}


def compare(first: Path, second: Path) -> Changes:
    a, b = files_in(first), files_in(second)
    changed = sorted(name for name in a & b if (first / name).read_bytes() != (second / name).read_bytes())
    return Changes(sorted(b - a), changed, sorted(a - b))


def as_text(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


def known_lines(*folders: Path) -> set[str]:
    """Every line of every text file under these folders, each stripped. What a site already says."""
    known: set[str] = set()
    for folder in folders:
        for path in folder.rglob("*"):
            if path.is_file():
                text = as_text(path)
                if text is not None:
                    known.update(line.strip() for line in text.splitlines())
    known.discard("")
    return known


def what_is_added(first: Path, second: Path, changes: Changes, into: Path, known: set[str] | None = None) -> dict[str, str]:
    """What the second build adds to the first, which is what the post contributes and all that a scan
    of the build should read. A new file is read whole, except that a line the first build already has
    somewhere (`known`) is published text repeated, not added, and that the list of other posts at its
    foot is left out: it names other posts, and a term in one of their titles is theirs. In a changed
    file, the lines the first build's copy does not have. Returned as text by file name, and written
    under the same names into `into` for a scanner that reads files. A file that is not text is copied
    whole and left out of the returned text."""
    added: dict[str, str] = {}
    known = known or set()
    for name in changes.added + changes.changed:
        target = into / name
        target.parent.mkdir(parents=True, exist_ok=True)
        new = as_text(second / name)
        old = as_text(first / name) if name in changes.changed else ""
        if new is None or old is None:
            shutil.copyfile(second / name, target)
            continue
        if name in changes.changed:
            had = Counter(old.splitlines())
            lines = []
            for line in new.splitlines():
                if had[line] > 0:
                    had[line] -= 1
                else:
                    lines.append(line)
            new = "\n".join(lines) + "\n"
        else:
            if name.endswith(".html"):
                new = build.split_other_posts(new)[0]
            new = "\n".join(line for line in new.splitlines() if line.strip() not in known) + "\n"
        target.write_text(new, encoding="utf-8")
        added[name] = new
    return added


def outside_its_own(changes: Changes, slug: str, first: Path, second: Path) -> list[str]:
    """The files a post would add, change or remove that are not its to touch. Its own are its
    page, its share image and its image folder. The pages that list posts change with it. On
    another post's page only the list of other posts may change."""
    own = {f"blog/{slug}.html", f"og/{slug}.png"}
    outside = []
    for name in changes.every():
        if name in own or name.startswith(f"blog/{slug}/"):
            continue
        if name in changes.changed:
            if name in LISTS:
                continue
            if re.fullmatch(r"blog/[^/]+\.html", name):
                before, after = as_text(first / name), as_text(second / name)
                if before is not None and after is not None:
                    outside_before, lists_before = build.split_other_posts(before)
                    outside_after, lists_after = build.split_other_posts(after)
                    if lists_before == 1 == lists_after and outside_before == outside_after:
                        continue
        outside.append(name)
    return outside


def committed_files(tree: Path, files: list[str]) -> dict[str, Path]:
    """Every file a commit of these paths would hold, by its name in the repository: a path names a file,
    or a folder and everything under it."""
    found: dict[str, Path] = {}
    for name in files:
        path = tree / name
        for item in (sorted(p for p in path.rglob("*") if not p.is_dir()) if path.is_dir() else [path]):
            found[item.relative_to(tree).as_posix()] = item
    return found


def scan_committed(tree: Path, files: list[str], deny_terms: list[str] | None, into: Path, known: set[str] | None = None) -> list[str]:
    """What the commit would hold, scanned as it will be written. Each file is copied under its own
    name into `into`, for the scanner that reads files. With a deny list (a door that scans for
    personal data), each file's text and each path is read for personal data and the deny list: a
    tag reaches no built page, and a picture's name, or the name of a folder around it, is public
    in the repository and in the address of the picture. A file that is not text is read as bytes
    for the deny list, because a name can sit in a picture's metadata. A line of text that the site
    already has (`known`) is published text repeated, and is not read again."""
    reasons: list[str] = []
    known = known or set()
    for name, path in committed_files(tree, files).items():
        target = into / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        if deny_terms is None:
            continue
        reasons += pii_scan(name, deny_terms, f"{name} (file name)")
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
            reasons += pii_scan("\n".join(line for line in text.splitlines() if line.strip() not in known), deny_terms, name)
        except UnicodeDecodeError:
            reasons += [f"{name}: deny-term -> {term!r}" for term in deny_hits_in_bytes(data, deny_terms)]
    return reasons


def staged_differs(site: Path, tree: Path, files: list[str]) -> list[str]:
    """The post's files as git has staged them, against the same paths in the tree that was
    built, scanned and gated: every name that one side lacks or that does not hold the same
    bytes. Left to itself git leaves out a file that .gitignore names, and the site's own
    settings can have it rewrite a file on the way in; either way the commit would not be the
    tree that passed."""
    built = committed_files(tree, files)
    hashed = subprocess.run(["git", "hash-object", "--no-filters", "--stdin-paths"], cwd=site, capture_output=True, text=True,
                            input="".join(f"{path}\n" for path in built.values()), timeout=300)
    listed = subprocess.run(["git", "ls-files", "--cached", "--stage", "-z", "--", *files], cwd=site, capture_output=True,
                            text=True, timeout=300)
    if hashed.returncode != 0 or listed.returncode != 0:
        raise RuntimeError(f"cannot compare what is staged with what was built: {(hashed.stderr or listed.stderr).strip()[:300]}")
    want = dict(zip(built, hashed.stdout.split(), strict=True))
    have = {}
    for entry in listed.stdout.split("\0"):
        if entry:
            about, name = entry.split("\t", 1)
            have[name] = about.split()[1]
    return sorted(name for name in want.keys() | have.keys() if want.get(name) != have.get(name))


def reserved_names(dist: Path) -> set[str]:
    """Every name at the top of the built site: its pages, folders and files, with and without
    their extensions. A post with one of these as its slug would sit beside, or under, a page
    of the same name."""
    names = set()
    for path in dist.iterdir():
        names |= {path.name, path.name.split(".")[0]}
    return names | {"index"}


# ---------------------------------------------------------------- the record

def now_stamp(now: dt.datetime, day: dt.date | None = None) -> dt.datetime:
    """This moment, to the second, written so that the date it shows is the day meant: in UTC
    when UTC is on that day, otherwise in the host's own zone."""
    now = now.replace(microsecond=0)
    day = day or now.date()
    return now.astimezone(UTC) if now.astimezone(UTC).date() == day else now


def stamp_published(day: dt.date, now: dt.datetime, taken: list[dt.datetime]) -> dt.datetime:
    """When a new post was published, by the door's clock and never by hand. The date shown
    stays the date the source carries: this moment when that date is today, otherwise that date
    at 12:00 UTC. Either way it is moved to just after every record already on that date, so
    the order of a day's posts is the order they were published in."""
    if day in (now.date(), now.astimezone(UTC).date()):
        stamp = now_stamp(now, day)
    else:
        stamp = dt.datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    for other in sorted(t for t in taken if t.date() == day):
        if other >= stamp:
            stamp = other + dt.timedelta(seconds=1)
    if stamp.date() != day:
        raise Refused([f"date {day}: no second left on that day after the posts already published on it"])
    return stamp


def record_text(front: dict, body: str) -> str:
    lines = ["---"]
    for key, value in front.items():
        if value is True:
            lines.append(f"{key}: true")
        elif isinstance(value, dt.datetime):
            lines.append(f"{key}: {build.iso(value)}")
        elif isinstance(value, list):
            lines.append(f"{key}: [{', '.join(json.dumps(v, ensure_ascii=False) for v in value)}]")
        elif key in ("author", "tables"):  # one of a few fixed words
            lines.append(f"{key}: {value}")
        else:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n" + (body if body.endswith("\n") else body + "\n")


def find_record(tree: Path, slug: str) -> Path | None:
    found = [p for p in (tree / "content" / "posts").rglob("*.md") if p.stem == slug]
    return found[0] if found else None


def write_record(tree: Path, existing: Path | None, slug: str, front: dict, body: str) -> Path:
    path = existing or tree / "content" / "posts" / f"{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = record_text(front, body)
    try:
        path.write_text(text, encoding="utf-8")
        read, read_body = build.split_front_matter(path)
    except (UnicodeError, yaml.YAMLError, build.BuildError) as error:
        raise Refused([f"frontmatter: a value cannot be written into a record and read back ({type(error).__name__})"]) from None
    kept = {k: (v if not isinstance(v, dt.datetime) else build.iso(v)) for k, v in front.items()}
    back = {k: (v if not isinstance(v, dt.datetime) else build.iso(v)) for k, v in read.items()}
    if back != kept or read_body != text.split("\n---\n", 1)[1]:
        raise Refused(["frontmatter: a value cannot be written into a record and read back the same"])
    return path


# ---------------------------------------------------------------- the release

def release(source: Source, door: Door, settings: Settings, *, dry_run: bool = False, preview: bool = False,
            show: Callable[[Outcome], None] | None = None,
            pushing: Callable[[Outcome], None] | None = None,
            announce: Callable[[Outcome], None] | None = None) -> Outcome:
    """Take one post from a door to the live site. Returns what happened; raises Refused when
    the post is at fault and Parked when something else is. The checkout in settings.site_dir
    must already stand on the commit to release on top of, with nothing uncommitted in it.

    `pushing` is called with the commit made and nothing pushed yet. A door that announces
    writes down there what it will announce: a run can stop at any moment after the push, and
    what was written before it is all the next run has. If `pushing` fails, nothing is pushed."""
    say = settings.log
    slug, site = source.slug, settings.site_dir
    if not build.SLUG.fullmatch(slug):
        raise Refused([f"slug {slug!r} must be lowercase-kebab"])
    if not source.body.strip():
        raise Refused(["the post has no body"])
    try:
        base = sh(["git", "rev-parse", "HEAD"], cwd=site).strip()
    except Exception as e:
        raise Parked("git", f"cannot read the checkout: {e}") from None

    with tempfile.TemporaryDirectory(prefix="release-") as scratch:
        work = Path(scratch)
        master, with_post = work / "master", work / "with-post"
        dist_a, dist_b = work / "dist-master", work / "dist-with-post"

        # 1. master alone. A failure here is not the post's fault.
        try:
            export(site, base, master)
        except Exception as e:
            raise Parked("git", f"cannot export {base[:7]}: {e}") from None
        for name in door.code:
            if not (master / name).is_file() or (master / name).read_bytes() != RUNNING.get(name, (ROOT / name).read_bytes()):
                raise Parked("site", f"this publisher is not the code on {settings.branch}: {name} differs. "
                                     f"Run it from a clone that was just reset to origin/{settings.branch}.")
        try:
            build_tree(master, dist_a)
        except build.BuildError as error:
            raise Parked("site", f"{settings.branch} at {base[:7]} does not build: {error}") from None
        failures = settings.gate(master)
        if failures:
            raise Parked("site", f"{settings.branch} at {base[:7]} fails the gate: {'; '.join(failures)}")

        # 2. whose slug is it
        if slug in reserved_names(dist_a):
            raise Refused([f"slug {slug!r} is a name the site itself uses for a page, a folder or a file; choose another"])
        existing = find_record(master, slug)
        new = existing is None
        old_front: dict = {}
        if existing is not None:
            old_front, _ = build.split_front_matter(existing)
            if old_front.get("author") != door.author:
                raise Refused([f"slug {slug!r} belongs to a post by {old_front.get('author')}: this door publishes "
                               f"as {door.author} only and never replaces a post of another author"])

        # 3. the record. The door sets the author and the times; the source sets neither.
        taken = []
        for path in (master / "content" / "posts").rglob("*.md"):
            stamp = build.split_front_matter(path)[0].get("published")
            if isinstance(stamp, dt.datetime) and stamp.tzinfo is not None:
                taken.append(stamp)
        front: dict = {"title": source.title, "author": door.author}
        front["published"] = stamp_published(source.date, settings.now(), taken) if new else old_front["published"]
        for kept in ("updated", "updated_anchor"):
            if kept in old_front:
                front[kept] = old_front[kept]
        front["excerpt"] = source.excerpt
        front["tags"] = source.tags
        if source.hero:
            front["hero"] = source.hero
        if "tables" in old_front:
            front["tables"] = old_front["tables"]
        if door.scanned:
            front["scanned"] = True

        # 4. master plus the post
        shutil.copytree(master, with_post)
        pictures = with_post / "static" / "blog" / slug
        if source.images is not None:
            problems = image_problems(source.images)
            if problems:
                raise Refused(problems)
            if pictures.exists():
                shutil.rmtree(pictures)
            shutil.copytree(source.images, pictures)
        record = write_record(with_post, find_record(with_post, slug), slug, front, source.body)
        files = [record.relative_to(with_post).as_posix()]
        if source.images is not None:
            files.append(f"static/blog/{slug}")
        if door.extra is not None:
            files += door.extra(with_post, source, new)
        try:
            build_tree(with_post, dist_b)
        except build.BuildError as error:
            raise Refused([f"build: {error}"]) from None
        changes = compare(dist_a, dist_b)
        url = settings.site_url + build.post_url(slug)

        if not new:
            if not changes:
                return Outcome("skip", slug, source.title, url, new, mapped=source.mapped)
            # A post dropped again and different: the door says when.
            front["updated"] = now_stamp(settings.now())
            front = {key: front[key] for key in ("title", "author", "published", "updated", "updated_anchor", "excerpt",
                                                 "tags", "hero", "tables", "scanned") if key in front}
            write_record(with_post, record, slug, front, source.body)
            shutil.rmtree(dist_b)
            try:
                build_tree(with_post, dist_b)
            except build.BuildError as error:
                raise Refused([f"build: {error}"]) from None
            changes = compare(dist_a, dist_b)

        # 5. what the post adds, and where
        added_files = work / "added"
        known = known_lines(master / "content", dist_a)
        added = what_is_added(dist_a, dist_b, changes, added_files, known)
        reasons = []
        deny_terms = load_deny_terms(settings.deny_file) if door.pii else None
        if door.pii:
            for name, text in added.items():
                reasons += pii_scan(text, deny_terms, name)
            for name in changes.added:
                reasons += pii_scan(name, deny_terms, f"{name} (file name)")
        if changes.added or changes.changed:
            reasons += settings.gitleaks(added_files, "built")
        committed = work / "committed"
        reasons += scan_committed(with_post, files, deny_terms, committed, known)
        reasons += settings.gitleaks(committed, "committed")
        outside = outside_its_own(changes, slug, dist_a, dist_b)
        if outside:
            reasons.append("the post would change files that are not its own page, picture or image folder, "
                           f"nor a list of posts: {', '.join(outside)}")
        if reasons:
            raise Refused(reasons)

        # 6. the gate, on the tree as it would be released
        failures = settings.gate(with_post)
        if failures:
            raise Refused([f"gate: {failure}" for failure in failures])

        stamp = ("published_time", front["published"]) if new else ("modified_time", front["updated"])
        needles = [build.typeset(source.title), f'article:{stamp[0]}" content="{build.iso(stamp[1])}"']
        outcome = Outcome("dry-run", slug, source.title, url, new, needles=needles, changes=changes, files=files,
                          mapped=source.mapped, front=front)
        if show is not None:
            show(outcome)
        if dry_run:
            return outcome

        # 7. write it into the checkout, commit only its files, push
        try:
            if sh(["git", "remote", "get-url", "origin"], cwd=site).strip() != settings.remote:
                raise RuntimeError(f"the checkout's origin is not {settings.remote}")
            for name in files:
                target, origin = site / name, with_post / name
                if origin.is_dir():
                    if target.exists():
                        shutil.rmtree(target)
                    shutil.copytree(origin, target)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(origin, target)
            if preview:
                build_tree(site, site / "dist")
                outcome.kind = "preview"
                return outcome
            # --force: .gitignore is about what people leave lying in a checkout, not about a post's
            # pictures. Without it a picture in a folder called out or build stays out of the commit.
            sh(["git", "add", "--force", "--all", "--", *files], cwd=site)
            staged = sh(["git", "diff", "--cached", "--name-only"], cwd=site).split()
            stray = [name for name in staged if not any(name == f or name.startswith(f + "/") for f in files)]
            if stray or not staged:
                raise RuntimeError(f"the commit would not hold exactly the post's files (staged: {staged})")
            differs = staged_differs(site, with_post, files)
            if differs:
                raise RuntimeError(f"git staged something other than what was built and checked: {', '.join(differs[:10])}")
            identity = ["-c", f"user.name={door.committer[0]}", "-c", f"user.email={door.committer[1]}"] if door.committer else []
            author = ["--author", f"{door.committer[0]} <{door.committer[1]}>"] if door.committer else []
            sh(["git", *identity, "commit", "-q", *author, "-m", door.message(source, new)], cwd=site)
            outcome.commit = sh(["git", "rev-parse", "HEAD"], cwd=site).strip()
            if pushing is not None:
                pushing(outcome)
            settings.push(site, settings.branch)
        except Exception as e:
            try:
                sh(["git", "reset", "-q", "--hard", base], cwd=site)
                sh(["git", "clean", "-qfdx", "--", *files], cwd=site)   # -x: also what .gitignore names, under the post's paths only
            except Exception as again:
                say(f"could not put the checkout back: {again}")
            raise Parked("git", f"commit or push failed, nothing is published: {e}") from None

    # 8. only a page that answers is announced as live
    live = settings.wait_live(url, needles)
    outcome.kind = ("published" if new else "updated") if live else "not-live"
    if announce is not None:
        announce(outcome)
    return outcome
