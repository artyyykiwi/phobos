"""Uses the gateway and the REST client without a bot.

Turn on "Message Content Intent" for your bot in the developer portal.
Then put its token into DISCORD_TOKEN and run this file. Write `!ping`
in a channel that the bot can see.
"""

import asyncio
import contextlib
import logging
import os

from phobos import events
from phobos import gateway
from phobos import intents
from phobos import restful


async def main() -> None:
    """Answers `!ping`, and prints which messages were deleted."""
    token = os.environ.get("DISCORD_TOKEN", "")
    wanted = intents.Intents.GUILD_MESSAGES | intents.Intents.MESSAGE_CONTENT

    async with (
        restful.RESTClient(token) as rest,
        # With `rest=`, the objects in an event can act.
        gateway.GatewayClient(token, intents=wanted, rest=rest) as client,
    ):
        async for event in client:
            if isinstance(event, events.MessageCreate):
                if event.content == "!ping":
                    await event.respond("Pong")
            elif isinstance(event, events.MessageDelete):
                print("deleted", event.id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main())
