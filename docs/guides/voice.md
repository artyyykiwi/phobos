# Voice

A bot can join a voice channel, play sound files and hear what people say. This guide shows how. What happens between your bot and the call is in the course [Voice from zero](../how-it-works/voice/start.md). Its first part, "The short version", tells it in six steps.

## What you need

Voice needs two extras of Phobos. `voice` is for the call, and `audio` reads sound files:

=== "uv"

    ```bash
    uv add "phobos-discord[voice,audio]"
    ```

=== "pip"

    ```bash
    pip install "phobos-discord[voice,audio]"
    ```

You need no other program, such as FFmpeg. It is inside of the package that `audio` installs.

In the server, the bot needs the permissions **View Channel**, **Connect** and **Speak**. It also needs the [intent](intents.md) `GUILD_VOICE_STATES`. If you have not written `intents=`, it has it already.

--8<-- "state.md"

## Play a song

Put a file `song.mp3` into the folder of your bot. Then write this:

```python title="bot.py"
import asyncio
import os

from phobos import audio
from phobos import bot
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import voice

app = bot.Bot(os.environ["DISCORD_TOKEN"])
tickets: dict[int, voice.Handshake] = {}  # One for each server.


@app.command()
async def play(context: interactions.Context) -> None:
    """Play a song in your voice channel."""
    guild_id = context.guild_id
    if guild_id is None:
        await context.respond("This only works in a server.")
        return
    try:
        place = await app.rest.get_user_voice_state(guild_id, context.user.id)
    except errors.NotFoundError:
        await context.respond("Join a voice channel first.")
        return
    if guild_id not in tickets:
        tickets[guild_id] = voice.Handshake(
            user_id=app.me.id, guild_id=guild_id
        )
    await app.gateway.update_voice_state(guild_id, place.channel_id)
    await context.respond("I am coming.")


@app.listen()
async def on_state(event: events.VoiceStateUpdate) -> None:
    await enter(event)


@app.listen()
async def on_server(event: events.VoiceServerUpdate) -> None:
    await enter(event)


async def enter(
    event: events.VoiceStateUpdate | events.VoiceServerUpdate,
) -> None:
    """Plays the song as soon as Discord has let the bot in."""
    guild_id = event.guild_id
    if guild_id is None or guild_id not in tickets:
        return
    session = tickets[guild_id].feed(event)
    if session is None:
        return
    try:
        async with voice.VoiceClient(session) as call:
            async with asyncio.timeout(60):
                await call.wait_until_encrypted()
            await call.play(audio.open_file("song.mp3"))
    finally:
        await app.gateway.update_voice_state(guild_id, None)


app.run()
```

Join a voice channel, and write `/play`. The bot comes, plays the song and leaves.

This is what happens, step by step:

1. `get_user_voice_state` asks Discord in which channel the person is.
2. `update_voice_state` tells Discord that the bot wants to go there. With `None`, the bot leaves.
3. Discord answers with two events, in any order. Each one has a half of the ticket for the call. The [`voice.Handshake`][phobos.voice.Handshake] puts them together. `feed` returns `None` until both are there, and then it returns a [`voice.VoiceSession`][phobos.voice.VoiceSession].
4. `async with voice.VoiceClient(session)` goes into the call, and out of it at the end.
5. `wait_until_encrypted` waits until the bot and the people have the keys for the call. If nobody is in the channel, there is nobody to share keys with, so the program gives up after 60 seconds.
6. `play` sends the song, and returns when it is over.
7. What stands behind `finally` runs in every case, also after an error. So the bot always leaves, also when somebody moves it into another channel. If it stayed there, the next `/play` would do nothing: the bot is in the channel already, so `feed` returns no new ticket.

There are two handlers, because there are two events. Both only pass on what they get.

## Songs, one after the other

The next bot has a queue, and it can skip and pause. It plays the files in a folder called `music`:

