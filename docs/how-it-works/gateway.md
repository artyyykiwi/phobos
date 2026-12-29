# The gateway

Somebody writes a message in your server, and a moment later your bot knows it. The bot did not ask. Discord told it, over a line that stays open all day. This line is the gateway. On this page you follow it from the first byte on, and at the end you write a small gateway client yourself, without Phobos.

You do not need any of this to write a bot. But when you know it, the log of your bot and most of its errors explain themselves.

## Why a line that stays open

A normal web page works with questions. Your browser asks for a page, the server answers, and that was it. The server can never speak first. This is HTTP, and your bot uses it too, whenever it wants something from Discord: send a message, make a role. That way is called REST, and it has [its own page](rest.md).

For news, questions are a bad way. Your bot would have to ask "Is there a new message?" for every channel, every second, and nearly every answer would be "No". It would be slow, and a lot of work for both sides.

So Discord uses a WebSocket for news. A WebSocket starts as a normal question over HTTPS. It says: "Let us keep this line open." The server agrees. From then on, both sides can send something at any time, until one of them closes the line. It is encrypted like every other `https://` page. The address starts with `wss://`, and the second `s` stands for secure.

So a bot has two ways to Discord, and each has its job:

| | The gateway | REST |
| --- | --- | --- |
| Who speaks first | Discord | your bot |
| For | what happens: messages, clicks, new members | what the bot wants: send, change, delete |
| How long | one line, open all day | one question, one answer |

## The life of a connection

This is the whole gateway on one picture. Time goes from top to bottom, and the rest of the page explains each arrow.

<figure class="diagram">
--8<-- "docs/assets/diagrams/connection.svg"
</figure>

## The address

The program on your side is called a client. It connects to this address:

```text
wss://gateway.discord.gg/?v=10&encoding=json&compress=zlib-stream
```

What stands behind the `?` says how the client wants to talk:

| Part | Meaning | Choices |
| --- | --- | --- |
| `v` | the version of Discord's API, the rules for talking to it | `10` is the newest |
| `encoding` | how the data is written | `json`, which is text, or `etf`, a format from the language Erlang |
| `compress` | how the data is packed. Without it, nothing is packed | `zlib-stream` or `zstd-stream` |

Where does the address come from? Discord tells it when a program calls `GET /gateway/bot`, together with some numbers for big bots. In Phobos that call is [`rest.get_gateway_bot`][phobos.restful.RESTClient.get_gateway_bot]. Phobos does not make it by itself. It knows `wss://gateway.discord.gg` already, and it always asks for version 10, for JSON and for `zlib-stream`.

## Frames

Everything on the line travels in packets of JSON. JSON is a way to write data as text, and many programs use it. Discord calls these packets payloads or events. This page calls them frames, because an event is only one kind of them. Every frame looks the same from outside:

```json
{
  "op": 0,
  "d": {
    "id": "1100000000000000300",
    "channel_id": "1100000000000000200",
    "author": {"id": "1100000000000000100", "username": "ada"},
    "content": "hello"
  },
  "s": 42,
  "t": "MESSAGE_CREATE"
}
```

This one says that `ada` has written `hello`. A real one has more fields inside of `d`.

| Field | Name | What it is |
| --- | --- | --- |
| `op` | opcode | a number that says what the frame is for |
| `d` | data | the content. It looks different for every kind of frame |
| `s` | sequence | the number of this event |
| `t` | type | the name of this event |

Only events have a number and a name. In all other frames, `s` and `t` are `null`, so the examples below leave them out.

### All opcodes

| Opcode | Who sends it | What for |
| --- | --- | --- |
| 0 Dispatch | Discord | an event: something has happened |
| 1 Heartbeat | both | "Are you still there?" |
| 2 Identify | bot | "This is who I am", with the token |
| 3 Presence Update | bot | changes the bot's status and what it "plays" |
| 4 Voice State Update | bot | joins, changes or leaves a voice channel |
| 6 Resume | bot | "I was here before. Let me go on after the break" |
| 7 Reconnect | Discord | "Please connect again" |
| 8 Request Guild Members | bot | asks for the members of a server |
| 9 Invalid Session | Discord | "No, that does not work", mostly as the answer to 2 or 6 |
| 10 Hello | Discord | the first frame on a new line |
| 11 Heartbeat ACK | Discord | the answer to a heartbeat |
| 31 Request Soundboard Sounds | bot | asks for the sounds of some servers |
| 43 Request Channel Info | bot | asks what the voice channels of a server show |

