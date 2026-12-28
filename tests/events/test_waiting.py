"""Somebody waits for one event, or for many, and says which."""

import asyncio
from collections.abc import Awaitable, Callable
import inspect

import pytest

import fake_discord
from phobos import events
from phobos import listeners
from phobos import models

ADA = models.User(id=models.Snowflake(1), username="ada")
THUMB = models.PartialEmoji(name="👍")


@pytest.fixture
def dispatcher() -> listeners.Dispatcher:
    return listeners.Dispatcher()


def message(content: str, *, author: int = 1, channel: int = 5):
    return events.decode(
        "MESSAGE_CREATE",
        b'{"id": "9", "channel_id": "%d", "content": "%s",'
        b' "author": {"id": "%d", "username": "somebody"}}'
        % (channel, content.encode(), author),
    )


async def wait(
    dispatcher: listeners.Dispatcher,
    waiting: Awaitable[events.Event],
    *seen: events.Event,
) -> events.Event:
    """Starts to wait, and then lets some events come."""
    job = asyncio.ensure_future(waiting)
    await fake_discord.until(lambda: dispatcher.handlers or job.done())
    for event in seen:
        dispatcher.dispatch(event)
    async with asyncio.timeout(5):
        return await job


async def test_fields_say_which_event_is_the_right_one(dispatcher) -> None:
    found = await wait(
        dispatcher,
        dispatcher.wait_for(
            events.MessageCreate, seconds=5, author=ADA, channel_id=5
        ),
        message("from somebody else", author=2),
        message("somewhere else", channel=6),
        message("yes"),
    )

    assert found.content == "yes"
    assert dispatcher.handlers == ()


async def test_a_check_and_fields_both_count(dispatcher) -> None:
    found = await wait(
        dispatcher,
        dispatcher.wait_for(
            events.MessageCreate,
            lambda event: event.content.isdigit(),
            seconds=5,
            author=1,
        ),
        message("abc"),
        message("5", author=2),
        message("7"),
    )

    assert found.content == "7"


async def test_the_check_only_sees_events_that_fit(dispatcher) -> None:
    seen = []
    found = await wait(
        dispatcher,
        dispatcher.wait_for(
            events.MessageCreate,
            lambda event: seen.append(event.author.id) or True,
            seconds=5,
            author=1,
        ),
        message("abc", author=2),
        message("yes"),
    )

    assert found.content == "yes"
    assert seen == [1]


async def test_the_check_is_not_asked_again_after_its_yes(dispatcher) -> None:
    """Several events can come before the waiting code goes on."""
    winners = []

    def is_third(event: events.MessageCreate) -> bool:
        winners.append(event.content)
        return len(winners) == 3

    found = await wait(
        dispatcher,
        dispatcher.wait_for(events.MessageCreate, is_third, seconds=5),
        *(message(text) for text in "abcdef"),
    )

    assert found.content == "c"
    assert winners == ["a", "b", "c"]


async def test_the_check_is_not_asked_again_after_its_error(
    dispatcher,
) -> None:
    asked = []

    def fails(event: events.MessageCreate) -> bool:
        asked.append(event.content)
        raise LookupError

    with pytest.raises(LookupError):
        await wait(
            dispatcher,
            dispatcher.wait_for(events.MessageCreate, fails, seconds=5),
            *(message(text) for text in "abc"),
        )

    assert asked == ["a"]


async def test_a_member_and_a_text_say_which_event(dispatcher) -> None:
    member = models.Member(user=ADA)
    thumb = events.decode(
        "MESSAGE_REACTION_ADD",
        b'{"user_id": "1", "channel_id": "5", "message_id": "9",'
        b' "emoji": {"id": null, "name": "\xf0\x9f\x91\x8d"}}',
    )

    for fields in ({"emoji": "👍"}, {"user_id": member}, {"emoji": THUMB}):
        found = await wait(
            dispatcher,
            dispatcher.wait_for(
                events.MessageReactionAdd, seconds=5, **fields
            ),
            thumb,
        )
        assert found is thumb
    found = await wait(
        dispatcher,
        dispatcher.wait_for(events.MessageCreate, seconds=5, author=member),
        message("no", author=2),
        message("yes"),
    )
    assert found.content == "yes"


async def test_a_stream_leaves_out_what_does_not_fit(dispatcher) -> None:
    with dispatcher.stream(
        events.MessageCreate, lambda event: event.content != "b", author=ADA
    ) as messages:
        for content, author in (("a", 1), ("b", 1), ("c", 2), ("d", 1)):
            dispatcher.dispatch(message(content, author=author))
        first, second = await anext(messages), await anext(messages)

    assert [first.content, second.content] == ["a", "d"]


async def test_in_a_group_some_events_lack_the_field(dispatcher) -> None:
    ban = events.decode(
        "GUILD_BAN_ADD", b'{"guild_id": "1", "user": {"id": "1"}}'
    )

    found = await wait(
        dispatcher,
        dispatcher.wait_for(events.Event, seconds=5, author=ADA),
        ban,
        message("yes"),
    )

    assert found.content == "yes"