```python title="bot.py"
import asyncio
from collections.abc import AsyncGenerator
import contextlib
import os
import pathlib
from typing import Annotated

from phobos import audio
from phobos import bot
from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import voice

SONGS = {path.stem: path for path in pathlib.Path("music").glob("*.mp3")}
app = bot.Bot(os.environ["DISCORD_TOKEN"])


class Player:
    """What one server hears."""

    def __init__(self, guild_id: int) -> None:
        self.ticket = voice.Handshake(user_id=app.me.id, guild_id=guild_id)
        self.call: voice.VoiceClient | None = None
        self.songs: list[pathlib.Path] = []
        self.is_skipped = False
        self.goes_on = asyncio.Event()
        self.goes_on.set()

    async def make_sound(self) -> AsyncGenerator[bytes]:
        """Yields all songs, in pieces of 20 milliseconds."""
        while self.songs:
            self.is_skipped = False
            file = audio.open_file(self.songs[0])
            try:
                async with contextlib.aclosing(file) as pieces:
                    async for piece in pieces:
                        await self.goes_on.wait()
                        if self.is_skipped:
                            break
                        yield piece
            except (OSError, ValueError) as error:
                print(error)  # A broken file. Go on with the next one.
            self.songs.pop(0)


players: dict[int, Player] = {}


@app.command()
async def play(
    context: interactions.Context,
    song: Annotated[str, commands.string("Its name")],
) -> None:
    """Play a song in your voice channel."""
    guild_id = context.guild_id
    if guild_id is None or song not in SONGS:
        names = ", ".join(sorted(SONGS))
        await context.respond(f"I know: {names[:1900]}")
        return
    try:
        place = await app.rest.get_user_voice_state(guild_id, context.user.id)
    except errors.NotFoundError:
        await context.respond("Join a voice channel first.")
        return
    if guild_id not in players:
        players[guild_id] = Player(guild_id)
    players[guild_id].songs.append(SONGS[song])
    await app.gateway.update_voice_state(guild_id, place.channel_id)
    await context.respond(f"{song} is in the queue.")


@app.command()
async def skip(context: interactions.Context) -> None:
    """Go on with the next song."""
    if player := players.get(context.guild_id or 0):
        player.is_skipped = True
        player.goes_on.set()
    await context.respond("Next one.")


@app.command()
async def pause(context: interactions.Context) -> None:
    """Pause the song, or go on with it."""
    if player := players.get(context.guild_id or 0):
        if player.goes_on.is_set():
            player.goes_on.clear()
        else:
            player.goes_on.set()
    await context.respond("Done.")


@app.command()
async def stop(context: interactions.Context) -> None:
    """Stop the music."""
    if player := players.get(context.guild_id or 0):
        del player.songs[1:]
        player.is_skipped = True
        player.goes_on.set()
    await context.respond("That was it.")


@app.listen()
async def on_state(event: events.VoiceStateUpdate) -> None:
    await enter(event)


@app.listen()
async def on_server(event: events.VoiceServerUpdate) -> None:
    await enter(event)


async def enter(
    event: events.VoiceStateUpdate | events.VoiceServerUpdate,
) -> None:
    """Plays the queue as soon as Discord has let the bot in."""
    guild_id = event.guild_id
    if guild_id is None or guild_id not in players:
        return
    player = players[guild_id]
    session = player.ticket.feed(event)
    if session is None:
        return
    try:
        async with voice.VoiceClient(session) as call:
            player.call = call
            while player.songs:
                await call.play(player.make_sound())
            del players[guild_id]
            await app.gateway.update_voice_state(guild_id, None)
    except errors.VoiceClosedError as error:
        print(error)
        if error.code not in {4014, 4022}:  # The line broke.
            players.pop(guild_id, None)
            await app.gateway.update_voice_state(guild_id, None)


app.run()
```

The heart of it is `make_sound`. `call.play` takes everything that yields pieces of sound, one after the other. So your own function can stand between the file and the call, and decide what comes next:

- **Queue:** when a file is over, the function goes on with the next one. For the call, it is one long sound.
- **Skip:** the function stops reading this file.
- **Pause:** the function waits, and the people hear nothing in the meantime.
- **A broken file:** the function writes the error into the terminal, and goes on with the next song.

`play` reads about a second ahead. So after `/skip` or `/pause`, the old song goes on for up to a second.

