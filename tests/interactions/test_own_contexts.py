"""A context of your own can have any attribute of its own."""

import json
from typing import Any, override

import pytest

from phobos import chat
from phobos import commands
from phobos import events
from phobos import interactions
from phobos import models
from phobos import permissions
from phobos import testing


def meet(rest, person, kind: type[chat.ChatContext]) -> chat.ChatContext:
    raw = json.dumps(person.write("!hello")).encode()
    said = events.decode("MESSAGE_CREATE", raw, client=rest)
    assert isinstance(said, events.MessageCreate)
    return kind(said, rest)


class Property(chat.ChatContext):
    """Phobos 0.0.3 knew none of these names."""

    @property
    def message(self) -> Any:
        return f"My {self.event.content}"

    @property
    def locale(self) -> Any:
        return "de"

    @property
    def bot_id(self) -> Any:
        return 42


class Method(chat.ChatContext):
    def message(self) -> str:
        return "My message"

    def locale(self) -> str:
        return "de"

    def bot_id(self) -> int:
        return 42


class Attribute(chat.ChatContext):
    message = "My message"
    locale = "de"
    bot_id = 42


class OnSelf(chat.ChatContext):
    def __init__(self, event, rest) -> None:
        super().__init__(event, rest)
        self.message: Any = "My message"
        self.locale: Any = "de"
        self.bot_id: Any = 42


def look(value: Any) -> object:
    return value() if callable(value) else value


@pytest.mark.parametrize("kind", [Property, Method, Attribute, OnSelf])
async def test_what_a_context_has_itself_wins(
    discord, rest, ada, kind
) -> None:
    seen: list[object] = []

    @commands.command()
    async def hello(context: interactions.Context) -> None:
        """Say hello."""
        mine: Any = context
        seen.extend(map(look, (mine.message, mine.locale, mine.bot_id)))
        await context.respond("Hi")

    class Reader(chat.ChatReader):
        @override
        def build_context(self, event) -> interactions.Context:
            return kind(event, rest)

    registry = commands.CommandRegistry(rest)
    registry.add(hello)
    reader = Reader(registry, rest, prefix="!")
    reader.user = models.User(id=models.Snowflake(1), username="phobos")
    raw = json.dumps(ada.write("!hello")).encode()
    said = events.decode("MESSAGE_CREATE", raw, client=rest)

    await reader.handle(said)

    assert len(seen) == 3
    assert str(seen[0]).startswith("My ")
    assert seen[1:] == ["de", 42]
    assert discord.channels[ada.channel_id][-1]["content"] == "Hi"


async def test_an_own_kind_can_have_them_too() -> None:
    class Terminal(interactions.Context):
        @override
        async def send(self, message, *, private): ...
        @override
        async def change(self, message): ...
        @override
        async def fetch_permissions(self) -> permissions.Permissions:
            return permissions.Permissions(0)

    class Mine(Terminal):
        def message(self) -> str:
            return "Hello"

        @property
        def locale(self) -> Any:
            return "de"

    user = models.User(id=models.Snowflake(7), username="ada")
    said = testing.message("Hi")

    own: Any = Mine(user=user, message=said, locale=models.Locale.FRENCH)
    plain = Terminal(user=user, message=said, locale=models.Locale.FRENCH)

    assert (own.message(), own.locale) == ("Hello", "de")
    assert (plain.message, plain.locale) == (said, models.Locale.FRENCH)
    # As before, somebody can also write to them.
    plain.message = None
    assert plain.message is None


async def test_the_reader_says_which_bot_it_is(rest, ada) -> None:
    context = meet(rest, ada, chat.ChatContext)

    # An early look must not keep the first answer for ever.
    assert context.bot_id is None
    context.meet_bot(models.Snowflake(1))
    assert context.bot_id == 1
    context.bot_id = models.Snowflake(2)
    context.meet_bot(models.Snowflake(1))
    assert context.bot_id == 2


async def test_a_context_for_tests_can_have_them_too() -> None:
    class Mine(testing.FakeContext):
        @property
        @override
        def message(self) -> Any:
            return "My message"

    seen: list[object] = []

    @commands.command()
    async def hello(context: interactions.Context) -> None:
        """Say hello."""
        seen.append(context.message)
        await context.respond("Hi")
        await context.update("Hello")

    context = Mine()

    assert await testing.say("!hello", hello, context=context) == ["Hello"]
    # This is no message with a button, so there is one answer.
    answers = await testing.run(hello, context)
    assert [answer.content for answer in answers] == ["Hello"]
    assert seen == ["My message"] * 2
