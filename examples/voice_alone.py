"""Plays a sound file in a voice channel, without a bot.

Put the token of your bot into DISCORD_TOKEN and run this file with the
ID of the server, the ID of the voice channel, and the sound file. Then
join the channel, because nothing plays while nobody listens.
"""

import argparse
import asyncio
import contextlib
import logging
import os

from phobos import audio
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import voice


async def main(guild: int, channel: int, file: str) -> None:
    """Joins the channel, plays the file, and leaves the channel."""
    token = os.environ.get("DISCORD_TOKEN", "")
    wanted = intents.Intents.GUILDS | intents.Intents.GUILD_VOICE_STATES
    handshake: voice.Handshake | None = None

    async with gateway.GatewayClient(token, intents=wanted) as client:
        async for event in client:
            if isinstance(event, events.Ready):
                handshake = voice.Handshake(
                    user_id=event.user.id, guild_id=guild
                )
                await client.update_voice_state(guild, channel)
            elif handshake and (session := handshake.feed(event)):
                await play(session, file)
                await client.update_voice_state(guild, None)


async def play(session: voice.VoiceSession, file: str) -> None:
    """Plays one file from start to end."""
    async with voice.VoiceClient(session) as call:
        # The keys come with the first person who joins the channel.
        async with asyncio.timeout(300):
            await call.wait_until_encrypted()
        await call.play(audio.open_file(file))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guild", type=int)
    parser.add_argument("channel", type=int)
    parser.add_argument("file")
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C ends it.
        asyncio.run(main(**vars(parser.parse_args())))
