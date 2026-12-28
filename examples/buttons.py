"""Shows a button, a menu, a form and pages, without a bot.

Put the token of a bot into DISCORD_TOKEN, and run this file with the ID
of the application. Then use `/survey` and `/rules` in a server.

Stop this file and start it again. The buttons on the old messages still
work, because everything that they need is in the message.
"""

import argparse
import asyncio
import contextlib
import os
from typing import Final, override

from phobos import commands
from phobos import components
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import listeners
from phobos import logs
from phobos import restful

RULES: Final = ("1. Be kind.", "2. No spam.", "3. Have fun.")


@components.menu("color", "Pick a colour", choices=["Red", "Green", "Blue"])
async def color(context: interactions.Context, picked: list[str]) -> None:
    """Only the person who picked reads the answer."""
    await context.respond(f"You picked {picked[0]}.", private=True)


@components.form(
    "feedback",
    "Your feedback",
    fields={"text": components.TextField("What do you think?", long=True)},
)
async def feedback(context: interactions.Context, text: str) -> None:
    """Replaces the message with the button."""
    await context.update(f"{context.user} wrote: {text}")


@components.button("write", "Write")
async def write(context: interactions.Context) -> None:
    """Opens the form."""
    await context.open_form(feedback.build())


class Rules(components.Pages):
    """Shows one rule on each page."""

    name = "rules"

    @override
    async def count(self) -> int:
        return len(RULES)

    @override
    async def show(self, number: int) -> str:
        return RULES[number]


@commands.command()
async def survey(context: interactions.Context) -> None:
    """Answer two questions."""
    # Everybody sees them, but only this person can use them.
    mine = [
        color.build(only_for=context.user),
        write.build(only_for=context.user),
    ]
    await context.respond("Two questions for you:", components=mine)


@commands.command()
async def rules(context: interactions.Context) -> None:
    """Read the rules."""
    await Rules().open(context)


async def main(application_id: int) -> None:
    """Answers commands, clicks and forms until someone stops it."""
    token = os.environ.get("DISCORD_TOKEN", "")
    # Discord sends commands and clicks also without any intent.
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=intents.Intents(0)) as client,
    ):
        slash = commands.CommandRegistry(rest)
        slash.add(survey)
        slash.add(rules)
        clicks = components.ComponentRegistry(rest)
        for component in (color, feedback, write, Rules()):
            clicks.add(component)
        # Discord waits three seconds for an answer. The dispatcher runs
        # each click in its own task, so a slow one delays nobody.
        dispatcher = listeners.Dispatcher()
        for registry in (slash, clicks):
            # Each one ignores what belongs to the other.
            dispatcher.subscribe(events.InteractionCreate, registry.handle)
        await rest.set_commands(application_id, slash.payload())
        try:
            async for event in client:
                dispatcher.dispatch(event)
        finally:
            await dispatcher.finish()


if __name__ == "__main__":
    logs.setup()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=int)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main(parser.parse_args().application))
