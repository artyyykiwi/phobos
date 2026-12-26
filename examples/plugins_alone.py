"""Loads two plugins without a bot, one with functions and one class.

Put the token of a bot into DISCORD_TOKEN, and run this file with the ID
of the application. Then use `/roll` and `/activity` in a server.

A real bot keeps each plugin in its own file. It loads all of them with
`await manager.load_folder("my_bot.plugins")`.
"""

import argparse
import asyncio
from collections.abc import Sequence
import contextlib
import datetime
import logging
import os
import random
from typing import override

from phobos import commands
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import listeners
from phobos import plugins
from phobos import restful
from phobos import tasks

_log = logging.getLogger(__name__)

dice = plugins.Plugin("dice")


@dice.command()
async def roll(context: interactions.Context) -> None:
    """Roll a die."""
    await context.respond(str(random.randint(1, 6)))


class Activity(plugins.Plugin):
    """Counts the messages that people write."""

    name = "activity"

    def __init__(self) -> None:
        """Starts at zero."""
        super().__init__()
        self.count = 0

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [TellActivity(self)]

    @listeners.listen(events.MessageCreate)
    async def count_message(self, event: events.MessageCreate) -> None:
        """Counts everybody, except bots."""
        if not event.author.bot:
            self.count += 1

    @tasks.every(datetime.timedelta(hours=1))
    async def report(self) -> None:
        """Writes the number into the log."""
        _log.info("%s messages so far", self.count)


class TellActivity(commands.Command):
    """The command of the plugin above."""

    name = "activity"
    description = "How much people write"

    def __init__(self, activity: Activity) -> None:
        """Takes the plugin, because it knows the number."""
        super().__init__()
        self.activity = activity

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond(f"{self.activity.count} messages so far")


async def main(application_id: int) -> None:
    """Runs both plugins until someone stops it."""
    token = os.environ.get("DISCORD_TOKEN", "")
    wanted = intents.Intents.GUILD_MESSAGES
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=wanted) as client,
    ):
        slash = commands.CommandRegistry(rest)
        dispatcher = listeners.Dispatcher()
        dispatcher.subscribe(events.InteractionCreate, slash.handle)
        manager = plugins.PluginManager(dispatcher=dispatcher, commands=slash)
        async with manager:  # The end unloads every plugin.
            await manager.load(dice)
            await manager.load(Activity())
            await rest.set_commands(application_id, slash.payload())
            async for event in client:
                dispatcher.dispatch(event)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=int)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main(parser.parse_args().application))
