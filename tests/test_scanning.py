"""What the scans for personal data and the deny list read. The doors run them on a drop and on what it adds
to the site; these tests run them on short texts, with a made-up deny list."""

from __future__ import annotations

import sys

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import release as rel  # noqa: E402

ZW, SHY, WJ = "​", "­", "⁠"
DENY = ["Plantedname", "Planted Twoword"]
FULLWIDTH = "".join(chr(ord(c) + 0xFEE0) for c in "Plantedname")


def kinds(text: str) -> list[str]:
    return [reason.split(": ", 1)[1] for reason in rel.pii_scan(text, DENY, "x")]


@pytest.mark.parametrize("text", [
    "Plantedname is here.",
    "PLANTEDNAME is here.",
    "Planted\nTwoword wraps a line.",
    "Planted Twoword with a no-break space.",
    "Planted*name* in emphasis.",
    "Planted_name_ in emphasis.",
    "Planted~~name~~ struck out.",
    "Planted&#110;ame as an entity.",
    "Planted&#x6e;ame as a hex entity.",
    "Planted&amp;#110;ame twice over.",
    "Planted&shy;name with a named soft hyphen.",
    f"Planted{SHY}name with a soft hyphen.",
    f"Planted{ZW}name with a zero-width space.",
    f"Planted{WJ}name with a word joiner.",
    "Planted͏name with a combining grapheme joiner.",
    f"```\nPlanted{ZW}name in a code block\n```",
    "Planted<span></span>name across an empty tag.",
    "Planted<!-- note -->name across a comment.",
    "Planted <b>Twoword</b> split by markup.",
    "Planted<br>Twoword on two lines.",
    "[Planted](https://example.com) Twoword in a link.",
    "[Planted](https://example.com \"a title\") Twoword with a title.",
    FULLWIDTH + " in full-width letters.",
    "A Plantedname-like thing.",
    "A non-Plantedname thing.",
    "A Plantedname_ thing.",
    "12-Plantedname.",
    "Planted-Twoword with a hyphen.",
    "Planted_Twoword with an underscore.",
    "See /blog/planted-twoword for it.",
    "![Planted&#110;ame on a chart](/x.png)",
    '[a page](https://example.com "Planted&#110;ame")',
    '<p title="Planted&#110;ame">Words.</p>',
    "<img src=x.png alt='Plantedname'>",
    "<!-- never closed Planted<b></b>name",
    "<!-- a first one --> then <!-- Plantedname inside a second -->",
    "<!-- first never closed <!-- second --> Plantedname after.",
    "[Planted](" + "https://example.com/" + "x" * 400 + ") Twoword after a long address.",
    "The Plant\u0435dname swims, with a Cyrillic e.",
    "The \u0420lantedname swims, with a Cyrillic capital er.",
    "The Plantedn\u0430me swims, with a Cyrillic a.",
    "The Plantedna\u0301me swims, with an accent laid inside it.",
    "The Plante\u0308dname swims, with a diaeresis laid inside it.",
    "[a link](https://example.com/%50lantedname)",
    '<a href="https://example.com/?q=Planted%20Twoword">a link</a>',
    # what a browser's parser makes of the text, and a pattern over the text does not
    "Notes on Planted<!-->name-->.",                                    # a comment the specification ends at once
    "At Planted<!--> Twoword-->.",
    "Notes on Planted<!--->name-->.",
    "Planted<!-- x --!>name",
    'Planted<span class="a>b">name</span> with a > in a quoted value.',
    "Planted<span title='>'>name</span>",
    "Planted\x00name with a zero byte, which a browser drops.",
    "Planted\x08name with a backspace.",
    "Planted\x7fname with a delete.",
    "Planted\x9dname with a C1 control.",
    "Planted&#157;name by entity.",
    "<p>x</p>Planted<!-- -->name after a block.",
    "<p>Planted</p><p>Twoword</p> in two paragraphs.",
    "<ul><li>Planted</li><li>Twoword</li></ul>",
    "<table><tr><td>Planted</td><td>Twoword</td></tr></table>",
    "<em>x</em> Planted<!-- -->name after an inline element and a space.",
    "<!-- Planted<br>Twoword -->",
    "<!-- Plan<b>ted</b>name -->",
    "<!-- Planted<span></span>name inside a comment -->",
    "<![CDATA[Plantedname]]>",
    "<?x Plantedname ?>",
    "<noscript>Planted<!-->name--></noscript>",
])
def test_a_deny_term_is_found_as_a_reader_sees_it(text):
    assert any("deny-term" in kind for kind in kinds(text)), text


