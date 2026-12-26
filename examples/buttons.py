"""Shows a button, a menu, a form and pages, without a bot.

Put the token of a bot into DISCORD_TOKEN, and run this file with the ID
of the application. Then use `/survey` and `/rules` in a server.

Stop this file and start it again. The buttons on the old messages still
work, because everything that they need is in the message.
"""

import argparse
import asyncio
from collections.abc import Sequence
import contextlib
import logging
import os
from typing import Final, override

from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import restful

RULES: Final = ("1. Be kind.", "2. No spam.", "3. Have fun.")


class Owner(models.Model, frozen=True, kw_only=True):
    """Who a button belongs to. Everybody can click it."""

    user_id: models.Snowflake


class Color(components.Menu[Owner]):
    """Asks for a colour."""

    name = "color"
    placeholder = "Pick a colour"
    choices = ("Red", "Green", "Blue")
    state_type = Owner

    @override
    async def pick(
        self,
        context: interactions.Context,
        state: Owner,
        values: Sequence[str],
    ) -> None:
        """Only the person who picked reads the answer."""
        await context.respond(f"You picked {values[0]}.", private=True)


class Feedback(components.Form[Owner]):
    """Asks for some text."""

    name = "feedback"
    title = "Your feedback"
    state_type = Owner
    text = components.TextField("What do you think?", long=True)

    @override
    async def submit(
        self, context: interactions.Context, state: Owner
    ) -> None:
        """Replaces the message with the button."""
        await context.update(f"<@{state.user_id}> wrote: {self.text}")


@components.button("write", "Write", Owner)
async def write(context: interactions.Context, state: Owner) -> None:
    """Opens the form, but only for one person."""
    if context.user.id != state.user_id:
        raise errors.CheckFailedError("This is not your survey.")
    await context.open_form(Feedback.build(state))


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
    owner = Owner(user_id=context.user.id)
    rows = [
        layouts.row(Color.build(owner)),
        layouts.row(write.build(owner)),
    ]
    await context.respond("Two questions for you:", components=rows)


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
        for component in (Color(), Feedback(), write, Rules()):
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
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=int)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main(parser.parse_args().application))
