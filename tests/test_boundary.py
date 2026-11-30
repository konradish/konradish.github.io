"""The publish boundary of Konrad Odell's door: where his text ends and the vault's notes begin."""

from __future__ import annotations

import sys

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

import release as rel  # noqa: E402

# The shape of the one real boundary in his vault: a comment that opens on one line, goes on over
# two more, and closes before the notes that must stay private. The words are made up.
VAULT_SHAPE = (
    "The text of the post.\n\n---\n\n*This is the eighth in a [series](https://example.com/s) of notes.*\n\n"
    "<!-- PUBLISH BOUNDARY: everything below is vault-only. The Capture section is NOT\n"
    "     in the page and must not be. Strip it before re-running\n"
    "     the publisher on this file. -->\n\n"
    "## Capture\n\n- \"A quotation\"\n  - Connection: a private note\n  - See also: [[A Vault Note]]\n"
)


def test_the_shape_of_the_real_boundary_leaves_out_the_comment_and_everything_after_it():
    kept, left_out = rel.cut_at_boundary(VAULT_SHAPE)
    assert kept == VAULT_SHAPE[:VAULT_SHAPE.index("<!-- PUBLISH BOUNDARY")]
    assert kept.endswith("of notes.*\n\n")
    assert left_out == 9 and "Capture" not in kept and "private" not in kept and "[[" not in kept


@pytest.mark.parametrize("text,kept,left_out", [
    ("a\n<!-- PUBLISH BOUNDARY -->\nb\nc\n", "a\n", 3),
    ("a\n<!-- PUBLISH BOUNDARY: everything below is vault-only -->\n\nb\n", "a\n", 3),
    ("a\n\t<!--PUBLISH BOUNDARY-->  \r\nb\nc\n", "a\n\t", 3),
    ("a\n<!--\n  PUBLISH BOUNDARY\n-->\nb", "a\n", 4),
    ("a <!-- PUBLISH BOUNDARY --> b\nc\n", "a ", 2),
    ("a\n<!-- note -->\nb\n<!-- PUBLISH BOUNDARY -->\nc\n", "a\n<!-- note -->\nb\n", 2),
    ("The words PUBLISH BOUNDARY in a sentence.\n\n<!-- PUBLISH BOUNDARY -->\nprivate\n", "The words PUBLISH BOUNDARY in a sentence.\n\n", 2),
    ("```\n<!-- PUBLISH BOUNDARY -->\n```\n\nb\n<!-- PUBLISH BOUNDARY -->\nprivate\n", "```\n<!-- PUBLISH BOUNDARY -->\n```\n\nb\n", 2),
    ("~~~md\n<!-- PUBLISH BOUNDARY -->\n~~~\n<!-- PUBLISH BOUNDARY -->\nprivate\n", "~~~md\n<!-- PUBLISH BOUNDARY -->\n~~~\n", 2),
    ("<!-- PUBLISH BOUNDARY -->", "", 1),
])
def test_everything_from_the_start_of_the_comment_is_left_out(text, kept, left_out):
    assert rel.cut_at_boundary(text) == (kept, left_out)


@pytest.mark.parametrize("text", ["", "All of it is the post.\n", "<!-- an ordinary comment -->\ntext\n", "```\ncode\n```\n"])
def test_a_text_without_the_words_is_whole(text):
    assert rel.cut_at_boundary(text) == (text, None)


@pytest.mark.parametrize("text,why", [
    ("a\n<!-- publish boundary -->\nprivate\n", "(as 'publish boundary') are on line 2"),
    ("a\n<!-- Publish Boundary -->\nprivate\n", "(as 'Publish Boundary') are on line 2"),
    ("a\n<!-- PUBLISH-BOUNDARY -->\nprivate\n", "(as 'PUBLISH-BOUNDARY') are on line 2"),
    ("a\n<!-- PUBLISH  BOUNDARY -->\nprivate\n", "(as 'PUBLISH  BOUNDARY') are on line 2"),
    ("a\n<!-- PUBLISH_BOUNDARY -->\nprivate\n", "are on line 2"),
    ("a\n<!-- x --> PUBLISH BOUNDARY <!-- y -->\nprivate\n", "are on line 2"),
    ("a\n%% PUBLISH BOUNDARY %%\nprivate\n", "are on line 2"),
    ("a\n- PUBLISH BOUNDARY\nprivate\n", "are on line 2"),
    ("a\n```\n<!-- PUBLISH BOUNDARY -->\n```\nprivate\n", "are on line 3"),
    ("a\n```\n<!-- PUBLISH BOUNDARY -->\nprivate, in a fence that is never closed\n", "are on line 3"),
    ("a\n<!-- PUBLISH BOUNDARY: never closed\nprivate\n", "A comment that opens on line 2 is never closed"),
    ("a\n<!-- a note\n\nb\n<!-- PUBLISH BOUNDARY\nprivate\n", "A comment that opens on line 2 is never closed"),
    ("a\n<!-- PUBLISH&#32;BOUNDARY -->\nprivate\n", "written with an entity"),
    ("a\n<!-- PUBLISH&nbsp;BOUNDARY -->\nprivate\n", "written with an entity"),
    ("a\n<!-- PUBLISH --><!-- BOUNDARY -->\nprivate\n", "split by comment marks"),
    ("a\n<!-- PUBLISH\u200bBOUNDARY -->\nprivate\n", "written with an entity"),
    ("a\n<!-- PUBLISH BOUNDRY -->\nprivate\n", "(as 'PUBLISH BOUNDRY') are on line 2"),
    ("a\n<!-- \uff30\uff35\uff22\uff2c\uff29\uff33\uff28 BOUNDARY -->\nprivate\n", "written with an entity"),
])
def test_the_words_with_no_comment_the_door_can_read_stop_it(text, why):
    with pytest.raises(rel.Refused) as stopped:
        rel.cut_at_boundary(text)
    assert why in str(stopped.value) and "Nothing was published" in str(stopped.value)


def test_a_comment_opened_before_the_boundary_and_not_closed_stops_it():
    text = "a\n<!-- a note I never closed\n\nmore of the post\n\n<!-- PUBLISH BOUNDARY -->\nprivate\n"
    with pytest.raises(rel.Refused) as stopped:
        rel.cut_at_boundary(text)
    message = str(stopped.value)
    assert "the comment that opens on line 2 is not closed before another one opens (line 6)" in message and "PUBLISH BOUNDARY" in message