@pytest.mark.parametrize("term, text", [
    ("O'Brien", "O\u2019Brien"), ("O'Brien", "O&rsquo;Brien"), ("O'Brien", "O\u2018Brien"), ("O'Brien", "O\u02bcBrien"),
    ("O'Brien", "OBrien"), ("O'Brien", "O Brien"), ("O\u2019Brien", "O'Brien"),
    ("St. Louis", "St Louis"), ("St. Louis", "St.Louis"), ("St. Louis", "st-louis"),
    ("Quillon St.", "Quillon St"), ("Quillon St.", "Quillon St."),
    ("Mary-Ann", "Mary_Ann"), ("Mary-Ann", "Mary.Ann"), ("Mary-Ann", "Mary/Ann"), ("Mary-Ann", "Mary Ann"), ("Mary-Ann", "Mary - Ann"),
    ("a.b.c", "a b c"), ("a.b.c", "a-b-c"),
])
def test_a_deny_term_with_punctuation_is_found_with_the_punctuation_written_another_way(term, text):
    reasons = rel.pii_scan(f"A line with {text} in it.", [term], "x")
    assert any("deny-term" in reason for reason in reasons), (term, text, reasons)


def test_a_deny_term_with_punctuation_does_not_make_other_words_the_name():
    assert rel.pii_scan("Brien and O are two words; Louis went past St Peter.", ["O'Brien", "St. Louis"], "x") == []


@pytest.mark.parametrize("text", [
    "<em>x</em>Planted<!-- -->name is a longer word, as xPlantedname is without markup.",
    "A clean paragraph about checks.",
    "Plantednamesake and unplantedname are other words.",
    "Planted and Twoword far apart, in different sentences about other things entirely, never together.",
    "Contact contact@konradodell.com or bridge-2@konradodell.com.",
    "Version 10 of a thing, and 2026-11-29T16:00:00Z.",
    "Caf\u00e9, na\u00efve, \u00fcber, Z\u00fcrich and \u0447\u0438\u0442\u0430\u0442\u044c \u043f\u043e-\u0440\u0443\u0441\u0441\u043a\u0438 are ordinary words.",
    "A link to [a page](https://example.com/a%20page%2Fwith%20escapes).",
])
def test_ordinary_text_is_not_stopped(text):
    assert kinds(text) == [], text


@pytest.mark.parametrize("text,kind", [
    ("Call 469-555-0100 today.", "phone"),
    ("Call &#52;69-555-0100 today.", "phone"),
    ("Call 469&#8209;555&#8209;0100 today.", "phone"),
    ("Call 469-<b>555</b>-0100 today.", "phone"),
    ("Call ４６９-５５５-０１００ today.", "phone"),
    ("Write to hidden@example.org.", "email"),
    ("Write to hidden&#64;example.org.", "email"),
    (f"Write to hidden@example{ZW}.org.", "email"),
    ("Write to hidden＠example.org.", "email"),
    ("Open planted-host.lan now.", "lan-host"),
    (f"Open planted-host.{ZW}lan now.", "lan-host"),
    ("It is at 192.168.1.5.", "private-ipv4"),
    ("It is at 192&#46;168.1.5.", "private-ipv4"),
    ("See /home/someone/notes/ today.", "home-path"),
    ("See &#47;home&#47;someone&#47;notes&#47; today.", "home-path"),
    ("See [[A Vault Note]].", "wiki-link"),
    ("It stands at 1512 Some Street Ln.", "street-address"),
    ('<a href="mailto:hidden&#64;example.org">write</a>', "email"),
])
def test_personal_data_is_found_as_a_reader_sees_it(text, kind):
    assert any(f"{kind} ->" in reason for reason in kinds(text)), (text, kinds(text))


def test_each_reason_is_named_once_and_with_the_term_as_it_is_listed():
    got = rel.pii_scan("Plantedname, again Planted&#110;ame, and Planted*name*.", DENY, "page.html")
    assert got == ["page.html: deny-term -> 'Plantedname'"]


def test_a_long_run_of_dots_does_not_take_a_long_time():
    """The email pattern used to try every start in a run of dots and letters: twice the text, four times the time."""
    import time
    text = "a." * 20_000
    started = time.monotonic()
    rel.pii_scan(text, DENY, "x")
    assert time.monotonic() - started < 10.0   # a few hundredths of a second here; the host's build runs this too


