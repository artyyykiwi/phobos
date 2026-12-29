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
from phobos import audio
from phobos import bot

app = bot.Bot()


@app.command(guild_only=True)
async def play(context: bot.Context) -> None:
    """Play a song in your voice channel."""
    member, guild_id = context.member, context.guild_id
    place = await member.fetch_voice_state() if member else None
    if guild_id is None or place is None or place.channel_id is None:
        await context.respond("Join a voice channel first.")
        return
    await context.respond("I am coming.")
    async with app.join_call(guild_id, place.channel_id) as call:
        await call.play(audio.open_file("song.mp3"))


app.run()
```

Join a voice channel, and write `/play`. The bot comes, plays the song and leaves.

- `fetch_voice_state` asks Discord in which channel the person is. It returns `None` if they are in no channel.
- [`app.join_call`][phobos.bot.Bot.join_call] joins the channel, and waits until the others can hear the bot. If nobody is there, it gives up after 60 seconds. `seconds=` changes that.
- At the end of `async with`, the bot always leaves, also after an error.
- `play` sends the song, and returns when it is over.

If you have the channel itself, such as the value of an option, write `app.join_call(channel)`.

## Songs, one after the other

Discord allows one call for each server. So a second `/play` cannot join again. It has to give its song to the call that is there. A [`voice.Player`][phobos.voice.Player] is a queue for that. This bot plays the files in a folder called `music`:

```python title="bot.py"
import pathlib
from typing import Annotated

from phobos import audio
from phobos import bot
from phobos import errors
from phobos import voice

SONGS = {path.stem: path for path in pathlib.Path("music").glob("*.mp3")}
app = bot.Bot()
players: dict[int, voice.Player] = {}  # One for each server.


@app.command(guild_only=True)
async def play(context: bot.Context, song: Annotated[str, "Its name"]) -> None:
    """Play a song in your voice channel."""
    member, guild_id = context.member, context.guild_id
    place = await member.fetch_voice_state() if member else None
    if guild_id is None or place is None or place.channel_id is None:
        await context.respond("Join a voice channel first.")
        return
    if song not in SONGS:
        await context.respond(f"I know: {', '.join(sorted(SONGS))[:1900]}")
        return
    if guild_id in players:
        players[guild_id].add(audio.open_file(SONGS[song]), title=song)
        await context.respond(f"{song} is in the queue.")
        return
    await context.respond(f"I am coming with {song}.")
    try:
        async with (
            app.join_call(guild_id, place.channel_id) as call,
            voice.Player(call) as player,
        ):
            players[guild_id] = player
            try:
                player.add(audio.open_file(SONGS[song]), title=song)
                await player.wait()
            finally:
                del players[guild_id]
    except errors.AlreadyUsedError:  # Somebody else was faster.
        await context.respond("I am still on my way. Please ask once more.")


@app.command(guild_only=True)
async def skip(context: bot.Context) -> None:
    """Go on with the next song."""
    if player := players.get(context.guild_id or 0):
        player.skip()
    await context.respond("Next one.")


@app.command(guild_only=True)
async def pause(context: bot.Context) -> None:
    """Pause the song, or go on with it."""
    if player := players.get(context.guild_id or 0):
        if player.is_paused:
            player.resume()
        else:
            player.pause()
    await context.respond("Done.")


@app.command(guild_only=True)
async def stop(context: bot.Context) -> None:
    """Stop the music."""
    if player := players.get(context.guild_id or 0):
        player.stop()
    await context.respond("That was it.")


app.run()
```

- The first `/play` joins and stays until the queue is empty. Every other one only adds its song.
- `await player.wait()` is important. Without it, `async with` ends at once, and so does the music. Put no other `await` between it and the end of the `async with`. A song that comes in at that moment would be lost.
- If two people write `/play` at the same moment, one of them gets an `AlreadyUsedError`, because the bot is still on its way and there is no player yet. The example catches it and asks them to try again.
- `stop` empties the queue. Then `wait` returns, and the bot leaves.
- If a file is broken, the error goes to the log, and the next song starts.

`player.now` is the [song][phobos.voice.Song] that plays, and `player.waiting` has the others. Each has the `title` that you gave it. The queue is only in memory, so a restart empties it.

`song not in SONGS` keeps people inside of your folder. Never make a path out of a text that somebody has entered. With `../../secret`, they could reach other files.

Everybody in the server can use these commands. [`needs=`](permissions-and-checks.md) gives them to fewer people.

### Louder and quieter

`player.volume` counts for the whole queue. It goes from 0 to 2, and 0.5 is one half:

```python
@app.command(guild_only=True)
async def volume(
    context: bot.Context,
    percent: Annotated[
        int, commands.integer("100 is normal", min_value=0, max_value=200)
    ],
) -> None:
    """Make the music louder or quieter."""
    if player := players.get(context.guild_id or 0):
        player.volume = percent / 100
    await context.respond(f"{percent} %")