There is no 5, and nothing between 11 and 31. Discord can add new numbers at any time, so a client skips what it does not know. Phobos does that too.

Nearly everything that you will ever see is opcode 0. The other numbers keep the line alive, or they are wishes of the bot. In Phobos, those wishes are methods of `app.gateway`, such as [`update_presence`][phobos.gateway.GatewayClient.update_presence].

## Hello and the heartbeat

When the line is open, Discord speaks first:

```json
{"op": 10, "d": {"heartbeat_interval": 45000}}
```

This is Hello. It has one important number: how many milliseconds may lie between two heartbeats, here 45 seconds. A heartbeat is a tiny frame that the bot sends again and again:

```json
{"op": 1, "d": 42}
```

The `42` is the number of the last event that arrived. If no event has arrived yet, it is `null`. Discord answers at once with a Heartbeat ACK. ACK is short for acknowledge, which means "I got it":

```json
{"op": 11}
```

### Why it is needed

A line can be dead, and nobody notices. Somebody pulls the plug of your router, or your laptop sleeps. No goodbye goes out, because nothing goes out any more. The other end still waits, and for a program, "nothing happens" and "the line is dead" look the same.

The heartbeat tells them apart, for both sides:

- If no heartbeat comes, Discord closes the line.
- If no answer comes until the next heartbeat, the bot knows that the line is dead. It closes the line and connects again. A line that looks open and is dead is often called a zombie.

Discord can also ask for a heartbeat. Then it sends opcode 1 itself, and the bot answers with a heartbeat at once, without waiting for the next one.

### Why the first one waits for a random time

The client does not wait 45 seconds for its first heartbeat. It takes a random number between 0 and 1 and multiplies the 45 seconds by it. With 0.3, the first heartbeat goes out after 13.5 seconds. From then on, there is one every 45 seconds.

Think of a day on which a big server at Discord restarts. A million clients come back in the same second. If each of them waited exactly 45 seconds, Discord would get a million heartbeats in one second, then none for 44 seconds, then a million again. Because of the random number, they are spread over the whole time.

## Identify: who are you?

After Hello, Discord still does not know who called. So the bot introduces itself:

```json
{
  "op": 2,
  "d": {
    "token": "the token of the bot",
    "intents": 513,
    "properties": {"os": "linux", "browser": "phobos", "device": "phobos"},
    "shard": [0, 1]
  }
}
```

| Field | What it is |
| --- | --- |
| `token` | the password of the bot |
| `intents` | which kinds of events the bot wants, as one number |
| `properties` | the system, and the name of the library, here Phobos |
| `shard` | optional. For bots with several connections, see [Shards](sharding.md) |
| `presence` | optional. The status and the activity that people see from the start |
| `large_threshold` | optional, from 50 to 250. Matters only with the intent `GUILD_PRESENCES`: in a server with more members, Discord leaves out people who are offline, unless they have a role or a nickname |
| `compress` | optional. Packs single frames. It does not go together with `compress` in the address |
| `capabilities` | optional. Turns on new behavior. At the moment there is none to turn on |

Phobos sends the first three always, `shard` and `presence` only if you have chosen them, and never the last three.

With Identify, a session starts. A session is what Discord remembers about your bot: who it is, what it wants to hear, and which events it has got already. It lasts as long as the bot is connected, and some minutes longer.

### Why the intents are one number

Each intent is one switch. Computers like to put switches side by side into one number: the first switch counts 1, the next one 2, then 4, 8, 16 and so on. `GUILDS` stands for the events about your servers, because a server is called a guild in Discord's code. It is the first switch, so it counts 1. `GUILD_MESSAGES` is the tenth, so it counts 512. Both together are 513. In Python, `|` puts them together:

```python
wanted = intents.Intents.GUILDS | intents.Intents.GUILD_MESSAGES
print(int(wanted))  # 513
```