@pytest.mark.parametrize("shape", ["a-", "123-", "[", "[[", "![x](", "<!--", "<a b=\"", "a.lan ", "&#", "<", "*", "a@b."])
def test_a_hostile_text_of_the_size_a_drop_may_have_is_scanned_in_seconds(shape):
    """A drop is read by an unattended publisher that holds its lock while it reads. Each of these is the start of
    something that is never finished, repeated to the size limit of a drop (100,000 bytes). A pattern that looks to
    the end of the text for each of the openings it never finds an end for made six of them take 22 to 117 seconds.
    The limit is far above what a slow machine needs (the worst takes about a second here), because the host's build
    runs this test and a slow builder must not fail an essay."""
    import time
    text = shape * (100_000 // len(shape))
    started = time.monotonic()
    rel.pii_scan(text, DENY, "x")
    rel.cut_at_boundary(text)
    assert time.monotonic() - started < 15.0, f"{shape!r} repeated to 100,000 bytes took {time.monotonic() - started:.1f} seconds"


# --- a picture is read as bytes -------------------------------------------------------------------------------------

import random  # noqa: E402
import struct  # noqa: E402
import zlib  # noqa: E402


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png_with(kind: bytes, data: bytes) -> bytes:
    header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    pixels = chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
    return b"\x89PNG\r\n\x1a\n" + header + chunk(kind, data) + pixels + chunk(b"IEND", b"")


def test_a_term_at_the_end_of_a_picture_text_chunk_is_found_whatever_byte_follows_it():
    """The four bytes after a chunk are its checksum, which are a letter or a digit about half the time. A term that
    must have a non-letter next to it was found in 92 of 200 pictures and missed in 108."""
    for number in range(200):
        picture = png_with(b"tEXt", f"Comment{number}\0lives at Plantedname".encode())
        assert rel.deny_hits_in_bytes(picture, DENY) == ["Plantedname"], number
    for number in range(200):   # a short name: at the end of a chunk, where the checksum follows, it is still a word
        assert rel.deny_hits_in_bytes(png_with(b"tEXt", f"Comment{number}\0Abc".encode()), ["Abc"]) == ["Abc"], number


@pytest.mark.parametrize("made", [
    lambda: png_with(b"tEXt", b"Comment\0Plantedname"),
    lambda: png_with(b"tEXt", b"Comment\0plantedname"),
    lambda: png_with(b"tEXt", b"Comment\0PLANTEDNAME and more"),
    lambda: png_with(b"zTXt", b"Comment\0\0" + zlib.compress(b"it names Plantedname")),
    lambda: png_with(b"iTXt", b"Comment\0\1\0\0\0" + zlib.compress("it names Plantedname".encode())),
    lambda: png_with(b"tEXt", b"Comment\0" + "Plantedname".encode("utf-16le")),
    lambda: png_with(b"tEXt", b"Comment\0" + "Plantedname".encode("utf-16be")),
    lambda: png_with(b"tEXt", b"Comment\0xPlantednamex"),
    lambda: b"\xff\xd8\xff\xfe\x00\x10Plantedname\xff\xd9",
    lambda: b"GIF89a\x01\x00\x01\x00\x00\x00\x00!\xfe\x0bPlantedname\x00;",
    lambda: b"\x00\x01\x02Planted_Twoword\xfe\xff",
    lambda: b"\x00\x01\x02Planted\0Twoword\xfe\xff",
    lambda: b"RIFF\x00\x00\x00\x00WEBPEXIF\x0b\x00\x00\x00Planted Twoword\x00",
])
def test_a_term_in_the_bytes_of_a_picture_is_found(made):
    assert rel.deny_hits_in_bytes(made(), DENY), made()


def test_a_picture_with_no_term_in_it_is_not_stopped():
    """Compressed pixels are random bytes. A term of five letters or more does not turn up in them by chance in any
    picture a post could hold (the chance for one picture is about a hundred-thousandth)."""
    noise = random.Random(7).randbytes(1_000_000)
    assert rel.deny_hits_in_bytes(noise, DENY) == []
    assert rel.deny_hits_in_bytes(png_with(b"tEXt", b"Software\0matplotlib version 3.9"), DENY) == []
    assert rel.deny_hits_in_bytes(png_with(b"tEXt", b"Comment\0Plantednamesake of a longer word"), ["Abc"]) == []
    assert rel.deny_hits_in_bytes(png_with(b"tEXt", b"Comment\0Abcdef"), ["Abc"]) == []


LOOKALIKE_DENY = ["Zebrafish", "Quillon Street", "Moose"]


@pytest.mark.parametrize("text", [
    "The zebrafısh swims, with a dotless i.",
    "The ᴢᴇʙʀᴀꜰɪꜱʜ swims, in small capitals.",
    "On Quiłłon Street, with a stroke.",
    "The Møøse is loose.",
    "The \u202ehsifarbez\u202c swims, written backwards with an override.",
    f"On \u202e{'Quillon Street'[::-1]}\u202c, backwards.",
])
def test_a_letter_drawn_like_another_and_text_written_backwards_by_an_override_are_the_name(text):
    got = [reason for reason in rel.pii_scan(text, LOOKALIKE_DENY, "x") if "deny-term" in reason]
    assert got, text


def test_a_drop_with_a_control_character_is_refused_whatever_it_is_next_to():
    """No essay needs one, and a browser drops some of them, so that the letters on either side are one word."""
    assert rel.control_character("Planted\x00name") == ("U+0000", 1)
    assert rel.control_character("a\nb\tc\r\nd") is None
    assert rel.control_character("fine\n\nthen \x0c a form feed\n") == ("U+000C", 3)
    assert rel.control_character("a\x85b") == ("U+0085", 1)
    assert rel.control_character("a\x7fb") == ("U+007F", 1)
    assert rel.control_character("caf\u00e9, \u200b, \u2028, \ufeff") is None   # format characters are read by the scans, not refused
