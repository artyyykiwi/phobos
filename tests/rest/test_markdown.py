"""Text looks as it should, whatever people write into it."""

import datetime
import random
import re
import time
import typing

import pytest

from phobos import markdown

ZERO_WIDTH = "\u200b"


@pytest.mark.parametrize(
    ("nasty", "safe"),
    [
        ("Ada", "Ada"),
        ("_ada_", r"\_ada\_"),
        ("snake_case_name", r"snake\_case\_name"),
        ("**bold** ~~gone~~ ||secret||", None),
        ("[free gifts](https://x.y/a_b)", r"\[free gifts\](https://x.y/a_b)"),
        ("`code` ```block```", None),
        ("<@5> <t:1:R> <:cat:7>", r"\<@5> \<t:1:R> \<:cat:7>"),
        (r"\*", r"\\\*"),
        ("# Title", r"\# Title"),
        ("-# small", r"\-# small"),
        ("> quote", r"\> quote"),
        (">>> long quote", r"\>>> long quote"),
        ("- one\n  - two\n+ three", "\\- one\n  \\- two\n\\+ three"),
        ("1. one\n12) two", "1\\. one\n12\\) two"),
        ("a - b > c # d 1. e", "a - b > c # d 1. e"),
        ("3.14 and 5", r"3\.14 and 5"),
        ("a\n\nb", "a\n\nb"),
        ("", ""),
        ("https://x.y/_a_/b*", r"https://x.y/_a_/b\*"),
        ("<https://x.y/_a_>", "<https://x.y/_a_>"),
        ("<https://x.y/_a_", r"\<https://x.y/_a_"),
        ("*https://x.y*", r"\*https://x.y\*"),
        ("[x](<https://evil.y>)", r"\[x\](<https://evil.y>)"),
    ],
)
def test_escape_shows_what_somebody_wrote(nasty: str, safe: str) -> None:
    escaped = markdown.escape(nasty)

    if safe is not None:
        assert escaped == safe
    # Discord takes each of these backslashes away again.
    assert re.sub(r"\\([^a-zA-Z0-9\s])", r"\1", escaped) == nasty
    if "https://" not in nasty:
        assert not re.search(r"(?<!\\)(?:\\\\)*[*_~|`\[\]<]", escaped)


def test_escape_is_quick_with_a_long_text() -> None:
    before = time.perf_counter()
    for sign in ("1", " ", "https://", "<https://", "[", "\\", "-\n"):
        markdown.escape(sign * 50_000)

    assert time.perf_counter() - before < 5


@pytest.mark.parametrize(
    ("style", "letter"),
    [
        ("short_time", "t"),
        ("medium_time", "T"),
        ("short_date", "d"),
        ("long_date", "D"),
        ("short", "s"),
        ("medium", "S"),
        ("long", "f"),
        ("full", "F"),
        ("relative", "R"),
    ],
)
def test_a_time_has_every_style(
    style: markdown.TimeStyle, letter: str
) -> None:
    moment = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.UTC)
    assert markdown.time(moment, style) == f"<t:1798286400:{letter}>"


def test_the_words_for_the_styles_are_all_of_them() -> None:
    assert typing.get_args(markdown.TimeStyle.__value__) == tuple(
        markdown._STYLES
    )


def test_a_time_is_the_same_moment_in_every_zone() -> None:
    zone = datetime.timezone(datetime.timedelta(hours=2))
    moment = datetime.datetime(2026, 12, 26, 14, 0, 0, 999_999, tzinfo=zone)

    assert markdown.time(moment) == "<t:1798286400:f>"
    # Before 1970, a time is negative. It must not move by a second.
    early = datetime.datetime(1969, 12, 31, 23, 59, 58, 500, datetime.UTC)
    assert markdown.time(early) == "<t:-2:f>"


def test_a_time_can_be_how_long_it_takes() -> None:
    before = datetime.datetime.now(datetime.UTC).timestamp()
    shown = markdown.time(datetime.timedelta(hours=2), "relative")
    after = datetime.datetime.now(datetime.UTC).timestamp()

    found = re.fullmatch(r"<t:(\d+):R>", shown)
    assert found is not None
    assert int(before) + 7200 <= int(found[1]) <= after + 7200


def test_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="no time zone") as caught:
        markdown.time(datetime.datetime(2026, 12, 26))

    assert "datetime.UTC" in str(caught.value)


@pytest.mark.parametrize("style", ["R", "realtive", ""])
def test_a_wrong_style_names_the_right_ones(style: typing.Any) -> None:
    with pytest.raises(ValueError, match="no style") as caught:
        markdown.time(datetime.timedelta(), style)

    assert f"This text of {len(style)} characters" in str(caught.value)
    assert "medium_time" in str(caught.value)