`song not in SONGS` is important. Never make a path out of a text that somebody has entered. With `../../secret`, they could reach files outside of your folder. `names[:1900]` cuts the list off, because a message can have only 2,000 characters.

The numbers 4014 and 4022 mean that Discord has ended the call: somebody has moved the bot or thrown it out, or the channel is gone. [When a call ends](#when-a-call-ends) explains why the bot does nothing then.

### Leave an empty channel

When everybody has left, `play` waits. As soon as somebody comes back, the song goes on where it was. That is nice for a minute, but not for a week. This timer looks once in a minute and leaves empty channels:

```python
@app.every(datetime.timedelta(minutes=1))
async def leave_empty_channels() -> None:
    for guild_id, player in list(players.items()):
        if player.call is not None and not player.call.members:
            del players[guild_id]
            await app.gateway.update_voice_state(guild_id, None)
```

`call.members` has the IDs of the people in the call, without the bot.

## What it can play

[`audio.open_file`][phobos.audio.open_file] opens nearly every format: MP3, Ogg, FLAC, WAV, M4A, and also the sound of a video. The file has to be on your computer. It does not open addresses from the internet.

`bitrate` is the quality, in bits per second. Without it, you get 96,000, and that is good for music. You can choose from 6,000 to 510,000. More bits sound better, and every second needs more internet:

```python
async def play_with_more_bits(call: voice.VoiceClient) -> None:
    await call.play(audio.open_file("song.mp3", bitrate=128_000))
```

[What Opus does with these bits](../how-it-works/voice/sound.md#how-does-a-sound-get-small) has examples that you can hear.

There is no setting for the loudness. If your files are too loud, change them once, before you use them. The program FFmpeg does that:

```bash
ffmpeg -i loud.mp3 -filter:a "volume=0.5" quiet.mp3
```

You can also bring your own sound. `call.play` takes any async generator of `bytes`, if each piece is one Opus frame: 20 milliseconds long, with 48,000 measurements a second. [What sound is for a computer](../how-it-works/voice/sound.md) shows how you make such pieces from numbers.

Only one sound plays at a time in a call. If a second one should interrupt the first, run `play` as a task, and cancel it:

```python
async def interrupt(call: voice.VoiceClient) -> None:
    music = asyncio.create_task(call.play(audio.open_file("song.mp3")))
    await asyncio.sleep(10)
    music.cancel()
    await asyncio.wait([music])
    await call.play(audio.open_file("bell.mp3"))
```

## Hear the others

A loop over the call gives you what the people say:

```python
async def count_voices(call: voice.VoiceClient) -> None:
    pieces = collections.Counter[int]()
    async for packet in call:
        pieces[packet.user_id] += 1
        print(pieces)
```

Each [`voice.Packet`][phobos.voice.Packet] is 20 milliseconds from one person. `packet.user_id` says who it is, and `packet.opus` is the sound, still in the format Opus. While nobody speaks, nothing comes. You can play and listen at the same time, in two tasks.

Some packets get lost on the way, and some come late. `packet.number` counts the packets of each person, so you can see both. `packet.moment` counts the time in the sound: it grows by 960 for each 20 milliseconds.

[Hearing the others](../how-it-works/voice/listening.md) shows how to put packets in order, and it has a whole bot that writes voices into files.

!!! warning "Ask before you record"

    In many countries, it is forbidden to record people who do not know about it. Say it clearly, and record only those who have agreed.

## Is somebody listening in?

Only the people in the call have the keys for its sound. To be sure that nobody stands between you and the bot, compare a number. It is called **Voice Privacy Code** in Discord's app, and `call.privacy_code` is the same one:

```python
async def show_code(call: voice.VoiceClient) -> None:
    await call.wait_until_encrypted()
    print("Voice Privacy Code:", call.privacy_code)
```

Look at it in the terminal, and do not let the bot send it over Discord. [How do you know that nobody stands in between?](../how-it-works/voice/locks.md#how-do-you-know-that-nobody-stands-in-between) explains why, and what the number does not tell. It changes when somebody joins or leaves.

## When a call ends

A call can end without your bot wanting it. Then everything that waits for the call raises a `VoiceClosedError`: `play`, `wait_until_encrypted`, and the loop over the packets.

| What has happened | What to do |
| --- | --- |
| Somebody has moved the bot into another channel | Nothing. Discord sends a new ticket, `feed` returns a new session, and `enter` runs again. The bot with the queue starts the song from the beginning there. The first bot leaves instead. |
| Somebody has thrown the bot out | Nothing. The bot with the queue keeps it until the next `/play`. |
| Discord changes the computer that carries the call | Nothing. It is the same as a move. |
| The internet was away | The bot has to leave and join again. Call `update_voice_state` with `None`, and then with the channel. The bot with the queue only leaves, and the next `/play` brings it back. |

When you stop the bot in the middle of a song, it has up to 5 seconds left for it. Then the song is cut off, and the bot leaves the call.

## Without a bot

Voice needs only the gateway and no `bot.Bot`. The example [voice_alone.py](https://github.com/artyyykiwi/phobos/blob/main/examples/voice_alone.py) plays a file from the command line. [The gateway alone](gateway-alone.md) explains its loop.

## What it cannot do

- **Stage channels.** Discord does not promise end-to-end encryption there, and Phobos never sends sound without it. In such a call `wait_until_encrypted` waits for ever, and the log says why.
- **Video and screen sharing.** Phobos sends and hears only sound.
- **Play from a website.** Phobos has no part for this, and many websites forbid it.

## What goes wrong

### ``ImportError: phobos.voice needs the package pynacl. Install Phobos with its extra `voice`.``

Install the [two extras](#what-you-need).

### The bot joins, but nobody hears anything

- Is somebody in the channel? Alone, the bot waits.
- Does the log say `This call has no end-to-end encryption`? Then it is probably a stage channel. [That does not work](#what-it-cannot-do).
- May the bot speak there? Without the permission **Speak**, Discord lets it in, but nobody hears it.
- Has somebody muted the bot, in the server or only for themselves?

### The bot does not come

- Look at the permissions **View Channel** and **Connect** of this channel.
- Is the channel full? Then somebody has to leave first.
- Do you use the gateway without a `bot.Bot`? Then choose the intent `GUILD_VOICE_STATES` yourself. Without it, one half of the ticket does not come.

### `TimeoutError`

This comes from `asyncio.timeout(60)`. Nobody was in the channel to share keys with. Join it first, and then write `/play`.

### `VoiceClosedError: The call is over. Discord closed it with code 4014. The bot was moved or removed, or it left the channel, or its main gateway session is gone.`

Most often this is normal, and no mistake. [When a call ends](#when-a-call-ends) says what happens next.

### ``AlreadyUsedError: This call plays something already. Wait for the first `play`, or cancel its task.``

Use a queue, as [above](#songs-one-after-the-other), or cancel the first one.

### `song.mp3 has no sound in it.`

The file is a picture or a video without sound. If the error is a `FileNotFoundError`, the bot looks in the wrong folder. It takes the one in which you have started it.

### The sound stutters

Look into the log. If your computer was too late, it says so:

```text
The sound was 1.4 seconds late, so the others heard a hole. ...
```

Then something in your bot blocks everything, such as `time.sleep` or a long calculation. The call has a thread of its own and up to one second of sound in advance, so a short block does not matter. Use `asyncio.sleep` in place of `time.sleep`, and `await asyncio.to_thread(...)` for slow functions. A long calculation needs a process of its own, and [the page about packets](../how-it-works/voice/packets.md#why-does-a-call-need-a-thread-of-its-own) shows why.

If the log says nothing, your computer was not too late. Do you make the sound yourself? Then your function may need more than 20 milliseconds for each piece. Otherwise, the reason can be your internet, or the internet of the one who hears it.

--8<-- "help.md"

## Next

- [Voice from zero](../how-it-works/voice/start.md): everything about sound, packets and locks
- [Plugins](plugins.md): put the music into a file of its own
- [Permissions and checks](permissions-and-checks.md): not everybody should be able to stop the music