async def test_events_of_your_own_can_be_chosen(dispatcher) -> None:
    class GameEvent(events.Event):
        """A group."""

    class LevelUp(models.Model, GameEvent, frozen=True):
        level: int

    found = await wait(
        dispatcher,
        dispatcher.wait_for(GameEvent, seconds=5, level=7),
        LevelUp(6),
        LevelUp(7),
    )

    assert found == LevelUp(7)


async def in_wait(dispatcher, event_type, check=None, **fields) -> None:
    await dispatcher.wait_for(event_type, check, seconds=5, **fields)


async def in_stream(dispatcher, event_type, check=None, **fields) -> None:
    with dispatcher.stream(event_type, check, **fields):
        pass


EVERY_WAY = pytest.mark.parametrize("way", [in_wait, in_stream])


@EVERY_WAY
async def test_a_wrong_field_raises_at_once(dispatcher, way) -> None:
    with pytest.raises(ValueError) as caught:
        await way(dispatcher, events.MessageCreate, chanel_id=5)

    assert str(caught.value) == (
        "MessageCreate has no field 'chanel_id'. Did you mean channel_id?"
    )
    assert dispatcher.handlers == ()


@EVERY_WAY
@pytest.mark.parametrize(
    ("event_type", "fields", "text"),
    [
        (
            events.MessageCreate,
            {"author": "5"},
            "author is a person, but this is a text. Give the object, or its "
            "ID as a number, such as int(...).",
        ),
        (
            events.MessageCreate,
            {"channel_id": 5, "content": lambda text: True},
            "content needs a value, but this is a function. Write "
            "check=lambda event: ... instead.",
        ),
        (
            events.MessageCreate,
            {"mentions": ADA},
            "mentions is a list, but this is a person. To look into the "
            "list, write check=lambda event: ... with `in`.",
        ),
        (
            events.MessageReactionAdd,
            {"emoji": ":thumbsup:"},
            "emoji is an emoji, but this text is none. Write the emoji "
            "itself, such as 👍, or <:name:id> for one that somebody "
            "uploaded.",
        ),
        # No event in this group has another kind of field.
        (
            events.MessageEvent,
            {"channel_id": "5"},
            "channel_id is an ID, but this is a text. Give the object, or "
            "its ID as a number, such as int(...).",
        ),
    ],
)
async def test_what_can_never_come_raises_at_once(
    dispatcher, way, event_type, fields, text
) -> None:
    with pytest.raises(ValueError) as caught:
        await way(dispatcher, event_type, **fields)

    assert str(caught.value) == text
    assert dispatcher.handlers == ()


async def test_in_a_group_only_some_events_can_fit(dispatcher) -> None:
    class PlaceEvent(events.Event):
        """A group."""

    class Entered(models.Model, PlaceEvent, frozen=True, kw_only=True):
        place: models.Snowflake

    class Wrote(models.Model, PlaceEvent, frozen=True, kw_only=True):
        place: str

    found = await wait(
        dispatcher,
        dispatcher.wait_for(PlaceEvent, seconds=5, place="moon"),
        Entered(place=models.Snowflake(5)),
        Wrote(place="sun"),
        Wrote(place="moon"),
    )

    assert found == Wrote(place="moon")


@EVERY_WAY
@pytest.mark.parametrize("name", ["respond", "_client", "nothing"])
async def test_a_group_has_no_such_field_either(dispatcher, way, name) -> None:
    with pytest.raises(ValueError, match=f"has no field '{name}'"):
        await way(dispatcher, events.MessageEvent, **{name: 1})


@EVERY_WAY
@pytest.mark.parametrize(
    ("check", "text"),
    [("async", "it has async or yield"), ("many", "cannot choose"), (5, "5")],
)
async def test_a_check_that_cannot_answer_raises_at_once(
    dispatcher, way, check, text
) -> None:
    async def is_yes(event: events.MessageCreate) -> bool:
        return True

    def is_both(event: events.MessageCreate, other: object) -> bool:
        return True

    checks: dict[object, Callable[..., object]] = {
        "async": is_yes,
        "many": is_both,
    }
    with pytest.raises(ValueError, match=text):
        await way(dispatcher, events.MessageCreate, checks.get(check, check))
    assert dispatcher.handlers == ()


async def test_an_error_in_a_check_comes_out_of_the_loop(
    dispatcher, caplog
) -> None:
    with dispatcher.stream(
        events.MessageCreate, lambda event: 1 / len(event.content)
    ) as messages:
        dispatcher.dispatch(message(""))
        dispatcher.dispatch(message("yes"))
        with pytest.raises(ZeroDivisionError):
            await anext(messages)
        assert (await anext(messages)).content == "yes"

    assert caplog.records == []


def test_only_one_field_needs_a_check_instead() -> None:
    names = set(inspect.signature(listeners.Dispatcher.wait_for).parameters)
    taken = {
        (kind, name)
        for kind in (*events.KINDS.values(), *events.WEBHOOK_KINDS.values())
        for name in names & set(kind.__struct_fields__)
    }

    # Then Python itself says that it got two values for `event_type`.
    assert taken == {
        (events.AutoModerationRuleCreate, "event_type"),
        (events.AutoModerationRuleUpdate, "event_type"),
        (events.AutoModerationRuleDelete, "event_type"),
    }
