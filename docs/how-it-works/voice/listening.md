# Hearing the others

So far Moon has only spoken. On this page the sound comes the other way: Ada and Ben speak, and Moon hears them. At the end, a bot saves your voice in a sound file, if you ask it to.

## Does the voice server mix the voices?

No. When Ada and Ben speak at the same time, two rows of packets arrive, and each packet holds the voice of one person.

In this drawing, time does not matter. Follow the packets from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/hearing-streams.svg"
</figure>

The voice server could not mix them if it wanted to. To mix two voices, one has to hear them, and the second lock keeps the voice server out.

So the app of each listener does the mixing. That is why you can make one person louder in Discord and another one quieter. For a bot it is even better: it gets each voice alone, without the others in the background.

It costs something too. Each person who speaks sends 50 packets a second. When three people speak at once, Moon has to open 150.

## Whose voice is this?

A packet does not say "Ada". It says 101. In this call, Moon is 100, Ada is 101, and Ben is 102. This is the header of a packet from Ada, and its last four bytes say who has sent it:

```python
header = bytes.fromhex("80 78 00 07 00 00 1a 40 00 00 00 65")
names = {101: "Ada", 102: "Ben"}

who = int.from_bytes(header[8:12])
print(who, names[who])
```

```text
101 Ada
```

