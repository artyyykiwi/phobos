"""Plays a sound file in a voice channel, without a bot.

Put the token into DISCORD_TOKEN, and run this file with the IDs of the
server and the voice channel, and a sound file. Join within a minute.
"""

import argparse
import asyncio
import contextlib
import os

from phobos import audio
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import listeners
from phobos import logs
from phobos import voice


async def main(guild: int, channel: int, file: str) -> None:
    """Joins the channel, plays the file, and leaves the channel."""
    token = os.environ.get("DISCORD_TOKEN", "")
    wanted = intents.Intents.GUILDS | intents.Intents.GUILD_VOICE_STATES
    dispatcher = listeners.Dispatcher()

    async with gateway.GatewayClient(token, intents=wanted) as client:

        @dispatcher.listen()
        async def play(event: events.Ready) -> None:
            async with voice.join(
                client,
                dispatcher,
                user_id=event.user.id,
                guild_id=guild,
                channel_id=channel,
            ) as call:
                await call.play(audio.open_file(file))

        # `play` has a task of its own, so this loop goes on. It must,
        # because the answers for `join` come through here.
        async for event in client:
            dispatcher.dispatch(event)


if __name__ == "__main__":
    logs.setup()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guild", type=int)
    parser.add_argument("channel", type=int)
    parser.add_argument("file")
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main(**vars(parser.parse_args())))