```

People hear the change about a second later. A pause and a skip count at once.

### Leave an empty channel

When everybody has left, the song waits. As soon as somebody comes back, it goes on where it was. That is nice for a minute, but not for a week.

`call.members` has the IDs of the people in the call, without the bot. This timer looks at it once in a minute. Write `calls[guild_id] = call` and `del calls[guild_id]` beside the lines for `players`:

```python
calls: dict[int, voice.VoiceClient] = {}  # One for each server.


@app.every(minutes=1)
async def leave_empty_channels() -> None:
    for guild_id, call in calls.items():
        if not call.members:
            players[guild_id].stop()
```

## A call that belongs to a plugin

`async with` ties a call to one function. In a [plugin](plugins.md), the scope can hold it instead. Then the bot stays in the call until the plugin unloads. If somebody throws it out before, the command can call it back:

```python title="features/radio.py"
from typing import Annotated

from phobos import audio
from phobos import bot
from phobos import commands
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import shared
from phobos import voice

CALLS = [models.ChannelType.GUILD_VOICE]
plugin = plugins.Plugin("radio")


@plugin.when_loaded
async def start(scope: plugins.Scope) -> None:
    @scope.command(needs=permissions.Permissions.MANAGE_GUILD)
    async def radio(
        context: plugins.Context,
        where: Annotated[
            models.Channel, commands.whole_channel(channel_types=CALLS)
        ],
        app: shared.Shared[bot.Bot],
    ) -> None:
        """Turn on the radio in a voice channel."""
        await context.respond(f"Go to {where}.")
        call = await scope.enter(app.join_call(where))
        player = await scope.enter(voice.Player(call))
        player.add(audio.open_file("radio.mp3"))
```

A call needs a bot that is online. So join in a command or in an event, and not while the plugin loads.

## What it can play

[`audio.open_file`][phobos.audio.open_file] opens nearly every format: MP3, Ogg, FLAC, WAV, M4A, and also the sound of a video. It takes a path, or a file that is open already. So sound that is only in memory works too, for example speech that your program has just made:

```python
async def say(call: voice.VoiceClient, speech: bytes) -> None:
    await call.play(audio.open_file(io.BytesIO(speech)))
```

It has two settings:

- `volume=0.5` plays this file half as loud. You can also change it while the file plays: `song.volume = 0.1`.
- `bitrate=128_000` is the quality, in bits per second. Without it, you get 96,000, and that is good for music. [What Opus does with these bits](../how-it-works/voice/sound.md#how-does-a-sound-get-small) has examples that you can hear.

It does not open addresses from the internet, and no playlists, such as `.m3u8`. A playlist can name every other file of your computer, and a stranger may have written it.

!!! danger "Do not open an address that somebody has entered"

    If you load a sound yourself, take only addresses that you have chosen. An address from a stranger can lead into your own network, to things that only your computer may see. Give each download a time limit too, because `open_file` cannot stop a `read` that hangs.

You can also bring your own sound. `call.play` takes any async generator of `bytes`, if each piece is one Opus frame: 20 milliseconds long, with 48,000 measurements a second. [What sound is for a computer](../how-it-works/voice/sound.md) shows how you make such pieces from numbers.

Without a `Player`, a second `play` at the same time raises an `AlreadyUsedError`. Cancel the first one before:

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

[Hearing the others](../how-it-works/voice/listening.md) shows how to put packets in order, and it has a whole bot that writes voices into files.

!!! warning "Ask before you record"

    In many countries, it is forbidden to record people who do not know about it. Say it clearly, and record only those who have agreed.

## Is somebody listening in?

Only the people in the call have the keys for its sound. To be sure that nobody stands between you and the bot, compare a number. It is called **Voice Privacy Code** in Discord's app, and `call.privacy_code` is the same one:

```python
async def show_code(call: voice.VoiceClient) -> None:
    print("Voice Privacy Code:", call.privacy_code)
```

Look at it in the terminal, and do not let the bot send it over Discord. [How do you know that nobody stands in between?](../how-it-works/voice/locks.md#how-do-you-know-that-nobody-stands-in-between) explains why, and what the number does not tell. It changes when somebody joins or leaves.

## When a call ends

A call can end without your bot wanting it. Then `join_call`, `play`, `player.wait` and the loop over the packets raise an [`errors.VoiceClosedError`][phobos.errors.VoiceClosedError], and the bot leaves. In a command, the person then reads `Something went wrong.`, and the log has the reason. If your code should go on, catch the error:

```python
async def ring(where: models.Channel) -> None:
    """Rings a bell in a voice channel."""
    try:
        async with app.join_call(where) as call:
            await call.play(audio.open_file("bell.mp3"))
    except errors.VoiceClosedError as error:
        print(error)