Discord sends only the events of the intents that you have named. For all others you see nothing, and also no error. Three of them are privileged: `GUILD_MEMBERS`, `GUILD_PRESENCES` and `MESSAGE_CONTENT`. If they are not turned on in the [Developer Portal](https://discord.com/developers/applications), the website where you made your bot, Discord closes the line. [The guide to intents](../guides/intents.md) says which one you need for what.

## Ready, and then your servers

If the token is right, Discord answers with the first event. Its name is `READY`:

```json
{
  "op": 0,
  "d": {
    "v": 10,
    "user": {"id": "1100000000000000001", "username": "kiwi", "bot": true},
    "guilds": [
      {"id": "1100000000000000010", "unavailable": true},
      {"id": "1100000000000000011", "unavailable": true}
    ],
    "session_id": "a1b2c3",
    "resume_gateway_url": "wss://gateway-example.discord.gg",
    "application": {"id": "1100000000000000001", "flags": 0}
  },
  "s": 1,
  "t": "READY"
}
```

Now the bot is online. It knows its own name, and it has two things for later: `session_id` and `resume_gateway_url`. They help when the line breaks, and [the next page](sessions.md) is about that.

`guilds` is the list of your servers. But look: there is only an ID and `"unavailable": true`. No name, no channels, no roles.

Imagine a bot in 2,000 servers. With all channels and roles of all of them, `READY` would be huge, and the bot would wait a long time for its first event. So Discord sends the list first, and then every server by itself, as soon as it is loaded. Each comes as an event called `GUILD_CREATE`, with the name, the channels, the roles and more.

The members are mostly missing. Without the intent `GUILD_PRESENCES`, and always in a server with more than 75,000 members, Discord sends only the bot itself and the people who are in a voice channel. A program can ask for the others with [`request_guild_members`][phobos.gateway.GatewayClient.request_guild_members]. In a bot, [the cache](../guides/cache.md#the-people-of-a-server) does that for you: `bot.Bot(cache=cache.Cache(members=True))`. To get all of them, your bot needs the intent `GUILD_MEMBERS`.

The name `GUILD_CREATE` is a bit confusing, because no server was created. It means "this server is there now". There are three reasons for it:

1. The bot has just connected.
2. The bot was added to a new server.
3. The server was away, because a part of Discord was broken, and it is back.

This means for your code: in a handler for [`events.Ready`][phobos.events.Ready], the servers are still empty. [`bot.Started`][phobos.bot.Started] comes once, when all of them are there. If you need their names or channels, let a [cache](../guides/cache.md) remember them, or listen to [`events.GuildCreate`][phobos.events.GuildCreate] instead:

```python
@app.listen()
async def on_server(event: events.GuildCreate) -> None:
    if not event.unavailable:
        print(event.name, "has", event.member_count, "members")
```

`GUILD_CREATE` needs the intent `GUILDS`. Its opposite is `GUILD_DELETE`. It comes when the bot has left a server, and also, with `"unavailable": true`, when Discord has lost the server for a while. Then the bot is still in it. In Phobos, [`event.is_outage`][phobos.events.GuildDelete.is_outage] tells you which of the two it is.

## Events and their numbers

From now on, events come whenever something happens. Discord gives each one a number, and a later event has a bigger one. The bot remembers the last number. It sends it with every heartbeat, and it needs it after a break to say "I have everything up to 42".

Phobos turns each event into an object. The name decides which class it gets: `MESSAGE_CREATE` becomes [`events.MessageCreate`][phobos.events.MessageCreate], and `TYPING_START` becomes [`events.TypingStart`][phobos.events.TypingStart]. If Discord invents an event that Phobos does not know yet, you get an [`events.UnknownEvent`][phobos.events.UnknownEvent] with its name and its JSON. [Inside Phobos](phobos-inside.md) follows an event from here to your function.

## Compression

JSON is easy to read, but it wastes space. `"channel_id"` stands in nearly every frame. So Discord can pack what it sends. With `zlib-stream`, both sides keep one memory for the whole connection. What was there before does not have to be sent again. You can try it, because Python has zlib too:

```python
packer = zlib.compressobj()
for text in ("hello", "hello again", "bye"):
    frame = json.dumps({"op": 0, "d": {"channel_id": "2", "content": text}})
    packed = packer.compress(frame.encode())
    packed += packer.flush(zlib.Z_SYNC_FLUSH)
    print(len(frame), "bytes become", len(packed))
```

```text
55 bytes become 56
61 bytes become 17
53 bytes become 13
```

The first frame does not get smaller, because the memory is still empty. The others do.

There are two costs. A client has to unpack every frame in the right order, and if one is broken, it cannot read any of the later ones. Then only a new connection helps. And a large frame can come in several pieces. The end of a frame always has the four bytes `00 00 ff ff`, so the client collects pieces until it sees them.

Only Discord packs. What the bot sends is short, and goes out as normal text. Phobos has compression turned on. If you have a test server of your own that cannot pack, `gateway.GatewayClient(..., compress=False)` turns it off. A bot takes such a client with `gateway_client=`.

## The limits

| Limit | What happens above it | What Phobos does |
| --- | --- | --- |
| 120 frames in 60 seconds, for each connection | Discord closes the line with code 4008. If it happens again and again, Discord can lock the bot out | sends 110 at most and lets the others wait. The other ten places are for heartbeats. Questions for members get only 90 of them, so a step into a voice channel never waits behind a thousand questions |
| 4,096 bytes in one frame from the bot | Discord closes the line with code 4002 | raises an [`errors.PayloadTooLargeError`][phobos.errors.PayloadTooLargeError] and sends nothing |
| 1,000 new sessions in 24 hours, for the whole bot | Discord ends all sessions and resets the token. The owner gets an email | [waits longer and longer](sessions.md#how-long-phobos-waits) between tries, and `Bot` asks before each start how many are left |
| `max_concurrency` new sessions in 5 seconds. This is a number that Discord gives your bot | Discord answers with Invalid Session | starts [shards](sharding.md) in turns |
| 5 changes of the presence in 20 seconds | Discord's documentation does not say it | lets the others wait. If several wait, only the newest one goes out |
| 1 request for all members of the same server in 30 seconds | Discord sends the event `RATE_LIMITED` | gives you [`events.RateLimited`][phobos.events.RateLimited] |

These limits are only for what the bot sends.

The third one is the most dangerous. Every Identify starts a new session, so every start of your program counts. Going on with an old session does not count. Think of a program that crashes at the start, and of a tool that starts it again after 10 seconds. It uses up 1,000 starts in less than three hours. You can ask how many are left. `rest` is a [`restful.RESTClient`][phobos.restful.RESTClient], and in a bot, `app.rest` is one:

```python
information = await rest.get_gateway_bot()
print(information.session_start_limit)
```

## A tiny gateway client

Now you know everything that a client needs. This one uses [aiohttp](https://docs.aiohttp.org/), a library for HTTP and WebSockets, and nothing from Phobos. It connects, introduces itself, keeps the line alive and prints one line for every frame that comes or goes.

Read it from the bottom, because that is where it starts:

1. `ws_connect(ADDRESS)` opens the WebSocket. `async with` closes it at the end, whatever happens.
2. `receive_json()` waits for the first frame, which is Hello, and turns the JSON into a `dict`. The interval is in milliseconds, so the program divides it by 1,000 and prints the seconds.
3. `create_task(client.beat(seconds))` starts the heartbeat beside the rest of the program. `beat` first waits for a part of the interval: `random.random()` is a number between 0 and 1. Then it sends opcode 1 with the last number, again and again.
4. `identify()` sends opcode 2, with the token, the intents and the name of the library. The intents are 513 again. `1 << 9` moves a 1 nine places to the left, which is another way to write 512.
5. `listen()` is where the program stays. `async for` waits for the next frame and ends when the line is closed. `frame.get("t")` is the name, or `None` if there is none. An event has opcode 0, and its number goes into `self.sequence`, where `beat` finds it. If Discord sends opcode 1, it wants a heartbeat now.
6. When the line is closed, the program stops the heartbeat and prints the close code. This is a number that says why.

`self` is the client itself. It keeps the two things that all methods share: the open line, and the last number. `send` puts the opcode and the data into a frame. What stands behind a colon or an arrow, such as `-> None`, is a type. It helps your editor, and the program would work without it.

```python title="tiny_gateway.py"
import asyncio
import os
import random

import aiohttp

ADDRESS = "wss://gateway.discord.gg/?v=10&encoding=json"
INTENTS = 1 << 0 | 1 << 9  # 1 + 512: GUILDS and GUILD_MESSAGES


class TinyGateway:
    def __init__(self, socket: aiohttp.ClientWebSocketResponse) -> None:
        self.socket = socket
        self.sequence: int | None = None

    async def send(self, opcode: int, data: object) -> None:
        print("bot:", opcode)
        await self.socket.send_json({"op": opcode, "d": data})

    async def identify(self) -> None:
        library = {"os": "linux", "browser": "tiny", "device": "tiny"}
        about_me = {
            "token": os.environ["DISCORD_TOKEN"],
            "intents": INTENTS,
            "properties": library,
        }
        await self.send(2, about_me)

    async def beat(self, seconds: float) -> None:
        await asyncio.sleep(seconds * random.random())
        while True:
            await self.send(1, self.sequence)
            await asyncio.sleep(seconds)

    async def listen(self) -> None:
        async for message in self.socket:
            frame = message.json()
            print("Discord:", frame["op"], frame.get("t"), frame.get("s"))
            if frame["op"] == 0:
                self.sequence = frame["s"]
            elif frame["op"] == 1:
                await self.send(1, self.sequence)


async def main() -> None:
    async with (
        aiohttp.ClientSession() as http,
        http.ws_connect(ADDRESS) as socket,
    ):
        client = TinyGateway(socket)
        hello = await socket.receive_json()
        seconds = hello["d"]["heartbeat_interval"] / 1000
        print("Discord: 10, a heartbeat every", seconds, "seconds")
        heart = asyncio.create_task(client.beat(seconds))
        await client.identify()
        await client.listen()
        heart.cancel()
        print("The line is closed. Code:", socket.close_code)


asyncio.run(main())
```

To run it, you need the token in `DISCORD_TOKEN`, as in [Your first bot](../tutorial/first-bot.md#7-start-it). If you have Phobos, you have aiohttp too:

```bash
uv run tiny_gateway.py
```

Write something in your server while it runs. You see something like this:

```text
Discord: 10, a heartbeat every 45.0 seconds
bot: 2
Discord: 0 READY 1
Discord: 0 GUILD_CREATE 2
bot: 1
Discord: 11 None None
Discord: 0 MESSAGE_CREATE 3
bot: 1
Discord: 11 None None
```

After Hello, Discord's lines have the opcode, the name of the event and its number. Opcode 11, the answer to a heartbeat, has neither a name nor a number, so there it says `None` twice.

While the program runs, your bot is online, and it does nothing else. Press Ctrl+C to end it. Python then prints a long text that ends with `KeyboardInterrupt`. That is normal here and only means that you pressed Ctrl+C. Every start is one of the 1,000 new sessions of the day.

### What it still lacks

The tiny client does all that Discord wants, as long as nothing goes wrong. On a real day, something does. This is what is missing, and what Phobos does about it:

| Missing | What would happen |
| --- | --- |
| It does not connect again | The first break ends the program. Phobos goes on with the old session, or starts a new one. See [Sessions and lost connections](sessions.md) |
| It does not check for answers to its heartbeats | A dead line looks alive, and the bot is silent until somebody starts it again |
| It does not understand opcodes 7 and 9 | It waits until Discord closes the line |
| It does not wait between tries | With a loop around it, it could use up its 1,000 sessions in a few hours |
| It cannot count | More than 120 frames in a minute end the connection |
| aiohttp takes frames up to 4 MiB, about four million bytes | The `GUILD_CREATE` of a very large server can be bigger. Phobos turns this limit off |
| It handles one frame after the other | If your code is slow, the next frames wait. Phobos reads in the background and gives every handler a task of its own |
| It does not unpack anything | It gets everything as plain text, which is more data |
| `frame["d"]` is a `dict` | Python finds a wrong name only when that part of the program runs. Phobos has a class for every event |

If you want exactly this and not a whole bot, take [`gateway.GatewayClient`][phobos.gateway.GatewayClient]. It is the grown-up version of the tiny client, and [it works alone](../guides/gateway-alone.md).

## Watch the real thing

Phobos can show you all of this in its log. Make your bot with `bot.Bot(logs="DEBUG")`, start it, and read along:

```text
2026-12-27 02:05:41 DEBUG   asyncio          Using selector: EpollSelector
2026-12-27 02:05:41 INFO    phobos.bot       Phobos 0.0.5 on Python 3.12.3
2026-12-27 02:05:41 INFO    phobos.gateway   Connecting to Discord
2026-12-27 02:05:41 DEBUG   phobos.gateway   The event READY came
2026-12-27 02:05:41 INFO    phobos.gateway   Connected to Discord
2026-12-27 02:05:41 INFO    phobos.bot       Online as kiwi in 2 servers
2026-12-27 02:05:41 DEBUG   phobos.gateway   The event GUILD_CREATE came
2026-12-27 02:05:41 DEBUG   phobos.gateway   The event GUILD_CREATE came
2026-12-27 02:05:41 DEBUG   phobos.restful   PUT /applications/9/commands: 200 after 2 ms
2026-12-27 02:05:41 INFO    phobos.bot       Uploaded 1 command
2026-12-27 02:05:50 DEBUG   phobos.gateway   The event TYPING_START came
2026-12-27 02:05:53 DEBUG   phobos.gateway   The event MESSAGE_CREATE came
2026-12-27 02:05:53 DEBUG   phobos.gateway   Discord answered a heartbeat after 48 ms
2026-12-27 02:06:38 DEBUG   phobos.gateway   Discord answered a heartbeat after 42 ms
```

The first line comes from Python itself. `asyncio` is its part for waiting, and on Windows this line looks a little different.

After that, you can find nearly everything from this page again. Hello said 45 seconds here. The random number gave 12 seconds for the first heartbeat, and exactly 45 seconds later came the next one. A line about a heartbeat also shows how long a message needs from your bot to Discord and back. Other libraries call this time the latency.

The log has the names of the events and never what is in them, so nobody finds a message or a token there.

## What goes wrong

A connection that breaks is normal, and Phobos repairs it. [Sessions and lost connections](sessions.md) explains this, and has a table with all close codes. Here is what a bot sees at the start.

### `Discord closed the gateway with 4004. The token is wrong.`

Discord does not know the token in Identify. Get a new one in the Developer Portal, on the page **Bot**. The tiny client says `The line is closed. Code: 4004` for the same reason.

### `Discord closed the gateway with 4014. The bot may not use one of these intents: MESSAGE_CONTENT.`

The text names the privileged intents that your bot asks for. At least one of them is not turned on for the bot. [Turn it on](../guides/intents.md#turn-on-a-privileged-intent) in the Developer Portal, on the page **Bot**, or leave the intent out.

### `greet would never hear GuildMemberAdd`

Discord does not send an event without its intent, and it does not say so. The bot would wait for it for ever. So [`bot.Bot`][phobos.bot.Bot] looks at all your handlers before it connects. The rest of the text says which intent to add. If you use only `gateway.GatewayClient`, nobody checks this for you: look up the event in [the guide to intents](../guides/intents.md).

### The text of messages is empty

The event comes, but `content` is `""`. This is the intent `MESSAGE_CONTENT` again. Without it, Discord sends the text only of direct messages to the bot, of messages that mention the bot, and of the bot's own messages. [Read the text of messages](../guides/intents.md#read-the-text-of-messages) has the whole list, and what you can do.

### `RequestSoundboardSounds has 5529 bytes, but the gateway allows only 4096.`

You asked for the sounds of 250 servers in one frame. Split them, for example into 100 at a time.

### `The loop is too slow. 10000 events wait`

You use `gateway.GatewayClient`, and events come faster than your loop takes them. Phobos keeps 10,000 of them and then drops the oldest ones. Do the slow work in a task of its own, and let the loop go on. A `bot.Bot` does this for you.

--8<-- "help.md"

## Next

- [Sessions and lost connections](sessions.md): what happens when the line breaks
- [Shards](sharding.md): why big bots have several lines
- [Events](../guides/events.md): what your bot can do with them
- [The gateway alone](../guides/gateway-alone.md): events without a whole bot
