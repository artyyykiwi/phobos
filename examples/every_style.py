"""One bot with every style, so that you can choose the one you like.

There are six ways to hear an event, two ways to wait for one, and four
ways to write a command. You can mix them, because all of them do the
same in the end.

Put the token of a bot into DISCORD_TOKEN, and run this file. Then write
messages and commands in a server where the bot is.
"""

import asyncio
import logging
import os
import random
from typing import Annotated, override

from phobos import bot
from phobos import commands
from phobos import events
from phobos import interactions
from phobos import listeners

app = bot.Bot(os.environ["DISCORD_TOKEN"], prefix="!")


@app.listen(events.MessageCreate)
async def with_the_event(event: events.MessageCreate) -> None:
    """Event style 1: a decorator that names the event."""
    print("A decorator with the event heard", event.author.username)


@app.listen()
async def with_an_annotation(event: events.MessageCreate) -> None:
    """Event style 2: a decorator that reads the annotation."""
    print("A decorator with an annotation heard", event.author.username)


class Counter(listeners.Listener):
    """Event style 3: a class with marked methods, for shared state."""

    def __init__(self) -> None:
        """Starts at zero."""
        self.count = 0

    @listeners.listen()
    async def any_name(self, event: events.MessageCreate) -> None:
        """Can have any name, because of the mark above it."""
        self.count += 1
        print("A marked method heard", event.author.username)


class Named(listeners.NamedListener):
    """Event style 4: a class whose methods have the names of events."""

    async def on_message_create(self, event: events.MessageCreate) -> None:
        """Hears `MessageCreate`. A wrong name is an error."""
        print("A method with a name heard", event.author.username)


class OnMessage(listeners.EventHandler[events.MessageCreate]):
    """Event style 5: one class for one event."""

    event_type = events.MessageCreate

    @override
    async def handle(self, event: events.MessageCreate) -> None:
        print("A class for one event heard", event.author.username)


async def plain(event: events.MessageCreate) -> None:
    """Event style 6: a plain function, without a decorator."""
    print("A plain function heard", event.author.username)


app.add_listener(Counter())
app.add_listener(Named())
app.add_listener(OnMessage())
app.subscribe(events.MessageCreate, plain)


@app.command()
async def wait(context: interactions.Context) -> None:
    """Wait for your next message."""
    await context.respond("Write something!")
    try:
        event = await app.dispatcher.wait_for(
            events.MessageCreate,
            lambda event: event.author.id == context.user.id,
            seconds=60,
        )
    except TimeoutError:
        await context.respond("That took too long.")
        return
    print("wait_for heard", event.author.username)


@app.command()
async def collect(context: interactions.Context) -> None:
    """Wait for the next messages of everybody."""
    with app.dispatcher.stream(events.MessageCreate) as messages:
        await context.respond("I listen for a minute.")
        try:
            async with asyncio.timeout(60):
                async for event in messages:
                    print("A stream heard", event.author.username)
        except TimeoutError:
            await context.respond("The minute is over.")


class Roll(commands.Command):
    """Command style 1: a class."""

    name = "roll"
    description = "Roll a die"
    sides = commands.integer("How many sides", default=6)

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(str(random.randint(1, self.sides)))


app.add(Roll())


@app.command()
async def throw(context: interactions.Context, sides: int = 6) -> None:
    """Roll a die.

    This is command style 2: a function with a docstring.

    Args:
        context: Where to answer.
        sides: How many sides
    """
    await context.respond(str(random.randint(1, sides)))


@app.command("toss", "Roll a die")
async def with_annotated(
    context: interactions.Context,
    sides: Annotated[int, commands.integer("How many sides")] = 6,
) -> None:
    """Command style 3: a function whose annotations say everything."""
    await context.respond(str(random.randint(1, sides)))


async def old_function(context: interactions.Context, sides: int) -> None:
    """Command style 4: a function that knows nothing about commands."""
    await context.respond(str(random.randint(1, sides)))


options = {"sides": commands.integer("How many sides", default=6)}
app.add(commands.command("spin", "Roll a die", options=options)(old_function))


logging.basicConfig(level=logging.INFO)
app.run()