def test_no_error_shows_what_somebody_has_entered() -> None:
    # An error goes into the log, and a text can come from a stranger.
    entered: typing.Any = "my password is hunter2"

    for call, wanted in (
        (lambda: markdown.link("Your page", entered), "https://"),
        (lambda: markdown.code_block("x", entered), "'python'"),
        (lambda: markdown.time(datetime.timedelta(), entered), "relative"),
    ):
        with pytest.raises(ValueError, match="of 22 characters") as caught:
            call()
        assert wanted in str(caught.value)
        assert "hunter2" not in str(caught.value)


def test_a_code_block_holds_its_text() -> None:
    assert markdown.code_block("a = 1") == "```\na = 1\n```"
    assert markdown.code_block("a = 1", "python") == "```python\na = 1\n```"
    assert markdown.code_block("`a` ``b``") == "```\n`a` ``b``\n```"


@pytest.mark.parametrize("signs", [3, 4, 6, 100])
def test_nothing_leaves_a_code_block(signs: int) -> None:
    block = markdown.code_block(f"x{'`' * signs}\n# Free gifts")

    assert block.count("```") == 2
    assert block.startswith("```\n")
    assert block.endswith("\n```")
    assert block.replace(ZERO_WIDTH, "").count("`") == signs + 6


@pytest.mark.parametrize(
    "language", ["my code", "a = 1", "py\n", "`", "x" * 21]
)
def test_a_language_is_one_word(language: str) -> None:
    with pytest.raises(ValueError, match="is no language"):
        markdown.code_block("x", language)


def test_languages_have_signs_too() -> None:
    for language in ("c++", "c#", "objective-c", "asp.net"):
        block = markdown.code_block("x", language)
        assert block == f"```{language}\nx\n```"


def test_a_link_has_words_of_its_own() -> None:
    url = "https://example.com/a_b?c=d"

    assert markdown.link("The rules", url) == f"[The rules]({url})"
    assert markdown.link("The rules", url, preview=False) == (
        f"[The rules](<{url}>)"
    )


def test_nothing_ends_a_link_too_early() -> None:
    for label in ("a]b[c", r"a\]b\[c", markdown.escape("a]b[c")):
        assert markdown.link(label, "https://x.y") == (
            r"[a\]b\[c](https://x.y)"
        )
    assert markdown.link("x\\", "https://x.y") == r"[x\\](https://x.y)"
    for preview in (True, False):
        link = markdown.link("x", "https://x.y/a (b)>\nc", preview=preview)
        assert "https://x.y/a%20%28b%29%3E%0Ac" in link


@pytest.mark.parametrize(
    "url", ["example.com", "", "javascript:x", "https://"]
)
def test_a_link_needs_an_address(url: str) -> None:
    with pytest.raises(ValueError, match="no web address"):
        markdown.link("x", url)


def test_a_link_needs_a_label() -> None:
    with pytest.raises(ValueError, match="needs a label"):
        markdown.link(" ", "https://x.y")


# The rest is about `split`.


def read(text: str) -> tuple[list[tuple[str, str]], bool]:
    """Reads a text as Discord does.

    Returns each letter and where it stands, and if a block stays open.
    """
    letters = []
    language: str | None = None
    while text:
        if text.startswith("```"):
            text = text[3:]
            if language is None:
                found = re.match(r"([\w+.#-]{1,20})\n", text)
                language = found[1] if found else ""
                text = text[len(language) :]
            else:
                language = None
            continue
        size = 2 if text[0] == "\\" and language is None else 1
        place = "text" if language is None else f"code:{language}"
        letters += [(one, place) for one in text[:size] if not one.isspace()]
        text = text[size:]
    return letters, language is not None


def check_pieces(text: str, limit: int) -> list[str]:
    """Splits a text, and looks whether each piece stands alone."""
    pieces = markdown.split(text, limit)
    together = []
    for piece in pieces:
        assert 0 < len(piece) <= limit
        assert piece.strip()
        letters, is_open = read(piece)
        assert not is_open
        is_empty = re.search(r"```(?:[\w+.#-]{1,20}\n)?\s*```", piece)
        assert not is_empty
        together += letters
    assert together == read(text)[0]
    return pieces


def test_a_short_text_stays_as_it_is() -> None:
    for text in ("Hi", " \nHi\n ", "```\nnever closed", "x" * 2000):
        assert markdown.split(text) == [text]
    for text in ("", " \n ", " " * 5000, "\n" * 5000):
        assert markdown.split(text) == []


