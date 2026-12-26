"""Answers chat commands without a bot.

Turn on "Message Content Intent" for your bot in the developer portal.
Then put its token into DISCORD_TOKEN and run this file. Write
`!roll 20` in a channel that the bot can see. `@YourBot roll 20` works
too, even without that intent.
"""

import asyncio
import contextlib
import logging
import os
import random
from typing import Annotated

from phobos import chat
from phobos import commands
from phobos import gateway
from phobos import intents
from phobos import interactions
from phobos import restful


@commands.command()
async def roll(
    context: interactions.Context,
    sides: Annotated[int, commands.integer("How many", min_value=1)] = 6,
) -> None:
    """Roll a die."""
    await context.respond(str(random.randint(1, sides)))


async def main() -> None:
    """Runs the commands that people write."""
    token = os.environ.get("DISCORD_TOKEN", "")
    wanted = (
        intents.Intents.GUILD_MESSAGES
        | intents.Intents.DIRECT_MESSAGES
        | intents.Intents.MESSAGE_CONTENT
    )

    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=wanted) as client,
    ):
        registry = commands.CommandRegistry(rest)
        registry.add(roll)
        reader = chat.ChatReader(registry, rest, prefix="!")
        async for event in client:
            await reader.handle(event)  # The next command waits for it.


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main())
