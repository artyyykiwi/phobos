# The gateway alone

The gateway is the line on which Discord tells a program what happens. Phobos can use it without the rest: no commands, no plugins, no bot object. You write a loop, and the events come out of it. This is good for a small tool that only listens, or if you want to build your own bot on top.

For a normal bot, take [`bot.Bot`](bot.md). It has this client inside, as `app.gateway`.

## The smallest loop

```python title="listen.py"
import asyncio
import os

from phobos import events
from phobos import gateway
from phobos import intents


async def main() -> None:
    client = gateway.GatewayClient(
        os.environ["DISCORD_TOKEN"],
        intents=intents.Intents.GUILDS | intents.Intents.GUILD_MESSAGES,
    )
    async with client:
        async for event in client:
            if isinstance(event, events.Ready):
                print("Online as", event.user.username)
            elif isinstance(event, events.MessageCreate):
                print(event.author.username, "has written something.")


asyncio.run(main())
```

- `async with client` connects, and it disconnects when you leave the block. Whatever happens in between, the line is closed properly.
- `async for` gives you one event after the other. When there is none, it waits.
- `isinstance` asks what kind of event it is. After that, your editor knows which fields it has. [Events](events.md) shows what there is.
- `intents` say which events Discord should send. A client alone has no default for them, so you always write them. [Intents](intents.md) helps you to choose.

A line to Discord needs a sign of life every 40 seconds or so, and it breaks now and then. The client takes care of all this, and your loop goes on. Only `events.Ready` can come a second time, when Discord has forgotten the old session. [The gateway](../how-it-works/gateway.md) and [Sessions](../how-it-works/sessions.md) explain how.

## Stop it

`break` leaves the loop, but the bot stays online until the `async with` block ends too. This program waits for one message and then goes:

```python title="wait_for_one.py"
import asyncio
import os

from phobos import events
from phobos import gateway
from phobos import intents


async def main() -> None:
    async with gateway.GatewayClient(
        os.environ["DISCORD_TOKEN"], intents=intents.Intents.GUILD_MESSAGES
    ) as client:
        async for event in client:
            if isinstance(event, events.MessageCreate):
                print("The first message has the ID", event.id)
                break
        print("Still online.")
    print("Offline now.")


asyncio.run(main())
```

Ctrl+C ends the program and closes the line as well. Python then shows a long error with `KeyboardInterrupt` in its last line. That is no mistake. If you do not want to see it, catch it around the last line of the file:

```python
with contextlib.suppress(KeyboardInterrupt):
    asyncio.run(main())
```

A client works only once, so make a new one if you want to connect again.

## Let the events act

An event alone only knows what has happened. To answer, it needs a second client, the one for calls. Give it to the gateway with `rest=`:

```python title="answer.py"
import asyncio
import os

from phobos import events
from phobos import gateway
from phobos import intents
from phobos import restful


async def main() -> None:
    token = os.environ["DISCORD_TOKEN"]
    wanted = intents.Intents.GUILD_MESSAGES | intents.Intents.MESSAGE_CONTENT
    async with (
        restful.RESTClient(token) as rest,
        gateway.GatewayClient(token, intents=wanted, rest=rest) as client,
    ):
        async for event in client:
            if isinstance(event, events.MessageCreate):
                if event.content == "!ping":
                    await event.respond("Pong!")


asyncio.run(main())
```

Now everything that comes with an event can act: `event.respond(...)`, `event.author.send(...)`, `guild.create_role(...)`. Without `rest=`, these methods raise a `NotConnectedError`.

`MESSAGE_CONTENT` is needed to read what other people write. Turn it on in the Developer Portal first.

## Do not block the loop

The loop handles one event after the other. While your code waits for something slow, the next events wait too. They are not lost at once: the client keeps up to 10,000 of them. When more come, the oldest ones go, and a warning is in the log. `client.dropped` counts them.

So give slow work to a task. A `TaskGroup` keeps track of them:

```python
async def answer(event: events.MessageCreate) -> None:
    await asyncio.sleep(5)  # Something slow.
    print("Answered", event.id)


async def main() -> None:
    async with (
        asyncio.TaskGroup() as group,
        gateway.GatewayClient(
            token, intents=intents.Intents.GUILD_MESSAGES
        ) as client,
    ):
        async for event in client:
            if isinstance(event, events.MessageCreate):
                group.create_task(answer(event))
```

If one of these tasks fails, the group stops the whole program. That is often too strict for a bot. The dispatcher of Phobos does it for you, and an error goes to the log then:

```python title="handlers.py"
import asyncio
import os

from phobos import events
from phobos import gateway
from phobos import intents
from phobos import listeners

dispatcher = listeners.Dispatcher()


@dispatcher.listen()
async def show_new(event: events.MessageCreate) -> None:
    print("new:", event.id)


@dispatcher.listen()
async def show_deleted(event: events.MessageDelete) -> None:
    print("deleted:", event.id)


async def main() -> None:
    async with gateway.GatewayClient(
        os.environ["DISCORD_TOKEN"], intents=intents.Intents.GUILD_MESSAGES
    ) as client:
        async for event in client:
            dispatcher.dispatch(event)


asyncio.run(main())
```

`dispatch` starts a task for each handler and comes back at once. If you want commands too, [Inside Phobos](../how-it-works/phobos-inside.md) puts a whole small bot together from its parts.

## Ask for something

Most of the time, you only listen. But a program can also send some things over this line. None of them waits for the answer, because that comes as an event:

