# Build a voice client yourself

On this page you write a program that joins a call and plays a tone to the people in it. It does not use `phobos.voice`. You build it in nine steps. Each step is a small program that runs and shows you something, and at the end almost all of it stands in one file.

You have met every part on the pages before. If a step is not clear, the link in it leads back.

--8<-- "state.md"

## What do you need?

- **A bot in a server of your own.** If you have none, [make one](../../tutorial/first-bot.md) first. In the voice channel, it needs the permissions **Connect** and **Speak**.
- **Its token in the terminal**, in `DISCORD_TOKEN`, as in [step 7 there](../../tutorial/first-bot.md#7-start-it).
- **Phobos with the extras `voice` and `audio`.** The command is on [the page about sound](sound.md#how-many-bytes-has-a-piece-of-your-own-sound).
- **An empty folder** inside [the folder of the course](sound.md#where-do-the-programs-go). The files of this page import each other, and some of them have the same names as files on the other pages.

You do not write everything yourself. These four do a part of the work:

| Package | What it does here |
| --- | --- |
| `aiohttp` | opens the voice gateway |
| `nacl` | closes the first lock |
| `davey` | does the mathematics of the second lock |
| `phobos` | brings the ticket, and cuts the tone into pieces |

Never write the mathematics of a lock yourself. A mistake in it shows no error: the sound arrives, everything looks fine, and a stranger can open the lock.

## 1. How does Moon ask for a place?

Over the gateway, as on [the page about joining](joining.md#how-does-moon-ask-for-a-place). Moon says where it wants to go, and then it waits for the two halves of the ticket.

The program needs two IDs: the one of your server and the one of a voice channel in it. Discord shows them only when you ask for it. Open your settings, and turn on **Developer Mode** under **Advanced**. Now a click with the right button on the server has the entry **Copy Server ID**, and one on the channel has **Copy Channel ID**. [Discord explains it with pictures](https://support.discord.com/hc/en-us/articles/206346498).

```python title="ticket.py"
"""Step 1: Moon asks for a place in a voice channel."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import os
from typing import NamedTuple

from phobos import events
from phobos import gateway
from phobos import intents

SERVER = 111  # Put the ID of your server here,
CHANNEL = 222  # and the ID of a voice channel in it.


class Ticket(NamedTuple):
    """Both halves. They open this one call, and no other."""

    state: events.VoiceStateUpdate
    server: events.VoiceServerUpdate


async def wait_for_both(discord: gateway.GatewayClient) -> Ticket:
    """Asks for a place, and waits until both halves are there."""
    moon, state, server = 0, None, None
    async for event in discord:
        if isinstance(event, events.Ready):
            moon = event.user.id
            await discord.update_voice_state(SERVER, CHANNEL)
        elif isinstance(event, events.VoiceStateUpdate):
            state = event if event.user_id == moon else state
        elif isinstance(event, events.VoiceServerUpdate):
            server = event if event.endpoint else None
        if state and server:
            return Ticket(state, server)
    raise ConnectionError("The gateway is closed.")


@contextlib.asynccontextmanager
async def join() -> AsyncGenerator[Ticket]:
    """Enters the channel, and leaves it at the end."""
    token = os.environ["DISCORD_TOKEN"]
    wanted = intents.Intents.GUILDS | intents.Intents.GUILD_VOICE_STATES
    async with gateway.GatewayClient(token, intents=wanted) as discord:
        ticket = await wait_for_both(discord)
        try:
            yield ticket
        finally:  # Also after an error, and after Ctrl+C.
            await discord.update_voice_state(SERVER, None)
            await asyncio.sleep(0.5)  # The message needs a moment.


async def main() -> None:
    """Shows the ticket."""
    async with join() as ticket:
        print("Moon has the ID", ticket.state.user_id)
        print("The voice server is", ticket.server.endpoint)
        print("The password is", ticket.server.token)


if __name__ == "__main__":
    asyncio.run(main())
```

Run it with `uv run ticket.py`:

```text
Moon has the ID 333
The voice server is voice-1234.discord.media:443
The password is Secret('***')
```

Your IDs are longer, and your voice server has another name. On this page, IDs and addresses are only examples.

- `wait_for_both` collects the halves. They come in any order, so it looks after each event whether both are there.
- `join` is used with `async with`. What stands before `yield` runs at the start, and what stands below `finally` runs at the end, also after an error. So Moon always leaves the channel.
- The password stays hidden when you print it. Only `.reveal()` returns it, and the next program needs that once.

Look at your server while the program runs. Moon appears in the channel for a moment, and goes again.

## 2. What does the voice server say?

Moon opens the voice gateway and shows its ticket. [These are the messages](joining.md#what-does-the-voice-server-ask) that it needs for that. `Opcode` gives a name to each number, so that you can read what happens:

```python title="greeting.py"
"""Step 2: Moon shows the ticket to the voice server."""

import asyncio
import enum
from typing import Any

import aiohttp

import ticket


class Opcode(enum.IntEnum):
    """What a message is about."""

    IDENTIFY = 0
    SELECT_PROTOCOL = 1
    READY = 2
    HEARTBEAT = 3
    SESSION_DESCRIPTION = 4
    SPEAKING = 5
    HEARTBEAT_ACK = 6
    HELLO = 8
    CLIENTS_CONNECT = 11
    CLIENT_DISCONNECT = 13
    PREPARE_TRANSITION = 21
    EXECUTE_TRANSITION = 22
    TRANSITION_READY = 23
    PREPARE_EPOCH = 24
    EXTERNAL_SENDER = 25
    KEY_PACKAGE = 26
    PROPOSALS = 27
    COMMIT_WELCOME = 28
    ANNOUNCE_COMMIT = 29
    WELCOME = 30


class Call:
    """The talk with the voice server, over the voice gateway."""

    def __init__(self, web: aiohttp.ClientWebSocketResponse) -> None:
        """Takes the open web socket."""
        self.web = web
        self.newest = -1  # The number of the newest message.
        self.early: list[tuple[int, Any]] = []

    async def say(self, opcode: Opcode, data: object) -> None:
        """Sends one message, as bytes or as JSON."""
        print("Moon says", opcode.name)
        if isinstance(data, bytes):
            await self.web.send_bytes(bytes([opcode]) + data)
        else:
            await self.web.send_json({"op": opcode, "d": data})

    async def greet(self, mine: ticket.Ticket) -> None:
        """Shows the ticket."""
        paper = {
            "server_id": str(mine.server.guild_id),
            "user_id": str(mine.state.user_id),
            "session_id": mine.state.session_id,
            "token": mine.server.token.reveal(),
            "max_dave_protocol_version": 1,
        }
        await self.say(Opcode.IDENTIFY, paper)

    async def hear(self) -> tuple[int, Any]:
        """Waits for the next message."""
        message = await self.web.receive()
        if message.type is aiohttp.WSMsgType.BINARY:
            self.newest = int.from_bytes(message.data[:2])
            opcode, data = message.data[2], message.data[3:]
        elif message.type is aiohttp.WSMsgType.TEXT:
            frame = message.json()
            self.newest = frame.get("seq", self.newest)
            opcode, data = frame["op"], frame["d"]
        else:
            code = self.web.close_code
            raise ConnectionError(f"The call is over. Code: {code}")
        name = Opcode(opcode).name if opcode in Opcode else opcode
        print("Moon hears", name)
        return opcode, data

    async def wait_for(self, wanted: Opcode) -> Any:
        """Waits for one message, and keeps the others for later."""
        while True:
            opcode, data = await self.hear()
            if opcode == wanted:
                return data
            self.early.append((opcode, data))


async def main() -> None:
    """Shows what the voice server answers."""
    async with (
        ticket.join() as mine,
        aiohttp.ClientSession() as http,
        http.ws_connect(f"wss://{mine.server.endpoint}/?v=8") as web,
    ):
        call = Call(web)
        hello = await call.wait_for(Opcode.HELLO)
        seconds = hello["heartbeat_interval"] / 1000
        print("  a heartbeat every", seconds, "seconds")
        await call.greet(mine)
        ready = await call.wait_for(Opcode.READY)
        print("  Moon's number:", ready["ssrc"])
        print("  the sound goes to:", ready["ip"], ready["port"])


if __name__ == "__main__":
    asyncio.run(main())
```

```text
Moon hears HELLO
  a heartbeat every 41.25 seconds
Moon says IDENTIFY
Moon hears READY
  Moon's number: 100
  the sound goes to: 198.51.100.20 50004
```

- The voice server speaks in two ways. Most messages are text in JSON. The messages of the second lock are plain bytes: two for the number of the message, one for the opcode, and then the content. `hear` understands both.
- Moon's number is 100 here, as on the other pages. Yours is another one.
- `newest` remembers the number of the last message. Moon needs it in the next step.
- `wait_for` waits for one kind of message. Others can come in between, and they are important too. So it puts them into `early`, and Moon reads them later.

??? question "Why does `greet` call `.reveal()`, and not the line that prints something?"

    The voice server has to get the real password, or it does not let Moon in. A terminal does not need it. People take pictures of their terminal and show them to others, so nothing secret should stand there.

## 3. How does Moon stay in the call?

With a heartbeat. The voice server has just said how often it wants to hear one, here every 41.25 seconds. If Moon says nothing for too long, the line is closed with the code 4009.

`beat` does this in a job of its own. `asyncio.TaskGroup` starts it beside everything else, and ends everything together when one job has an error:

```python title="heartbeat.py"
"""Step 3: Moon stays in the call."""

import asyncio
from collections.abc import AsyncGenerator
import contextlib
import time

import aiohttp

import greeting
import ticket


async def beat(call: greeting.Call, seconds: float) -> None:
    """Shows again and again that Moon is still there."""
    while True:
        await asyncio.sleep(seconds)
        sign = {"t": int(time.time() * 1000), "seq_ack": call.newest}
        await call.say(greeting.Opcode.HEARTBEAT, sign)


@contextlib.asynccontextmanager
async def connect(mine: ticket.Ticket) -> AsyncGenerator[greeting.Call]:
    """Greets the voice server, and stays connected."""
    async with (
        aiohttp.ClientSession() as http,
        http.ws_connect(f"wss://{mine.server.endpoint}/?v=8") as web,
        asyncio.TaskGroup() as jobs,
    ):
        call = greeting.Call(web)
        hello = await call.wait_for(greeting.Opcode.HELLO)
        seconds = hello["heartbeat_interval"] / 1000
        heart = jobs.create_task(beat(call, seconds))
        await call.greet(mine)
        yield call
        heart.cancel()


async def main() -> None:
    """Stays until somebody stops the program."""
    async with ticket.join() as mine, connect(mine) as call:
        while True:
            await call.hear()


if __name__ == "__main__":
    asyncio.run(main())
```

Let it run for a minute or two. In the first second, you see the greeting. After that, the two lines at the end come again and again:

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
Moon says HEARTBEAT
Moon hears HEARTBEAT_ACK
```

Moon stays in the channel until you press Ctrl+C. Then it leaves, and Python writes many lines. The last one is `KeyboardInterrupt`. That is right, because you have interrupted it.

`connect` is another function for `async with`. From now on, every program starts with these two: `ticket.join()` and `heartbeat.connect(mine)`.

## 4. Which address does the voice server see?

Now Moon opens the sound line, and asks for [its own address](joining.md#what-is-my-address). The question has 74 bytes, and so has the answer:

```python title="address.py"
"""Step 4: Moon finds out its own address."""

import asyncio
import socket
import struct

import greeting
import heartbeat
import ticket


async def find_address(
    line: socket.socket,
    who: int,
) -> tuple[str, int]:
    """Asks the voice server which address it sees."""
    line.send(struct.pack(">HHI64sH", 1, 70, who, b"", 0))
    loop = asyncio.get_running_loop()
    answer = await asyncio.wait_for(loop.sock_recv(line, 2048), 5)
    _, _, _, host, port = struct.unpack(">HHI64sH", answer)
    return host.rstrip(b"\0").decode(), port


async def main() -> None:
    """Compares the address inside with the one outside."""
    async with ticket.join() as mine, heartbeat.connect(mine) as call:
        ready = await call.wait_for(greeting.Opcode.READY)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            line.setblocking(False)
            line.connect((ready["ip"], ready["port"]))
            print("  this computer says:", *line.getsockname())
            address = await find_address(line, ready["ssrc"])
            print("  the voice server says:", *address)


if __name__ == "__main__":
    asyncio.run(main())
```

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
  this computer says: 192.168.0.12 51234
  the voice server says: 203.0.113.5 61000
```

At home, the two lines are different, because a router stands in between. On a rented computer they can be the same.

- `SOCK_DGRAM` is Python's name for UDP. `connect` sends nothing. It only says where all packets of this socket go.
- `setblocking(False)` is needed because `asyncio` does the waiting. Otherwise the whole program would stand still, and the heartbeat too.
- `asyncio.wait_for` waits for five seconds and then gives up, because a packet can get lost.

## 5. How does Moon close the first lock?

Moon tells the voice server the address and the way to lock, and gets the key. Then it can make its first packet. The sound in it is silence, the piece with 3 bytes:

```python title="key.py"
"""Step 5: Moon gets the key of the first lock."""

import asyncio
import socket
import struct

from nacl import secret

import address
import greeting
import heartbeat
import ticket

MODE = "aead_xchacha20_poly1305_rtpsize"
SILENCE = b"\xf8\xff\xfe"


class FirstLock:
    """Makes packets that only the voice server can open."""

    def __init__(self, key: bytes, who: int) -> None:
        """Starts with packet 0."""
        self.box = secret.Aead(key)
        self.who = who
        self.count = 0

    def close(self, sound: bytes) -> bytes:
        """Makes the next packet: header, locked sound, counter."""
        place = self.count % 2**16, self.count * 960 % 2**32
        header = struct.pack(">BBHII", 0x80, 0x78, *place, self.who)
        counter = self.count.to_bytes(4)
        self.count += 1
        locked = self.box.encrypt(sound, header, counter + bytes(20))
        return header + locked.ciphertext + counter


async def open_line(
    line: socket.socket,
    call: greeting.Call,
) -> FirstLock:
    """Brings the sound line to the voice server, and gets its key."""
    ready = await call.wait_for(greeting.Opcode.READY)
    line.setblocking(False)
    line.connect((ready["ip"], ready["port"]))
    host, port = await address.find_address(line, ready["ssrc"])
    place = {"address": host, "port": port, "mode": MODE}
    choice = {"protocol": "udp", "data": place}
    await call.say(greeting.Opcode.SELECT_PROTOCOL, choice)
    answer = await call.wait_for(greeting.Opcode.SESSION_DESCRIPTION)
    return FirstLock(bytes(answer["secret_key"]), ready["ssrc"])


async def main() -> None:
    """Shows a packet, but does not send it."""
    async with ticket.join() as mine, heartbeat.connect(mine) as call:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            lock = await open_line(line, call)
            packet = lock.close(SILENCE)
            print("  the header: ", packet[:12].hex(" "))
            print("  the sound:  ", packet[12:15].hex(" "))
            print("  the seal:   ", packet[15:31].hex(" "))
            print("  the counter:", packet[31:].hex(" "))


if __name__ == "__main__":
    asyncio.run(main())
```

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
Moon says SELECT_PROTOCOL
Moon hears SESSION_DESCRIPTION
  the header:  80 78 00 00 00 00 00 00 00 00 00 64
  the sound:   dc c0 9f
  the seal:    cc 45 67 2c 02 51 37 48 9b 3f 77 2d 6e 70 ab 93
  the counter: 00 00 00 00
```

You know all four parts. [The header](packets.md#how-does-adas-app-know-what-is-missing) ends with Moon's number. Here it is 100, and that is `64` [in hex](joining.md#how-do-you-read-these-bytes). The sound was `f8 ff fe`, and now it is locked. [The seal and the counter](locks.md) come behind it. Your bytes for the number, the sound and the seal are different, because the number and the key belong to one call.

- `close` makes all parts out of one number, `count`. It never says the same number twice, so no two packets are locked in the same way.
- XChaCha20 wants a counter of 24 bytes. Only 4 of them travel, and both sides fill up the rest with zeros.
- This packet stays at home. Nothing may leave before the second lock is ready.

## 6. How does Moon get into the group?

The second lock needs a secret that everybody in the call has, and Discord does not. [The page about locks](locks.md#how-does-a-whole-group-agree) shows how people agree on one: with padlocks, proposals and a welcome. `davey` does the mathematics. The program only tells it what has happened.

The voice server sends nine kinds of messages about this. When you join Moon, these come, and only one of the last two:

| Message | What it says | What Moon does |
| --- | --- | --- |
| `EXTERNAL_SENDER` | this is how you check my signature | remembers it |
| `CLIENTS_CONNECT` | these people are in the call | puts them on its list |
| `PROPOSALS` | let this person in | makes the next secret, and sends it |
| `WELCOME` | here is a parcel for you | opens it with its own key |
| `ANNOUNCE_COMMIT` | this secret was the first | takes it |

The other four come when the group changes later. Skip them when you read this for the first time. Discord calls such a change a transition, and gives it a number:

| Message | What it says | What Moon does |
| --- | --- | --- |
| `CLIENT_DISCONNECT` | this person has left | takes them off the list |
| `PREPARE_EPOCH` | the group is over, a new one begins | forgets its keys, and sends a new padlock |
| `PREPARE_TRANSITION` | get ready for a change | gets ready |
| `EXECUTE_TRANSITION` | change now | uses the new keys |

In the program, `handle` is the first table, and `handle_change` is the second one:

```python title="group.py"
"""Step 6: Moon shares the second lock with the others."""

import asyncio
import socket
from typing import Any

import davey

import greeting
import heartbeat
import key
import ticket


class Group:
    """The people in the call. They share the second lock."""

    def __init__(self, call: greeting.Call, moon: int) -> None:
        """Starts without keys."""
        self.call = call
        self.moon = moon
        self.people = {moon}
        self.dave = davey.DaveSession(1, moon, ticket.CHANNEL)

    async def follow(self) -> None:
        """Does what the messages ask for, as long as the call lasts."""
        await self.send_padlock()
        for opcode, data in self.call.early:
            await self.handle(opcode, data)
        while True:
            opcode, data = await self.call.hear()
            await self.handle(opcode, data)

    async def send_padlock(self) -> None:
        """Gives away an open padlock. Only Moon has its key."""
        padlock = self.dave.get_serialized_key_package()
        await self.call.say(greeting.Opcode.KEY_PACKAGE, padlock)

    async def handle(self, opcode: int, data: Any) -> None:
        """Does what one message asks for."""
        if opcode == greeting.Opcode.EXTERNAL_SENDER:
            self.dave.set_external_sender(data)
        elif opcode == greeting.Opcode.CLIENTS_CONNECT:
            self.people |= {int(person) for person in data["user_ids"]}
        elif opcode == greeting.Opcode.PROPOSALS:
            await self.answer(data)
        elif opcode == greeting.Opcode.WELCOME:
            self.dave.process_welcome(data[2:], [*self.people])
            await self.prepare(int.from_bytes(data[:2]))
        elif opcode == greeting.Opcode.ANNOUNCE_COMMIT:
            if self.dave.process_commit(data[2:]):
                await self.prepare(int.from_bytes(data[:2]))
        else:
            await self.handle_change(opcode, data)

    async def handle_change(self, opcode: int, data: Any) -> None:
        """Does the rest, which comes when the group changes."""
        if opcode == greeting.Opcode.CLIENT_DISCONNECT:
            self.people.discard(int(data["user_id"]))
        elif opcode == greeting.Opcode.PREPARE_EPOCH:
            if data["epoch"] == 1:  # Everybody starts over.
                self.dave.reinit(1, self.moon, ticket.CHANNEL)
                await self.send_padlock()
        elif opcode == greeting.Opcode.PREPARE_TRANSITION:
            version = data["protocol_version"]
            await self.prepare(data["transition_id"], version)
        elif opcode == greeting.Opcode.EXECUTE_TRANSITION:
            self.dave.execute_transition(data["transition_id"])

    async def answer(self, data: bytes) -> None:
        """Makes the next secret, for all who come and go."""
        kinds = davey.ProposalsOperationType
        kind = kinds.revoke if data[0] else kinds.append
        people = [*self.people]
        result = self.dave.process_proposals(kind, data[1:], people)
        if result is not None:
            both = result.commit + (result.welcome or b"")
            await self.call.say(greeting.Opcode.COMMIT_WELCOME, both)

    async def prepare(self, change: int, version: int = 1) -> None:
        """Gets the new keys ready, and says so."""
        self.dave.prepare_transition(change, version)
        if change:
            ready = {"transition_id": change}
            await self.call.say(greeting.Opcode.TRANSITION_READY, ready)


async def main() -> None:
    """Shows the code of the group, whenever it changes."""
    async with (
        ticket.join() as mine,
        heartbeat.connect(mine) as call,
        asyncio.TaskGroup() as jobs,
    ):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            await key.open_line(line, call)
            second = Group(call, mine.state.user_id)
            jobs.create_task(second.follow())
            shown = None
            while True:
                code = second.dave.voice_privacy_code
                if code != shown:
                    print("  the code of the group:", code)
                    shown = code
                await asyncio.sleep(0.1)


if __name__ == "__main__":
    asyncio.run(main())
```

Start it, and then join the channel yourself, with your own Discord:

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
Moon says SELECT_PROTOCOL
Moon hears SESSION_DESCRIPTION
Moon says KEY_PACKAGE
Moon hears EXTERNAL_SENDER
Moon hears CLIENTS_CONNECT
Moon hears PROPOSALS
Moon says COMMIT_WELCOME
Moon hears WELCOME
  the code of the group: 644400433270984158304727417753
```

The first seven lines come at once. Then Moon waits, because it is alone. The rest comes when you join.

At the end you may see `ANNOUNCE_COMMIT` in the place of `WELCOME`. Moon and your app both make a secret, and the first one wins. If Moon's was first, it is announced. If yours was first, Moon gets a parcel from you.

You may also see more lines: a heartbeat now and then, `SPEAKING` when somebody talks, or only a number, when `Opcode` has no name for it. Moon does not need these messages here, so it does nothing with them.

The last line is made from the secret of the group. Your app can show the same number: it is the **Voice Privacy Code**, in the details of the call. [Discord says where to find it](https://support.discord.com/hc/en-us/articles/25968222946071). The app shows it in groups of five digits. If the two are the same, then Moon and you share one secret, and nobody stands in between.

- `people` is important. `davey` lets nobody into the group who is not on this list. So nobody gets in whom the voice server has not announced.
- `follow` first reads what has come too early, and then what comes now. It never ends, so it is a job of its own.
- `answer` makes the next secret. The first byte tells it whether the voice server makes a proposal or takes one back.
- `prepare` gets the number of the change, which stands in the first two bytes. It is 0 when the group is new, and then the keys count at once. For any other number, Moon says that it is ready, and waits for the others.

??? question "What do you see when a friend joins too, and what when both of you leave?"

    With each person who comes or goes, there is a new secret, so there is a new code. When both of you have left, the code is `None`. Moon is alone, and there is no group any more.

## 7. What does Moon play?

A tone of 440 Hz. You have [made it before](sound.md#can-you-make-a-sound-without-a-microphone), and here it is once more in one short program. `audio.open_file` cuts it into pieces of 20 milliseconds:

```python title="song.py"
"""Step 7: Moon gets its song."""

import asyncio
import math
import struct
import wave

from phobos import audio

SECONDS = 5


def write_tone() -> None:
    """Writes the A of an orchestra into tone.wav."""
    with wave.open("tone.wav", "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(48_000)
        for index in range(SECONDS * 48_000):
            height = math.sin(2 * math.pi * 440 * index / 48_000)
            number = round(4000 * height)
            file.writeframesraw(struct.pack("<h", number))


async def main() -> None:
    """Shows what Moon is going to send."""
    write_tone()
    pieces = [piece async for piece in audio.open_file("tone.wav")]
    print("Pieces:", len(pieces))
    print("The first one begins with", pieces[0][:8].hex(" "))


if __name__ == "__main__":
    asyncio.run(main())
```

```text
Pieces: 251
The first one begins with fc 7e 02 99 e7 f9 ec f5
```

Now there is a file `tone.wav` beside your programs. Five seconds are 250 pieces, and one more comes from Opus itself. This step needs no Discord.

You can take another sound later. Give your own file to `audio.open_file`, for example an MP3.

## 8. How does the tone get to the others?

Everything is there: a line, two locks and 251 pieces. Now Moon does three things at the same time:

<figure class="diagram">
--8<-- "docs/assets/diagrams/build-parts.svg"
</figure>

The heart is `beat` from step 3, and the ears are `follow` from step 6. The song is new:

```python title="play.py"
"""Step 8: Moon plays its song."""

import asyncio
import socket
import time

import greeting
import group
import heartbeat
import key
from phobos import audio
import ticket


async def play(
    line: socket.socket,
    first: key.FirstLock,
    second: group.Group,
) -> None:
    """Sends one piece every 20 milliseconds."""
    pieces = [piece async for piece in audio.open_file("tone.wav")]
    speaking = {"speaking": 1, "delay": 0, "ssrc": first.who}
    await second.call.say(greeting.Opcode.SPEAKING, speaking)
    due = time.monotonic()
    for piece in pieces:
        while not second.dave.can_encrypt:  # Moon is alone.
            await asyncio.sleep(0.1)
            due = time.monotonic()
        line.send(first.close(second.dave.encrypt_opus(piece)))
        due += 0.02
        await asyncio.sleep(due - time.monotonic())


async def main() -> None:
    """Plays the song to everybody in the call."""
    async with (
        ticket.join() as mine,
        heartbeat.connect(mine) as call,
        asyncio.TaskGroup() as jobs,
    ):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            first = await key.open_line(line, call)
            second = group.Group(call, mine.state.user_id)
            ears = jobs.create_task(second.follow())
            await play(line, first, second)
            ears.cancel()


if __name__ == "__main__":
    asyncio.run(main())
```

Start it, and join the channel. You hear the tone for five seconds. This is how it begins:

<audio controls preload="none" aria-label="A clean, even tone of 440 Hz" src="../../assets/sounds/tone.mp3"></audio>

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
Moon says SELECT_PROTOCOL
Moon hears SESSION_DESCRIPTION
Moon says KEY_PACKAGE
Moon hears EXTERNAL_SENDER
Moon says SPEAKING
Moon hears CLIENTS_CONNECT
Moon hears PROPOSALS
Moon says COMMIT_WELCOME
Moon hears WELCOME
```

Everything important happens in one line, `line.send(...)`. Read it from the inside to the outside: `encrypt_opus` closes the second lock around the piece, `close` puts the first lock around that, and `send` lets the packet go.

- `due` is [the beat](packets.md#why-does-moon-need-a-clock). It grows by exactly 0.02 seconds, so small delays do not add up.
- `can_encrypt` is false as long as Moon is alone. Then the song waits, and the clock starts again when somebody comes.
- `ears.cancel()` ends the job that listens. Without this line, the program would never end.

??? question "What happens if you take `encrypt_opus` away, and send the piece with only the first lock?"

    Then nobody hears a tone. The voice server passes the packet on, but the apps of the others expect the second lock and find none. And if somebody did play it, Discord could have listened too. So Moon sends nothing before it has the keys.

## 9. How does Moon say goodbye?

The song just stops, and that is not polite. [Opus would guess](packets.md#why-does-a-song-end-with-silence) how it goes on. So Moon sends five silent pieces, and says that it does not speak any more.

Put this in the place of `play` in `play.py`. Only the marked lines are new:

```python hl_lines="11 18 19"
async def play(
    line: socket.socket,
    first: key.FirstLock,
    second: group.Group,
) -> None:
    """Sends one piece every 20 milliseconds."""
    pieces = [piece async for piece in audio.open_file("tone.wav")]
    speaking = {"speaking": 1, "delay": 0, "ssrc": first.who}
    await second.call.say(greeting.Opcode.SPEAKING, speaking)
    due = time.monotonic()
    for piece in pieces + 5 * [key.SILENCE]:
        while not second.dave.can_encrypt:  # Moon is alone.
            await asyncio.sleep(0.1)
            due = time.monotonic()
        line.send(first.close(second.dave.encrypt_opus(piece)))
        due += 0.02
        await asyncio.sleep(due - time.monotonic())
    finished = speaking | {"speaking": 0}
    await second.call.say(greeting.Opcode.SPEAKING, finished)
```

One thing is special here. `davey` does not close the second lock around a silent piece, so these five leave with the first lock only. Everybody knows their 3 bytes anyway, so they give nothing away.

The rest of the goodbye is there already. When `async with` ends, `connect` stops the heart and closes the voice gateway, and `join` leaves the channel. This also happens when you press Ctrl+C in the middle of the song. Only the silent pieces do not leave then.

This is the whole client. It is 281 lines long, and a quarter of them are empty or explain something. You have seen every line of it. Only the names of the files are gone: `greeting.Opcode` is just `Opcode` now. It needs `ticket.py` and `tone.wav` beside it.

??? note "moon.py, the whole client"

    ```python title="moon.py"
    """Moon joins a call and plays a tone, without phobos.voice."""

    import asyncio
    from collections.abc import AsyncGenerator
    import contextlib
    import enum
    import socket
    import struct
    import time
    from typing import Any

    import aiohttp
    import davey
    from nacl import secret

    from phobos import audio
    import ticket

    MODE = "aead_xchacha20_poly1305_rtpsize"
    SILENCE = b"\xf8\xff\xfe"


    class Opcode(enum.IntEnum):
        """What a message is about."""

        IDENTIFY = 0
        SELECT_PROTOCOL = 1
        READY = 2
        HEARTBEAT = 3
        SESSION_DESCRIPTION = 4
        SPEAKING = 5
        HEARTBEAT_ACK = 6
        HELLO = 8
        CLIENTS_CONNECT = 11
        CLIENT_DISCONNECT = 13
        PREPARE_TRANSITION = 21
        EXECUTE_TRANSITION = 22
        TRANSITION_READY = 23
        PREPARE_EPOCH = 24
        EXTERNAL_SENDER = 25
        KEY_PACKAGE = 26
        PROPOSALS = 27
        COMMIT_WELCOME = 28
        ANNOUNCE_COMMIT = 29
        WELCOME = 30


    class Call:
        """The talk with the voice server, over the voice gateway."""

        def __init__(self, web: aiohttp.ClientWebSocketResponse) -> None:
            """Takes the open web socket."""
            self.web = web
            self.newest = -1  # The number of the newest message.
            self.early: list[tuple[int, Any]] = []

        async def say(self, opcode: Opcode, data: object) -> None:
            """Sends one message, as bytes or as JSON."""
            print("Moon says", opcode.name)
            if isinstance(data, bytes):
                await self.web.send_bytes(bytes([opcode]) + data)
            else:
                await self.web.send_json({"op": opcode, "d": data})

        async def greet(self, mine: ticket.Ticket) -> None:
            """Shows the ticket."""
            paper = {
                "server_id": str(mine.server.guild_id),
                "user_id": str(mine.state.user_id),
                "session_id": mine.state.session_id,
                "token": mine.server.token.reveal(),
                "max_dave_protocol_version": 1,
            }
            await self.say(Opcode.IDENTIFY, paper)

        async def hear(self) -> tuple[int, Any]:
            """Waits for the next message."""
            message = await self.web.receive()
            if message.type is aiohttp.WSMsgType.BINARY:
                self.newest = int.from_bytes(message.data[:2])
                opcode, data = message.data[2], message.data[3:]
            elif message.type is aiohttp.WSMsgType.TEXT:
                frame = message.json()
                self.newest = frame.get("seq", self.newest)
                opcode, data = frame["op"], frame["d"]
            else:
                code = self.web.close_code
                raise ConnectionError(f"The call is over. Code: {code}")
            name = Opcode(opcode).name if opcode in Opcode else opcode
            print("Moon hears", name)
            return opcode, data

        async def wait_for(self, wanted: Opcode) -> Any:
            """Waits for one message, and keeps the others for later."""
            while True:
                opcode, data = await self.hear()
                if opcode == wanted:
                    return data
                self.early.append((opcode, data))


    async def beat(call: Call, seconds: float) -> None:
        """Shows again and again that Moon is still there."""
        while True:
            await asyncio.sleep(seconds)
            sign = {"t": int(time.time() * 1000), "seq_ack": call.newest}
            await call.say(Opcode.HEARTBEAT, sign)


    @contextlib.asynccontextmanager
    async def connect(mine: ticket.Ticket) -> AsyncGenerator[Call]:
        """Greets the voice server, and stays connected."""
        async with (
            aiohttp.ClientSession() as http,
            http.ws_connect(f"wss://{mine.server.endpoint}/?v=8") as web,
            asyncio.TaskGroup() as jobs,
        ):
            call = Call(web)
            hello = await call.wait_for(Opcode.HELLO)
            seconds = hello["heartbeat_interval"] / 1000
            heart = jobs.create_task(beat(call, seconds))
            await call.greet(mine)
            yield call
            heart.cancel()


    async def find_address(
        line: socket.socket,
        who: int,
    ) -> tuple[str, int]:
        """Asks the voice server which address it sees."""
        line.send(struct.pack(">HHI64sH", 1, 70, who, b"", 0))
        loop = asyncio.get_running_loop()
        answer = await asyncio.wait_for(loop.sock_recv(line, 2048), 5)
        _, _, _, host, port = struct.unpack(">HHI64sH", answer)
        return host.rstrip(b"\0").decode(), port


    class FirstLock:
        """Makes packets that only the voice server can open."""

        def __init__(self, key: bytes, who: int) -> None:
            """Starts with packet 0."""
            self.box = secret.Aead(key)
            self.who = who
            self.count = 0

        def close(self, sound: bytes) -> bytes:
            """Makes the next packet: header, locked sound, counter."""
            place = self.count % 2**16, self.count * 960 % 2**32
            header = struct.pack(">BBHII", 0x80, 0x78, *place, self.who)
            counter = self.count.to_bytes(4)
            self.count += 1
            locked = self.box.encrypt(sound, header, counter + bytes(20))
            return header + locked.ciphertext + counter


    async def open_line(line: socket.socket, call: Call) -> FirstLock:
        """Brings the sound line to the voice server, and gets its key."""
        ready = await call.wait_for(Opcode.READY)
        line.setblocking(False)
        line.connect((ready["ip"], ready["port"]))
        host, port = await find_address(line, ready["ssrc"])
        place = {"address": host, "port": port, "mode": MODE}
        choice = {"protocol": "udp", "data": place}
        await call.say(Opcode.SELECT_PROTOCOL, choice)
        answer = await call.wait_for(Opcode.SESSION_DESCRIPTION)
        return FirstLock(bytes(answer["secret_key"]), ready["ssrc"])


    class Group:
        """The people in the call. They share the second lock."""

        def __init__(self, call: Call, moon: int) -> None:
            """Starts without keys."""
            self.call = call
            self.moon = moon
            self.people = {moon}
            self.dave = davey.DaveSession(1, moon, ticket.CHANNEL)

        async def follow(self) -> None:
            """Does what the messages ask for, as long as the call lasts."""
            await self.send_padlock()
            for opcode, data in self.call.early:
                await self.handle(opcode, data)
            while True:
                opcode, data = await self.call.hear()
                await self.handle(opcode, data)

        async def send_padlock(self) -> None:
            """Gives away an open padlock. Only Moon has its key."""
            padlock = self.dave.get_serialized_key_package()
            await self.call.say(Opcode.KEY_PACKAGE, padlock)

        async def handle(self, opcode: int, data: Any) -> None:
            """Does what one message asks for."""
            if opcode == Opcode.EXTERNAL_SENDER:
                self.dave.set_external_sender(data)
            elif opcode == Opcode.CLIENTS_CONNECT:
                self.people |= {int(person) for person in data["user_ids"]}
            elif opcode == Opcode.PROPOSALS:
                await self.answer(data)
            elif opcode == Opcode.WELCOME:
                self.dave.process_welcome(data[2:], [*self.people])
                await self.prepare(int.from_bytes(data[:2]))
            elif opcode == Opcode.ANNOUNCE_COMMIT:
                if self.dave.process_commit(data[2:]):
                    await self.prepare(int.from_bytes(data[:2]))
            else:
                await self.handle_change(opcode, data)

        async def handle_change(self, opcode: int, data: Any) -> None:
            """Does the rest, which comes when the group changes."""
            if opcode == Opcode.CLIENT_DISCONNECT:
                self.people.discard(int(data["user_id"]))
            elif opcode == Opcode.PREPARE_EPOCH:
                if data["epoch"] == 1:  # Everybody starts over.
                    self.dave.reinit(1, self.moon, ticket.CHANNEL)
                    await self.send_padlock()
            elif opcode == Opcode.PREPARE_TRANSITION:
                version = data["protocol_version"]
                await self.prepare(data["transition_id"], version)
            elif opcode == Opcode.EXECUTE_TRANSITION:
                self.dave.execute_transition(data["transition_id"])

        async def answer(self, data: bytes) -> None:
            """Makes the next secret, for all who come and go."""
            kinds = davey.ProposalsOperationType
            kind = kinds.revoke if data[0] else kinds.append
            people = [*self.people]
            result = self.dave.process_proposals(kind, data[1:], people)
            if result is not None:
                both = result.commit + (result.welcome or b"")
                await self.call.say(Opcode.COMMIT_WELCOME, both)

        async def prepare(self, change: int, version: int = 1) -> None:
            """Gets the new keys ready, and says so."""
            self.dave.prepare_transition(change, version)
            if change:
                ready = {"transition_id": change}
                await self.call.say(Opcode.TRANSITION_READY, ready)


    async def play(
        line: socket.socket,
        first: FirstLock,
        second: Group,
    ) -> None:
        """Sends one piece every 20 milliseconds."""
        pieces = [piece async for piece in audio.open_file("tone.wav")]
        speaking = {"speaking": 1, "delay": 0, "ssrc": first.who}
        await second.call.say(Opcode.SPEAKING, speaking)
        due = time.monotonic()
        for piece in pieces + 5 * [SILENCE]:
            while not second.dave.can_encrypt:  # Moon is alone.
                await asyncio.sleep(0.1)
                due = time.monotonic()
            line.send(first.close(second.dave.encrypt_opus(piece)))
            due += 0.02
            await asyncio.sleep(due - time.monotonic())
        finished = speaking | {"speaking": 0}
        await second.call.say(Opcode.SPEAKING, finished)


    async def main() -> None:
        """Plays the song to everybody in the call."""
        async with (
            ticket.join() as mine,
            connect(mine) as call,
            asyncio.TaskGroup() as jobs,
        ):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
                first = await open_line(line, call)
                second = Group(call, mine.state.user_id)
                ears = jobs.create_task(second.follow())
                await play(line, first, second)
                ears.cancel()


    if __name__ == "__main__":
        asyncio.run(main())
    ```

Run it, and join the channel:

```text
Moon hears HELLO
Moon says IDENTIFY
Moon hears READY
Moon says SELECT_PROTOCOL
Moon hears SESSION_DESCRIPTION
Moon says KEY_PACKAGE
Moon hears EXTERNAL_SENDER
Moon says SPEAKING
Moon hears CLIENTS_CONNECT
Moon hears PROPOSALS
Moon says COMMIT_WELCOME
Moon hears WELCOME
Moon says SPEAKING
```

This is a voice client, and you have built it.

## What can it not do?

It works as long as nothing goes wrong. Here is what is missing, and what [`voice.VoiceClient`][phobos.voice.VoiceClient] does about it:

| Your client | `phobos.voice` |
| --- | --- |
| asks once for its address | asks up to ten times, because a packet can get lost |
| shares one loop with the rest of the program, so a slow command makes a hole in the song | has a thread of its own for each call |
| never looks whether its heartbeats get an answer | leaves a line that is dead, and says so |
| has to give up when it cannot use a message about the group | asks the voice server for a new start |
| sends nothing while it is silent, so a router can forget the way | sends a small packet every 5 seconds |
| knows one way to lock | takes AES when the voice server and your computer can do it, and XChaCha20 otherwise |
| hears nobody | gives you [the voice of each person](listening.md) |
| plays one file, and ends | plays one sound after another, and can stop in the middle |

One thing is missing in both. When the line breaks, neither of them goes on in the same call. A bot has to ask for a new ticket.

So take your own client to look inside and to try things. For a bot that others use, take `phobos.voice`. [The guide about voice](../../guides/voice.md) shows how.

## What goes wrong

Some of these errors stand at the end of a long text with `ExceptionGroup` in it. That comes from the jobs that run at the same time. Read only the last lines, because the real error is there.

### `KeyError: 'DISCORD_TOKEN'`

This terminal does not know your token. Give it [once more](../../tutorial/first-bot.md#7-start-it), because each new terminal starts without it.

### Nothing happens after the start

Moon waits for a ticket that does not come. Look at the two IDs in `ticket.py`, and whether the bot is in this server. A channel can also be [full, or closed for the bot](joining.md#discord-did-not-let-the-bot-into-the-channel-222-within-10-seconds-and-it-never-says-why).

### `TimeoutError`

If the lines above it name `find_address`, nobody has answered on the sound line. A firewall may block UDP. Try another network. It can also be bad luck, because this client asks only once.

### `ConnectionError: The call is over. Code: 4014`

Somebody has thrown Moon out of the channel, or its gateway is closed. Other codes have other reasons: 4006 means that the ticket is too old, and 4009 means that no heartbeat came.

### `FileNotFoundError: [Errno 2] No such file or directory: 'file:tone.wav'`

Run `song.py` first, in the same folder.

### `ModuleNotFoundError: No module named 'davey'`

Phobos is there, but without its extra `voice`. The command is on [the page about sound](sound.md#how-many-bytes-has-a-piece-of-your-own-sound).

### Moon is in the call, and you hear nothing

Look for a line with `WELCOME` or `ANNOUNCE_COMMIT`. If there is none, Moon has no group. Then it is alone in its channel, or this is a Stage channel, which has no second lock. If there is one, look whether the bot has the permission **Speak**, and whether you have muted it.

--8<-- "help.md"

## What you know now

- A voice client is a ticket, two connections, two locks and a clock.
- Three jobs run at the same time: the heart, the ears and the song.
- For each piece of sound, the order is the same: the second lock around the piece, and the first lock around both.
- Without a group there are no keys, and without keys nothing leaves.

That was the last page of this course. Now nothing in a call is a mystery any more. If you want to see how the same ideas look in a library that many bots can use, read [the code of `phobos.voice`](https://github.com/artyyykiwi/phobos/tree/main/src/phobos/voice).
