"""Plays songs in a voice channel, with a queue and buttons.

Put a few sound files into a folder `music`, and the token of a bot into
DISCORD_TOKEN. Then run this file beside that folder, join a voice
channel, and use `/play`. It needs the extras `voice` and `audio`.

Everybody in the server can use the buttons.
"""

import pathlib
from typing import Annotated

from phobos import audio
from phobos import bot
from phobos import errors
from phobos import voice

# People can only name a song from this list. So nobody can ask for
# another file on your computer.
SONGS = {path.stem: path for path in pathlib.Path("music").glob("*.*")}

app = bot.Bot()
players: dict[int, voice.Player] = {}  # One for each server.


@app.command(guild_only=True)
async def play(
    context: bot.Context, song: Annotated[str, "Which one"]
) -> None:
    """Play a song in your voice channel."""
    member, guild_id = context.member, context.guild_id
    if song not in SONGS or member is None or guild_id is None:
        raise errors.CheckFailedError("There is no song with this name.")
    if guild_id in players:
        players[guild_id].add(audio.open_file(SONGS[song]), title=song)
        await context.respond(f"**{song}** is in the queue.")
        return

    state = await member.fetch_voice_state()
    if state is None or state.channel_id is None:
        raise errors.CheckFailedError("Join a voice channel first.")
    try:
        async with (
            app.join_call(guild_id, state.channel_id, follow=True) as call,
            voice.Player(call) as player,
        ):
            players[guild_id] = player
            try:
                player.add(audio.open_file(SONGS[song]), title=song)
                buttons = [pause.build(), skip.build(), stop.build()]
                await context.respond(
                    f"Here comes **{song}**.", components=buttons
                )
                await player.wait()
            finally:
                del players[guild_id]
    except errors.AlreadyUsedError as error:
        raise errors.CheckFailedError(
            "I am on my way to a call. Try again in a moment."
        ) from error
    except errors.VoiceClosedError:
        return  # Somebody threw the bot out, and that is fine.


@play.suggests("song")
async def find_songs(context: bot.Context, text: str) -> list[str]:
    """Finds songs by a part of their name."""
    return sorted(name for name in SONGS if text.casefold() in name.casefold())


@app.button("pause", "Pause or go on")
async def pause(context: bot.Context) -> None:
    """Stops the sound, or goes on where it was."""
    player = find_player(context)
    if player.is_paused:
        player.resume()
        await context.respond(f"{context.user.display_name}: go on.")
    else:
        player.pause()
        await context.respond(f"{context.user.display_name}: pause.")


@app.button("skip", "Next")
async def skip(context: bot.Context) -> None:
    """Goes on with the next song."""
    find_player(context).skip()
    await context.respond(f"{context.user.display_name}: next one.")


@app.button("stop", "Stop")
async def stop(context: bot.Context) -> None:
    """Empties the queue. Then `play` ends, and the bot leaves."""
    find_player(context).stop()
    await context.respond(f"{context.user.display_name}: stop.")


def find_player(context: bot.Context) -> voice.Player:
    """Returns the player of this server, or refuses the person."""
    player = players.get(context.guild_id or 0)
    if player is None:
        raise errors.CheckFailedError("Nothing plays here now.")
    return player


app.run()