- `client.update_presence(...)` changes the dot and the text below the name of the bot. This one has no answer.
- `client.update_voice_state(guild_id, channel_id)` joins, moves or leaves a [voice channel](voice.md). The answers are [`events.VoiceStateUpdate`][phobos.events.VoiceStateUpdate] and [`events.VoiceServerUpdate`][phobos.events.VoiceServerUpdate].
- `client.request_guild_members(guild_id)` asks for the people of a server. They come as [`events.GuildMembersChunk`][phobos.events.GuildMembersChunk], up to 1,000 in each.
- `client.request_soundboard_sounds([guild_id])` asks for the sounds that a server has. They come as [`events.SoundboardSounds`][phobos.events.SoundboardSounds].
- `client.request_channel_info(guild_id)` asks for the status of the voice channels, and since when people are in them. It comes as [`events.ChannelInfo`][phobos.events.ChannelInfo].

In a bot, you call the same methods on `app.gateway`.

Discord allows 120 messages in a minute on this line. Phobos counts them and waits if there are too many. While the line is broken, it keeps what you have asked for, and sends it later.

### What the bot is doing

`presence=` sets what people see from the start, and `update_presence` changes it later:

```python
async def main() -> None:
    client = gateway.GatewayClient(
        token,
        intents=intents.Intents.GUILDS,
        presence=gateway.Presence(
            activity=models.Activity(
                name="the stars", type=models.ActivityType.WATCHING
            )
        ),
    )
    async with client:
        async for event in client:
            if isinstance(event, events.GuildCreate):
                await client.update_presence(
                    gateway.Presence(status=models.Status.DND)
                )
                break
```

A bot can choose only four things of an activity: the `name`, the `type`, the `state` and, for a stream, the `url`. Do not change it more than 5 times in 20 seconds.

### Find people

`request_guild_members` has three ways to ask:

```python
async def ask(client: gateway.GatewayClient) -> None:
    # Everyone. This needs the intent GUILD_MEMBERS.
    await client.request_guild_members(guild_id)
    # At most 5 people whose name begins with "ada".
    await client.request_guild_members(guild_id, query="ada", limit=5)
    # These two, up to 100 at a time.
    await client.request_guild_members(guild_id, user_ids=[1, 2], nonce="a")
```

`nonce` is a short text of yours. It comes back in `event.nonce`, so you know which question an answer belongs to. The last part of an answer has `event.is_last`. If you ask for everyone in the same server again within 30 seconds, Discord does not answer, and [`events.RateLimited`][phobos.events.RateLimited] comes instead.

!!! note "Do not ask in the last moment"

    A request goes out a moment after the call. If your `async with` block ends right behind it, it may never leave. Wait for the answer first.

## See the log

A client alone prints nothing, because the log belongs to your program. One line shows what it does:

```python
logs.setup("DEBUG")
```

Call it once, at the start. It is the same log that `app.run()` sets up for a bot. [Errors and logging](errors-and-logging.md) tells you more.

```text
2026-12-27 10:00:00 INFO    phobos.gateway   Connecting to Discord
2026-12-27 10:00:01 DEBUG   phobos.gateway   The event READY came
2026-12-27 10:00:01 INFO    phobos.gateway   Connected to Discord
2026-12-27 10:00:04 DEBUG   phobos.gateway   The event MESSAGE_CREATE came
```

With `logs.setup()`, the lines with `DEBUG` stay away.

## Other settings

- `compress=False` turns the packing of the data off. You need this only if you want to read along with another tool.
- `url=` is the address. [Tests](testing.md) use one on their own computer. If it only points to another address, Phobos does not go there, because that server would get the token.
- `shard=(0, 2)` makes the client one part of a bigger bot. [`ShardedGateway`](sharding.md) does that for you, and also `before_identify=`, which makes the parts start one after the other.

## What goes wrong

### `GatewayClosedError: Discord closed the gateway with 4004. The token is wrong.`

The client comes back from every normal break by itself. This error means that trying again does not help. For the token, copy it again from the Developer Portal. `error.code` has the number, and [the list of codes](../how-it-works/sessions.md#all-close-codes) says what each one means.

### `Discord closed the gateway with 4014. The bot may not use one of these intents: MESSAGE_CONTENT.`

Turn the intent on in the Developer Portal, on the page **Bot**, or leave it out in your code.

### ``NotConnectedError: GatewayClient is not connected. Use it inside `async with GatewayClient(...) as client:`.``

You have used the client before the block, or behind it.

### ``AlreadyUsedError: GatewayClient works for one `async with` only.``

Make a new client for each `async with`.

### `NotConnectedError: This MessageCreate has no client, so MessageCreate.respond() cannot work.`

The gateway has no `rest=`. [Give it one](#let-the-events-act).

### `ValueError: A connected bot cannot be OFFLINE.`

Use `models.Status.INVISIBLE`. For other people, it looks the same.

### ``ValueError: An activity of the type CUSTOM shows the text in `state`, but there is none.``

Write `models.Activity(type=models.ActivityType.CUSTOM, state="Your text")`. The `name` is not shown for this type.

### No events come

Look at the intents. A client does not warn you about an intent that is missing, because it does not know what you want to hear. A `bot.Bot` does.

--8<-- "help.md"

## Next

- [REST calls](rest.md): the calls, also without a bot
- [Events](events.md): what comes out of the loop
- [The gateway](../how-it-works/gateway.md): the same line, but made by hand, frame by frame