```

The text says what has happened. If Discord has ended the call, its number is in `error.code`:

| The error says | What it means | What to do |
| --- | --- | --- |
| `Discord did not let the bot into the channel 2 within 10 seconds` | It may not go there, or the channel is full. | [Look at the permissions](#the-bot-does-not-come) |
| `Right now, the bot or one of its shards has no connection to Discord` | The bot has lost its line to Discord. It connects again by itself. | Join again in a moment. |
| `There was no end-to-end encryption within 60 seconds. Nobody else was in the channel` | The bot was alone, and nobody came. | Join the channel first, and then use the command. |
| `There was no end-to-end encryption within 60 seconds. Phobos sends no sound without it` | Most likely, this is a stage channel. | [Take a voice channel](#what-it-cannot-do) |
| `code 4014` | Somebody has moved the bot or thrown it out. | Nothing, because somebody wanted that. Or let the call [go along](#when-somebody-moves-the-bot). |
| `code 4022` | The channel is gone, or Discord has changed the computer that carries the call. | Join again, if the channel is still there. |
| `code 4006`, `4009` or `4015`, `The network cut it`, or `Discord did not answer a heartbeat` | The line broke. | Join again. |
| `code 4017` | The channel needs a newer encryption. | Update the package `davey`. |
| `Discord did not answer over UDP` | A firewall stops the sound. | [Allow UDP](../how-it-works/voice/joining.md#discord-did-not-answer-over-udp-a-firewall-may-block-it) |

To join again, write a new `async with app.join_call(...)`. The song starts from its beginning. This works as soon as the old call is over, even if its `async with` still goes on. `call.is_over` tells you whether it is.

### When somebody moves the bot

People with the permission **Move Members** can drag the bot into another channel. That ends the call, unless you write `follow=True`:

```python
async def ring_anywhere(where: models.Channel) -> None:
    """Rings a bell, wherever somebody drags the bot."""
    async with app.join_call(where, follow=True) as call:
        await call.play(audio.open_file("bell.mp3"))
```

- The sound goes on where it was, as soon as the others there can hear it. A `voice.Player` keeps its queue, and a pause stays a pause.
- In an empty channel, the sound waits for the first person. In a stage channel it waits for as long as the bot is there, because there is no encryption.
- `call.channel_id` says where the bot is now. It changes before you hear the first sound from the new channel. If your loop over the call is slow, some sounds from the old one can still come after that.
- The same happens when Discord changes the computer that carries the call.
- If somebody throws the bot out, the call is over, as always.

!!! warning "Do you keep what people say?"

    With `follow=True`, a loop over the call goes on too. Then it hears people who may not know that your bot records them. Keep a packet only while `call.channel_id` is the channel that you mean, or leave `follow` out.

### When the bot stops

When the bot itself stops, it does not wait for the end of a song. It cancels the code in your `async with`, and leaves.

## Without a bot

[`voice.join`][phobos.voice.join] does the same without a `bot.Bot`. It needs a gateway, something that brings the events, and the IDs:

```python title="alone.py"
import asyncio
import os

from phobos import audio
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import listeners
from phobos import voice

GUILD_ID = 1100000000000000000  # The ID of your server.
CHANNEL_ID = 1100000000000000001  # The ID of a voice channel in it.
WANTED = intents.Intents.GUILDS | intents.Intents.GUILD_VOICE_STATES

client = gateway.GatewayClient(os.environ["DISCORD_TOKEN"], intents=WANTED)
dispatcher = listeners.Dispatcher()


@dispatcher.listen()
async def play(event: events.Ready) -> None:
    async with voice.join(
        client,
        dispatcher,
        user_id=event.user.id,
        guild_id=GUILD_ID,
        channel_id=CHANNEL_ID,
    ) as call:
        await call.play(audio.open_file("song.mp3"))


async def main() -> None:
    async with client:
        async for event in client:
            dispatcher.dispatch(event)


asyncio.run(main())
```

Do not call `voice.join` in the loop itself. It waits for two events, and they come out of this loop.

## What it cannot do

- **Stage channels.** Discord does not promise end-to-end encryption there, and Phobos never sends sound without it.
- **Video and screen sharing.** Phobos sends and hears only sound.
- **Play from a website.** Phobos has no part for this, and many websites forbid it.

## What goes wrong

### ``ImportError: phobos.audio needs the package av. Install Phobos with its extra `audio`.``

Install the [two extras](#what-you-need). The same helps if the error names `phobos.voice` and `pynacl`.

### The bot does not come

After 10 seconds, the log says `Discord did not let the bot into the channel 2 within 10 seconds, and it never says why.`

- Look at the permissions **View Channel** and **Connect** of this channel.
- Is the channel full? Then somebody has to leave first.

### `join_call needs the intent GUILD_VOICE_STATES.`

You have written `intents=` without it. Add it, or start with `intents.UNPRIVILEGED`.

### The bot joins, but nobody hears anything

- May the bot speak there? Without the permission **Speak**, Discord lets it in, but nobody hears it.
- Has somebody muted the bot, in the server or only for themselves?
- Does the log say `This call has no end-to-end encryption`? Then it is probably a stage channel. [That does not work](#what-it-cannot-do).

### `AlreadyUsedError: The bot is in a call of the server 1100000000000000000 already, or on its way.`

Use a queue, as [above](#songs-one-after-the-other). With the queue, this comes only if somebody writes a second `/play` while the bot is still on its way. Catch it as in the example, and they can try it again.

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