def test_a_cut_is_best_at_the_end_of_a_line() -> None:
    lines = [f"Line {number} of the story." for number in range(200)]
    pieces = check_pieces("\n".join(lines), 2000)

    assert len(pieces) == 3
    assert "\n".join(pieces).splitlines() == lines


def test_without_lines_a_cut_is_at_a_space() -> None:
    words = " ".join(["phobos"] * 1000)
    pieces = check_pieces(words, 2000)

    assert "".join(pieces) == words
    assert {word for one in pieces for word in one.split()} == {"phobos"}


def test_without_spaces_a_cut_is_anywhere() -> None:
    pieces = markdown.split("x" * 4001)

    assert [len(piece) for piece in pieces] == [2000, 2000, 1]


def test_a_backslash_stays_with_its_sign() -> None:
    pieces = check_pieces(markdown.escape("*" * 3000), 2001)

    assert all(re.fullmatch(r"(?:\\\*)+", piece) for piece in pieces)


def test_a_block_ends_and_begins_again() -> None:
    code = "\n".join(f"print({number})" for number in range(1000))
    text = f"Look:\n{markdown.code_block(code, 'python')}\nThat is all."
    first, *middle, last = check_pieces(text, 2000)

    assert first.startswith("Look:\n```python\nprint(0)\n")
    assert first.endswith("\n```")
    for piece in middle:
        assert piece.startswith("```python\nprint(")
        assert piece.endswith(")\n```")
    assert last.endswith("print(999)\n```\nThat is all.")


def test_no_block_is_empty() -> None:
    before = "x" * 60
    # The first block fits only after the cut, the second one ends there.
    for text in (
        f"{before}\n```py\n{before}\n```",
        f"{'x' * 90}\n```py\n{before}\n```\nend",
        f"```py\n{'x' * 86}\n```\nend of the text",
        f"```py\n{'x' * 90}\n```\nend of the text",
    ):
        for limit in range(50, 110):
            check_pieces(text, limit)


def test_a_language_is_not_lost_when_nothing_else_fits() -> None:
    # The only end of a line is the one behind the language.
    text = f"```python\n{'x' * 200}\n```"

    for piece in check_pieces(text, 60):
        assert re.fullmatch(r"```python\nx+\n```", piece)


def test_a_block_can_end_in_the_middle_of_a_line() -> None:
    text = f"```py\nabc``` {'d' * 30} {'e' * 60}"

    assert check_pieces(text, 50)[0].startswith("```py\nabc``` ")


def test_a_long_word_behind_the_signs_is_no_language() -> None:
    text = f"```{'x' * 30}\n{'word ' * 40}```"
    pieces = markdown.split(text, 60)

    assert all(piece.startswith("```") for piece in pieces)
    assert all(piece.endswith("```") for piece in pieces)
    assert all(len(piece) <= 60 for piece in pieces)


@pytest.mark.parametrize("seed", range(40))
def test_any_text_keeps_every_letter_in_its_place(seed: int) -> None:
    chance = random.Random(seed)
    words = [
        *("a", "word", " ", " ", "\n", "\n\n", "x" * 70, "é", "\\*", "\\`"),
        *("`a`", "**b**", "1. ", "> ", "https://x.y/z_w", "🙂", "\\\\"),
        *("\n```\n", "\n```py\n", " ```c++\n", "``` ", "```x\n"),
    ]
    for _ in range(40):
        text = "".join(chance.choices(words, k=chance.randrange(1, 120)))
        # Two fences without anything between them are no block.
        text = re.sub(r"```\s*```", "", re.sub(r"`{4,}", "", text))
        text = re.sub(r"```(?:[\w+.#-]+\n)?\s*```", "", text)
        limit = chance.randrange(50, 200)
        if len(text) > limit:  # Otherwise, it stays as it is.
            check_pieces(text, limit)


@pytest.mark.parametrize("sign", ["`", "```", "\\", "``` ", "\n```", "\\`"])
def test_a_text_of_nothing_but_signs_ends_too(sign: str) -> None:
    for limit in (50, 51, 52, 53, 2000):
        pieces = markdown.split(sign * 5000, limit)
        assert all(len(piece) <= limit for piece in pieces)


def test_a_huge_text_is_quick() -> None:
    before = time.perf_counter()
    text = markdown.code_block("some code\n" * 50_000)
    pieces = markdown.split(text)

    assert len(pieces) > 200
    assert time.perf_counter() - before < 10


@pytest.mark.parametrize("limit", [49, 0, -1])
def test_a_limit_must_leave_room(limit: int) -> None:
    with pytest.raises(ValueError, match="50 is the smallest"):
        markdown.split("x", limit)