The header is written [in hex](joining.md#how-do-you-read-these-bytes), and `65` is 6 × 16 + 5. That is 101.

These 12 bytes always come first. Some apps put more behind them, and then the first byte is not `80`. Phobos takes care of that.

Where does the list of names come from? The voice server tells it, over the voice gateway. The message is called Speaking, and it comes when somebody starts to speak:

```json
{
  "op": 5,
  "d": {
    "user_id": "444",
    "ssrc": 101,
    "speaking": 1
  }
}
```

- `op` says what kind of message it is. 5 is Speaking.
- `user_id` is the ID of the person. It is the same ID as everywhere on Discord, only shorter here.
- `ssrc` is Ada's number in this call, the `who` from above. It stands in each of her packets.
- `speaking` says how they speak. 1 is a normal microphone.

The 101 belongs to this one call. When Ada leaves and comes back, she can have another number. So a program has to forget the old one when a person leaves.

## Why can a sound be faster than its name?

Because they take two different roads. The name comes over the voice gateway, and the sound comes over the sound line. Nobody promises which one is first. So this can happen:

1. A packet from 102 arrives.
2. Another one arrives, also from 102.
3. The message arrives: "102 is Ben".

A program that throws away what it does not know loses the first word of Ben. Phobos keeps such packets, up to 500 of them. When the name comes, it hands them out, oldest first.

## What if packets come in the wrong order?

Moon has to sort them. On [the page about packets](packets.md#what-does-adas-app-do-with-a-late-packet), Ada's app kept a small supply of sound on a shelf, so that a late packet could still arrive. Moon needs such a shelf too. Without it, small parts of a word change places in its files, and the voice sounds rough.

The third and the fourth byte of the header hold the number of the packet. It says where the packet belongs. When packet 6 is missing and packet 7 is there, Moon waits a little. Maybe 6 is only late. But it cannot wait forever. This program waits until more than two later packets are there. Then it gives up, and Opus has to guess the missing piece:

```python title="order.py"
"""Puts packets in order, and gives up on those that are too late."""


def play(arrived: list[int], patience: int) -> list[str]:
    """Returns what people hear, piece by piece."""
    waiting: set[int] = set()
    heard = []
    due = arrived[0]
    for number in arrived:
        if number >= due:  # Its turn is not over yet.
            waiting.add(number)
        while due in waiting or len(waiting) > patience:
            heard.append(str(due) if due in waiting else "guess")
            waiting.discard(due)
            due += 1
    return heard


print(play([1, 2, 4, 3, 5, 7, 8, 9], patience=2))
```

```text
['1', '2', '3', '4', '5', 'guess', '7', '8', '9']
```

3 and 4 have changed places on the way, and nobody notices. 6 never came. How such a guess sounds, you have heard on [the same page](packets.md#what-does-ada-hear-in-a-hole).

Patience has a price: everything behind the hole waits, here for up to three pieces, or 60 milliseconds. In a talk, much more than that would disturb people. For a file it does not matter, because nobody is waiting.

??? question "What does the program print with `patience=0`?"

    `['1', '2', 'guess', '4', '5', 'guess', '7', '8', '9']`. It never waits. So 3 comes too late, although it was only a moment behind 4. You can try it: change the last line.

## What comes while nobody speaks?

Most of the time, nothing. An app sends a voice only while somebody speaks. After the last word come five silent pieces, and then no packet at all until the next word.

This surprises people who write their first program for this. They put all pieces of Ada into one file, one behind the other, and in the file she speaks without a single pause. The silence was never sent, so the program has to add it. The one below looks at the clock for that.

Sometimes silence does travel. Some apps in a browser send silent pieces all the time. So do not think that somebody speaks only because a packet has arrived.

## What does a program with Phobos see?

Only the end of all this. You loop over the call, and each step gives you one piece of one person:

```python
async def listen(call: voice.VoiceClient) -> None:
    async for packet in call:
        print(packet.user_id, "said", len(packet.opus), "bytes")
```

[`voice.VoiceClient`][phobos.voice.VoiceClient] has opened both locks, and it has found out who belongs to 101. In [`voice.Packet`][phobos.voice.Packet], `user_id` says who it was, and `opus` is the piece, still as Opus. `number` and `moment` are the two counters from the header.

Phobos hands the packets out as they arrive. It has no shelf, because every program needs another patience. With `number`, you can build the shelf from above yourself. Each person needs one of their own, and after 65,535 comes 0. The bot below leaves the shelf out, to stay short. It puts everything into the file as it comes, and on a good line you will not notice.

## May you record people?

First ask, then record. A call feels like a room: people say things there that they would not write down. A recording takes that away from them, and it can be copied and sent on.

The two locks do not help here. They keep out everybody who is not in the call. A bot is in the call, so it has the keys, just like Ada and Ben. When people see Moon in the list, they cannot see whether it writes a file. You have to say it.

There are rules as well:

- **Discord's terms.** They say that you may use what other people make only if these people agree, or if the law allows it. You find them at [discord.com/terms](https://discord.com/terms). There are more rules for people who make bots, in the [Developer Policy](https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy). Read them before you give your bot to others.
- **The law.** In many countries it is a crime to record a talk in secret, also as a joke among friends.

So a bot that records should do four things: ask each person, say in the channel that it records, stop as soon as somebody wants it, and delete the files when nobody needs them any more. The next program does the first three. The fourth is up to you.

## How does a bot write what you say into a file?

This bot records only people who ask for it with `/record`. Everybody else in the call is in no file, even if they speak at the same time. This works because each voice comes alone.

You need two things for it:

- **Phobos with the extras `voice` and `audio`.** The command is on [the page about sound](sound.md#how-many-bytes-has-a-piece-of-your-own-sound).
- **A bot in your server, and its token in the terminal**, as in [your first bot](../../tutorial/first-bot.md#7-start-it). In the voice channel, the bot needs the permission **Connect**.

The first file turns the pieces of one person into a WAV file:

```python title="voices.py"
"""Writes the voice of one person into a sound file."""

import time
import wave

import av

RATE = 48_000  # Measurements in a second, for each ear.


class VoiceFile:
    """A WAV file that keeps the pauses between the words."""

    def __init__(self, name: str) -> None:
        """Opens the file and starts the clock."""
        self._file = wave.open(name, "wb")
        self._file.setnchannels(2)
        self._file.setsampwidth(2)
        self._file.setframerate(RATE)
        self._opus = av.AudioCodecContext.create("libopus", "r")
        self._start = time.monotonic()

    def add(self, piece: bytes) -> None:
        """Turns a piece of Opus into numbers and writes them."""
        due = int((time.monotonic() - self._start) * RATE)
        missing = due - self._file.tell()
        if missing > RATE // 5:  # More than 0.2 seconds: a pause.
            self._file.writeframes(bytes(4 * missing))
        for sound in self._opus.decode(av.Packet(piece)):
            numbers = bytes(sound.planes[0])[: 4 * sound.samples]
            self._file.writeframes(numbers)

    def close(self) -> None:
        """Finishes the file."""
        self._file.close()
```

- `av` is the package that the extra `audio` brings. Phobos itself has nothing that turns Opus back into numbers.
- `due` is how many measurements the file should have by now, and `self._file.tell()` is how many it has. If much is missing, there was a pause, and the program writes zeros. Zeros are silence.
- One measurement for both ears has 4 bytes. So `4 * missing` bytes are the pause.
- `decode` turns a piece of Opus into numbers again. They lie in `planes[0]`, and behind them is room that nobody has used. So the program takes only the first `4 * sound.samples` bytes.

Each person needs a `VoiceFile` of their own, also because of Opus: it describes a piece with the help of the one before. Pieces of two people in one decoder would become noise.

The second file is the bot:

```python title="bot.py"
"""Records people in a call, but only those who ask for it."""

import os

from phobos import bot
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import voice

import voices

app = bot.Bot(os.environ["DISCORD_TOKEN"])
files: dict[int, voices.VoiceFile] = {}  # One for each person.
tickets: dict[int, voice.Handshake] = {}  # One for each server.


@app.command()
async def record(context: interactions.Context) -> None:
    """Write what you say in this call into a file."""
    person, server = context.user, context.guild_id
    if server is None:
        await context.respond("This works only in a server.")
        return
    if person.id in files:
        await context.respond("I record you already.")
        return
    try:
        place = await app.rest.get_user_voice_state(server, person.id)
    except errors.NotFoundError:
        await context.respond("Join a voice channel first.")
        return
    await context.respond(
        f"From now on I record {person.mention}. I record only "
        "people who ask for it. Write /stop to end it."
    )
    files[person.id] = voices.VoiceFile(f"{person.id}.wav")
    if server not in tickets:
        tickets[server] = voice.Handshake(
            user_id=app.me.id,
            guild_id=server,
        )
    await app.gateway.update_voice_state(server, place.channel_id)


@app.command()
async def stop(context: interactions.Context) -> None:
    """Stop writing what you say into a file."""
    file = files.pop(context.user.id, None)
    if file is not None:
        file.close()
    if not files and context.guild_id is not None:
        await app.gateway.update_voice_state(context.guild_id, None)
    await context.respond("I do not record you any more.")


@app.listen()
async def on_state(event: events.VoiceStateUpdate) -> None:
    """Gets the first half of the ticket."""
    await enter(event)


@app.listen()
async def on_server(event: events.VoiceServerUpdate) -> None:
    """Gets the second half of the ticket."""
    await enter(event)


async def enter(
    event: events.VoiceStateUpdate | events.VoiceServerUpdate,
) -> None:
    """Listens to the call as soon as the ticket is complete."""
    if event.guild_id is None or event.guild_id not in tickets:
        return
    session = tickets[event.guild_id].feed(event)
    if session is None:
        return
    try:
        async with voice.VoiceClient(session) as call:
            async for packet in call:
                file = files.get(packet.user_id)
                if file is not None:
                    file.add(packet.opus)
    except errors.VoiceClosedError as error:
        print(error)


app.run()
```

Start it, join a voice channel, and write `/record`. Moon comes into the call. Say something, and write `/stop`. The file lies beside the program, and its name is your ID. Take it away before the next `/record`, because that writes over it. The bot does not notice when you leave the call, so do not forget the `/stop`.

Read `enter` from the end. `files.get(packet.user_id)` looks for the file of the person who speaks. Who has not asked for it has none, so the piece is thrown away in the same moment. Above that is the ticket from [Getting into a call](joining.md), complete when [`feed`][phobos.voice.Handshake.feed] returns something. `guild_id` is the ID of the server, because Discord's code calls a server a guild.

After the last `/stop`, the bot leaves. The terminal then says why the call is over:

```text
The call is over. Discord closed it with code 4014. The bot was moved or removed, or it left the channel, or its main gateway session is gone.
```

??? question "Ada has used `/record`, and then Ben joins the call. Does Moon record him?"

    No. Moon hears Ben, because the voice server sends his packets to everybody in the call. But his ID is not in `files`, so nothing of it is kept.

## What goes wrong

### ``phobos.voice needs the package pynacl. Install Phobos with its extra `voice`.``

You have Phobos without the part for calls. Install it with `[voice,audio]`, as on [the page about sound](sound.md#how-many-bytes-has-a-piece-of-your-own-sound).

### The file has only 44 bytes

That is the head of a WAV file without any sound. Moon has heard nothing from you. Is your microphone on, and is Moon in the same channel? Discord shows a green ring around you while you speak.

In a stage channel this does not work. Discord does not promise the second lock there, and Phobos throws away every sound without it.

### `The loop over the call is too slow. 5000 sounds are lost`

This is in the log. Your program needs too long for each packet. In the loop, do only what is quick. Do slow work, such as sending the file somewhere, after the call.

## What you know now

- Everybody in a call gets each voice alone. The app of the listener mixes them.
- A packet says only a number, such as 101. The message Speaking says who that is, and it can come later than the sound.
- A listener waits a moment for late packets, and Opus guesses those that never come.
- While nobody speaks, usually nothing comes. The program has to add the pauses.
- Whoever is in the call can record it. So ask before you do.

You know every part now. On the next page you put them together, without `phobos.voice`: [Build a voice client yourself](build-one.md).
