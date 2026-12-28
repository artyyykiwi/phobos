"""A text, an embed or a message with more parts is one message."""

import re

import msgspec
import pytest

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.layouts import payloads

CARD = layouts.Embed("Curiosity")
OTHER_CARD = layouts.Embed("Opportunity")
FILE = layouts.File("map.png", b"1")
POLL = layouts.Poll("Where?", ["Jezero", "Gale"])


def button(custom_id: str) -> models.Button:
    return models.Button(custom_id=custom_id, label=custom_id)


def menu(custom_id: str) -> models.UserSelect:
    return models.UserSelect(custom_id=custom_id)


def refuse(*arguments, **parts) -> str:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.join(*arguments, **parts)
    (problem,) = caught.value.problems
    return problem


def test_everything_becomes_one_message() -> None:
    whole = layouts.Message("Hi")

    assert layouts.join("Hi") == whole
    assert layouts.join(CARD) == layouts.Message(embeds=[CARD])
    # Without a part, nothing changes.
    assert layouts.join(whole) is whole


def test_every_part_has_its_name() -> None:
    mentions = layouts.Mentions(users=False)
    row = layouts.row(button("yes"))

    assert layouts.join(
        "Hi",
        embeds=[CARD],
        files=[FILE],
        components=[row],
        poll=POLL,
        mentions=mentions,
        silent=True,
        previews=False,
    ) == layouts.Message(
        "Hi",
        embeds=(CARD,),
        files=(FILE,),
        components=(row,),
        poll=POLL,
        mentions=mentions,
        silent=True,
        previews=False,
    )


def test_every_part_is_a_field_of_a_message() -> None:
    # `content` stands in front, and `layouts.layout` makes a layout.
    fields = set(layouts.Message.__struct_fields__)

    assert fields - {"content", "layout"} == set(
        models.MessageParts.__optional_keys__
    )


def test_lists_are_added_behind_those_of_the_message() -> None:
    whole = layouts.Message(
        "Hi", embeds=[CARD], files=[FILE], components=[button("a")]
    )
    joined = layouts.join(
        whole, embeds=[OTHER_CARD], files=(FILE,), components=[button("b")]
    )

    assert joined.embeds == (CARD, OTHER_CARD)
    assert joined.files == (FILE, FILE)
    # The message has its row already, so the new button gets another.
    assert joined.components == (
        layouts.row(button("a")),
        layouts.row(button("b")),
    )
    assert joined.content == "Hi"
    assert whole.embeds == [CARD]
    assert layouts.join(CARD, embeds=[OTHER_CARD]).embeds == (
        CARD,
        OTHER_CARD,
    )


@pytest.mark.parametrize(
    ("word", "value"),
    [
        ("poll", POLL),
        ("mentions", layouts.Mentions(everyone=True)),
        ("silent", True),
        ("previews", False),
    ],
)
def test_what_is_there_only_once_cannot_come_twice(word, value) -> None:
    whole = layouts.Message("Hi", **{word: value})

    assert layouts.join("Hi", **{word: value}) == whole
    assert layouts.join(whole, embeds=[CARD]) == msgspec.structs.replace(
        whole, embeds=(CARD,)
    )
    assert refuse(whole, **{word: value}) == (
        f"{word}: the message has it already, so give it only once"
    )


def test_both_words_that_come_twice_are_named() -> None:
    whole = layouts.Message("Hi", silent=True, poll=POLL)

    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.join(whole, silent=False, poll=POLL)
    assert len(caught.value.problems) == 2


def test_no_poll_is_no_part() -> None:
    whole = layouts.Message("Hi", poll=POLL)

    assert layouts.join("Hi", poll=None) == layouts.Message("Hi")
    assert layouts.join(whole, poll=None, previews=None) == whole


@pytest.mark.parametrize(
    ("word", "meant"),
    [
        ("embed", "embeds"),
        ("file", "files"),
        ("component", "components"),
        ("sillent", "silent"),
        ("mention", "mentions"),
    ],
)
def test_a_wrong_name_shows_the_right_one(word: str, meant: str) -> None:
    with pytest.raises(ValueError, match=re.escape(f"no argument {word!r}")):
        layouts.join("Hi", **{word: [CARD]})
    with pytest.raises(ValueError, match=f"Did you mean {meant}\\?"):
        layouts.join("Hi", **{word: [CARD]})


def test_a_strange_name_shows_all_of_them() -> None:
    with pytest.raises(ValueError, match="no argument 'xyz'") as caught:
        layouts.join("Hi", xyz=1)

    for word in ("embeds", "files", "components", "poll", "mentions"):
        assert word in str(caught.value)
    assert "Did you mean" not in str(caught.value)
    # The first argument has a name in the code, and it is no part.
    with pytest.raises(ValueError, match="no argument 'message'"):
        layouts.join("Hi", message=1)


@pytest.mark.parametrize("word", ["embeds", "files", "components"])
def test_a_list_needs_its_brackets(word: str) -> None:
    for alone in (CARD, FILE, button("a"), "text", b"bytes", {"title": "x"}):
        assert refuse("Hi", **{word: alone}) == (
            f"{word}: it has to be a list, so write {word}=[...]"
        )


