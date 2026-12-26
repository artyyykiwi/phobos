"""Answers the slash command `/ping`. It is the smallest whole bot.

Put the token of a bot into DISCORD_TOKEN, and run this file. Then write
`/ping` in a server where the bot is.
"""

import asyncio
import contextlib
import logging
import os

from phobos import commands
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import restful


@commands.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


async def main() -> None:
    """Tells Discord about the command, and answers it."""
    token = os.environ.get("DISCORD_TOKEN", "")
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=intents.Intents(0)) as client,
    ):
        registry = commands.CommandRegistry(rest)
        registry.add(ping)
        async for event in client:
            if isinstance(event, events.Ready) and event.application:
                application_id = event.application.id
                await rest.set_commands(application_id, registry.payload())
            elif isinstance(event, events.InteractionCreate):
                await registry.handle(event)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main())
