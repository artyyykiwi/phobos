"""Right and wrong code for the type checkers.

`test_typing.py` runs mypy and pyright on this file. They must complain
about each line that ends with `# wrong`, and about nothing else.
"""

from collections.abc import AsyncGenerator
import contextlib
from typing import Annotated, assert_type, override

from phobos import events
from phobos import listeners
from phobos import models
from phobos import options
from phobos import shared


class Database:
    """A shared value."""

    coins = 5


class Roll:
    """Options as class attributes."""

    sides = options.integer("How many sides", default=6, min_value=2)
    bonus = options.integer("What to add", default=None)
    factor = options.number("A factor")
    name = options.string("A name", max_length=20)
    note = options.string("A note", default=None)
    loud = options.boolean("Whether to shout", default=False)
    member = options.user("Who")
    channel = options.channel("Where")
    role = options.role("Which", default=None)
    file = options.attachment("What", default=None)

    def run(self) -> None:
        """Uses the values."""
        assert_type(self.sides, int)
        assert_type(self.bonus, int | None)
        assert_type(self.factor, float)
        assert_type(self.name, str)
        assert_type(self.note, str | None)
        assert_type(self.loud, bool)
        assert_type(self.member, options.UserId)
        assert_type(self.channel, options.ChannelId)
        assert_type(self.role, options.RoleId | None)
        assert_type(self.file, models.Attachment | None)
        self.sides.upper()  # wrong


assert_type(Roll.sides, options.Option[int])
options.integer("How many sides", min_valeu=2)  # wrong
options.integer("How many sides", default="6")  # wrong
options.string("A name", choices=[1, 2])  # wrong

dispatcher = listeners.Dispatcher()


@dispatcher.listen(events.MessageCreate)
async def by_type(event: events.MessageCreate) -> None:
    """The right event."""
    text = event.contnt  # wrong
    del text


@dispatcher.listen(events.MessageCreate)
async def wider(event: events.MessageEvent) -> None:
    """A group receives every event below it."""


@dispatcher.listen(events.MessageCreate)  # wrong
async def other_event(event: events.MessageDelete) -> None:
    """The decorator and the function name different events."""


@dispatcher.listen
async def by_annotation(
    event: events.MessageCreate,
    database: shared.Shared[Database],
    sides: Annotated[int, options.integer("How many sides")] = 6,
) -> None:
    """A shared value is an ordinary object."""
    assert_type(database, Database)
    assert_type(database.coins, int)
    assert_type(sides, int)


@dispatcher.listen  # wrong
async def no_event(event: int) -> None:
    """The annotation is no event."""


@dispatcher.listen(events.MessageCreate)  # wrong
def not_async(event: events.MessageCreate) -> None:
    """This has no `async`."""


class Greeter(listeners.Listener):
    """Marked methods."""

    @listeners.listen(events.MessageCreate)
    async def greet(self, event: events.MessageCreate) -> None:
        """The right event."""

    @listeners.listen
    async def count(
        self, event: events.MessageCreate, database: shared.Shared[Database]
    ) -> None:
        """The annotation decides."""

    @listeners.listen(events.MessageCreate)  # wrong
    async def other(self, event: events.MessageDelete) -> None:
        """The decorator and the method name different events."""


class Louder(Greeter):
    """Replaces one handler."""

    @override
    async def greet(self, event: events.MessageCreate) -> None:
        """The same parameters."""


@listeners.listen(events.MessageCreate)  # wrong
async def free(event: events.MessageCreate) -> None:
    """The marker is only for methods."""


class OnMessage(listeners.EventHandler[events.MessageCreate]):
    """One class for one event."""

    event_type = events.MessageCreate

    @override
    async def handle(self, event: events.MessageCreate) -> None:
        """The right event."""


class OnOther(listeners.EventHandler[events.MessageCreate]):
    """The two event types differ."""

    event_type = events.MessageDelete  # wrong

    @override
    async def handle(self, event: events.MessageCreate) -> None:
        """The right event."""


async def use(event: events.MessageCreate, database: Database) -> None:
    """Calls everything the way a user does."""
    await by_type(event)
    await by_annotation(event, database)
    await Louder().greet(event)
    await Louder().count(event, database=database)
    await Louder().greet(database)  # wrong

    answer = await dispatcher.wait_for(
        events.MessageCreate, lambda event: event.content == "yes", seconds=30
    )
    assert_type(answer, events.MessageCreate)
    with dispatcher.stream(events.MessageEvent) as messages:
        async for message in messages:
            assert_type(message, events.MessageEvent)
    async for message in dispatcher.stream(events.MessageEvent):  # wrong
        del message

    dispatcher.subscribe(events.MessageCreate, Louder().count)
    dispatcher.subscribe(events.MessageDelete, by_type)  # wrong
    dispatcher.add_listener(OnMessage())
    dispatcher.add_listener(Greeter)  # wrong


@contextlib.asynccontextmanager
async def open_database() -> AsyncGenerator[Database]:
    """Opens a new one for each call."""
    yield Database()


dispatcher.shared.put(Database, Database())
dispatcher.shared.put_opener(Database, open_database)
dispatcher.shared.put_opener(Database, Database)  # wrong