@pytest.mark.parametrize(
    "wrong", [None, 5, ["Hi"], b"Hi", FILE, POLL, button("a")]
)
def test_all_else_is_no_message(wrong) -> None:
    problem = refuse(wrong)

    assert type(wrong).__name__ in problem
    assert "layouts.Embed" in problem
    assert "layouts.Message" in problem


@pytest.mark.parametrize(
    "received",
    [
        models.Embed(title="private"),
        models.Message(
            id=models.Snowflake(1),
            channel_id=models.Snowflake(2),
            author=models.User(id=models.Snowflake(3), username="ada"),
            content="private",
        ),
    ],
)
def test_what_came_from_discord_cannot_go_back(received) -> None:
    problem = refuse(received)

    assert "came from Discord" in problem
    assert "private" not in problem


# Buttons and menus without a row.


def count_rows(*parts: models.Component) -> list[int]:
    message = layouts.Message("x", components=parts)
    layouts.check(message)
    sizes = []
    for row in message.components:
        assert isinstance(row, models.ActionRow)
        sizes.append(len(row.components))
    return sizes


def buttons(count: int, first: int = 0) -> list[models.Button]:
    return [button(str(number)) for number in range(first, first + count)]


@pytest.mark.parametrize(
    ("count", "sizes"),
    [(1, [1]), (5, [5]), (6, [5, 1]), (12, [5, 5, 2]), (25, [5] * 5)],
)
def test_buttons_share_rows_of_five(count: int, sizes: list[int]) -> None:
    assert count_rows(*buttons(count)) == sizes


def test_a_menu_has_a_row_of_its_own() -> None:
    assert count_rows(menu("a"), menu("b")) == [1, 1]
    assert count_rows(*buttons(2), menu("a"), *buttons(3, 2)) == [2, 1, 3]


def test_a_row_that_somebody_made_stays() -> None:
    row = layouts.row(*buttons(2))
    message = layouts.Message("x", components=[row, button("9")])

    assert message.components == (row, layouts.row(button("9")))
    assert message.components[0] is row
    assert count_rows(*buttons(1, 7), row, *buttons(1, 8)) == [1, 2, 1]


def test_only_buttons_and_menus_move_into_rows() -> None:
    rows = [layouts.row(button("a"))]

    # What needs no change stays the same object.
    assert layouts.Message("x", components=rows).components is rows
    assert layouts.Message("x").components == ()


def test_a_copy_of_a_message_gets_its_rows_too() -> None:
    message = models.replace(
        layouts.Message("x"), components=[button("a"), button("b")]
    )

    assert message.components == (layouts.row(button("a"), button("b")),)


def test_the_limit_counts_the_rows_that_come_out() -> None:
    message = layouts.Message("x", components=buttons(26))

    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    assert caught.value.problems == ("rows: 6, the limit is 5",)


def test_a_layout_still_needs_its_rows() -> None:
    # Below a layout, Phobos cannot know what belongs together.
    with pytest.raises(errors.InvalidMessageError, match=r"layouts\.row"):
        layouts.check(layouts.layout("Hi", button("a")))


# Sound and previews.


def write(message: layouts.Message) -> dict:
    layouts.check(message)
    payload = payloads.MessagePayload.new(message)
    return msgspec.json.decode(models.encode(payload))


def write_edit(message: layouts.Message) -> dict:
    layouts.check(message, edits="message")
    payload = payloads.MessagePayload.edit(message)
    return msgspec.json.decode(models.encode(payload))


def test_a_new_message_can_be_silent_and_without_previews() -> None:
    # The numbers are from Discord's page about messages.
    assert write(layouts.Message("x", silent=True))["flags"] == 1 << 12
    assert write(layouts.Message("x", previews=False))["flags"] == 1 << 2
    both = layouts.Message("x", silent=True, previews=False)
    assert write(both)["flags"] == 1 << 12 | 1 << 2
    quiet = layouts.join(layouts.layout("x"), silent=True)
    assert write(quiet)["flags"] == 1 << 15 | 1 << 12
    assert "flags" not in write(layouts.Message("x"))
    assert "flags" not in write(layouts.Message("x", previews=True))


def test_an_edit_can_hide_and_show_previews() -> None:
    assert write_edit(layouts.Message("x", previews=False))["flags"] == 4
    # 0 takes the flag away. Without any flags, the old ones stay.
    assert write_edit(layouts.Message("x", previews=True))["flags"] == 0
    assert "flags" not in write_edit(layouts.Message("x"))
    layout = layouts.join(layouts.layout("x"), previews=False)
    assert write_edit(layout)["flags"] == 1 << 15 | 4


def test_an_edit_refuses_what_it_cannot_do() -> None:
    silent = layouts.Message("x", silent=True)
    poll = layouts.Message("x", poll=POLL)

    for edits in ("message", "answer"):
        with pytest.raises(errors.InvalidMessageError, match="silent: only"):
            layouts.check(silent, edits=edits)
    with pytest.raises(errors.InvalidMessageError, match="poll: an old"):
        layouts.check(poll, edits="message")
    # The bot may be thinking there, and then Discord takes a poll.
    layouts.check(poll, edits="answer")
    layouts.check(silent)


def test_previews_hide_embeds_too() -> None:
    hidden = layouts.Message("x", embeds=[CARD], previews=False)

    with pytest.raises(errors.InvalidMessageError, match="hides every embed"):
        layouts.check(hidden)
    layouts.check(layouts.Message("x", embeds=[CARD], previews=True))
