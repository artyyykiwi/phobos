# Cache

Discord tells your bot about its servers: their names, channels and roles, and later every change. Normally, each of these messages is gone when your function is done with it. A cache remembers them. So your bot can look something up at once, without asking Discord again.

## The smallest cache

```python title="bot.py"
import os

from phobos import bot
from phobos import cache
from phobos import interactions

app = bot.Bot(os.environ["DISCORD_TOKEN"])
memory = cache.Cache()
app.add_listener(memory)


@app.command()
async def size(context: interactions.Context) -> None:
    """See how big this server is."""
    guild = memory.guilds.get(context.guild_id or 0)
    if guild is None:
        await context.respond("I do not know this server yet.")
        return
    await context.respond(
        f"{guild.name} has {len(guild.channels)} channels "
        f"and {len(guild.roles)} roles."
    )


app.run()
```

`app.add_listener(memory)` lets the cache hear all events that it needs. After that, `memory.guilds` is like a dictionary: you give it the ID of a server, and you get the server. Discord's code calls a server a guild. `context.guild_id or 0` is for direct messages, which have no server. No server has the ID 0, so the answer is `None`.

## Do you need one?

A `bot.Bot` has no cache if you do not add one. Many bots never need it, because there are other ways:

| Way | Good for | Costs |
| --- | --- | --- |
| Take what you have | An event or a command already brings the person, the message and the IDs. | nothing |
| Ask Discord: `await context.fetch_guild()` | Something that you need now and then. The answer is always new. | a call, which takes a moment and [counts](../how-it-works/rest.md#why-there-are-limits) |
| Look into the cache: `memory.guilds` | Something that you need often, or for every message. | memory |
| Look into the cache, for what is gone | The old name of a channel, or the text of a deleted message. Discord does not tell you that any more. | memory |

A small example: you want to know the name of the channel for each new message. With a call, this would be one call for each message. With a cache, it costs nothing.

## What it remembers

You choose it when you make the cache:

```python
memory = cache.Cache(members=True, messages=1000)
```

| Name | Setting | Has | [Intent](intents.md) |
| --- | --- | --- | --- |
| `guilds` | none | servers, always | `GUILDS` |
| `channels` | `True` | channels without threads | `GUILDS` |
| `roles` | `True` | roles | `GUILDS` |
| `threads` | `True` | threads that are not in the archive | `GUILDS` |
| `members` | `False` | people of a server | `GUILD_MEMBERS` |
| `messages` | `0` | so many of the newest messages, from all channels together | `GUILD_MESSAGES`, `DIRECT_MESSAGES` |

You find each thing by its ID, such as `memory.channels[channel_id]`. Only members need two: `memory.members[guild_id][user_id]`, because one person can be in several servers.

The second column shows what you get if you write nothing. For the emojis and stickers of a server, the cache also needs `GUILD_EXPRESSIONS`. A bot has all of these intents by itself, except `GUILD_MEMBERS`.

How much memory is that? This was measured with made-up servers. Real ones can need more or less, but it shows what is big and what is small:

| What | Memory |
| --- | --- |
| 100 servers, each with 50 channels and 30 roles | 5 MB |
| 1,000 messages of one line | 2 MB |
| 100,000 members | 90 MB |

So members are the expensive part. That is why they are off.

## When it knows something

At the start, the cache is empty. After the bot has connected, Discord sends each server by itself, in one event `GuildCreate` for each. [The gateway](../how-it-works/gateway.md#ready-and-then-your-servers) explains why. The bigger the bot, the longer this takes.

So `memory.guilds[guild_id]` can fail with a `KeyError` in the first moments. Take `memory.guilds.get(guild_id)`. It returns `None` if the server is not there. In a handler for `events.GuildCreate`, this one server is in the cache already, if you have added the cache before your handler:

```python
@app.listen()
async def greet(event: events.GuildCreate) -> None:
    if not event.unavailable:
        print(memory.guilds[event.id].name, "is here.")
```

After a restart, the cache starts empty again. It never writes anything into a file.

## Work with what you find

What you find in the cache can act, like everything that comes from Discord:

```python
@app.command()
async def announce(context: interactions.Context) -> None:
    """Write into the channel with the name news."""
    guild = memory.guilds.get(context.guild_id or 0)
    channels = guild.channels if guild else ()
    for channel in channels:
        if channel.name == "news":
            await channel.send("There is news.")
            await context.respond("Done.")
            return
    await context.respond("This server has no channel with this name.")
```

This is also the way to find something by its name. Discord finds things only by their ID, and names can be there twice. If you look for the same thing often, write down its ID in your [settings](settings.md).

The channels and roles of a server are the same objects as in `memory.channels` and `memory.roles`. So the two never disagree.

### Go through all of them

Go over a copy, which you make with `list(...)`:

```python
for guild in list(memory.guilds.values()):
    print(guild.name)
    await asyncio.sleep(1)
```

At every `await`, an event can arrive and change the cache. Python does not allow a dictionary to change while you go through it, and stops with an error. The copy does not change.

You cannot change anything in the cache yourself. To give a channel another name, call `await channel.edit(name="...")`. Discord then sends an event, and the cache learns it from there.

## The people of a server

For members, the bot needs the intent `GUILD_MEMBERS`. Turn on **Server Members Intent** in the Developer Portal, on the page **Bot**, and name it in your code. Then ask for the people of each server, because Discord sends only a few of them by itself:

```python title="bot.py"
import os

from phobos import bot
from phobos import cache
from phobos import events
from phobos import intents
from phobos import interactions

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS,
)
memory = cache.Cache(members=True)
app.add_listener(memory)


@app.listen()
async def load_people(event: events.GuildCreate) -> None:
    if not event.unavailable:
        await app.gateway.request_guild_members(event.id)


@app.command()
async def bots(context: interactions.Context) -> None:
    """Count the bots in this server."""
    people = memory.members.get(context.guild_id or 0, {})
    count = sum(
        member.user is not None and member.user.bot
        for member in people.values()
    )
    await context.respond(f"{count} of {len(people)} members are bots.")


app.run()
```

`request_guild_members` does not wait for the answer. The people come in parts of up to 1,000, and the cache takes them by itself. If you want to know when all are there, listen to [`events.GuildMembersChunk`][phobos.events.GuildMembersChunk], and look at `event.is_last`.

Do this for every `GuildCreate`, not only once. After a lost session or an outage, the cache forgets the people of a server, because some may have left in the meantime.

Often you do not need all people. `await guild.fetch_member(user_id)` asks for one of them, and `await guild.search_members("ada")` looks for a name.

## Messages, and what was there before

Discord tells you that a message was deleted, but not what was in it. The cache may still have it. For this, the order matters: a handler that was added **before** the cache sees how it was, and one that was added **after** the cache sees how it is now.

```python title="bot.py"
import os

from phobos import bot
from phobos import cache
from phobos import events
from phobos import intents

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
)
memory = cache.Cache(messages=1000)


@app.listen()
async def show_deleted(event: events.MessageDelete) -> None:
    old = memory.messages.get(event.id)
    if old is not None and old.author is not None:
        print(old.author.username, "had written:", old.content)


@app.listen()
async def show_renamed(event: events.ChannelUpdate) -> None:
    old = memory.channels.get(event.id)
    if old is not None and old.name != event.name:
        print(old.name, "is now called", event.name)


app.add_listener(memory)  # Below the two handlers.

app.run()
```

Look into the cache in the first lines of the function, before any `await`. At an `await`, the cache gets its turn, and then the old value is gone. If you want both, the old and the new, take the new one from the event, as `show_renamed` does.

To read messages of other people, the bot needs the intent `MESSAGE_CONTENT`. Without it, the text is empty.

!!! warning "People delete messages for a reason"

    Do not show deleted messages to everybody. If you need them for moderation, tell people about it, and let only moderators see them. The cache forgets them by itself when newer ones come, and when the bot stops.

## Use it everywhere

In one file, every function sees the variable `memory`. For [plugins](plugins.md) and for bigger bots, share it. Then each function can ask for it:

```python
app.share(cache.Cache, memory)


@app.command()
async def servers(
    context: interactions.Context, memory: shared.Shared[cache.Cache]
) -> None:
    """Count my servers."""
    await context.respond(f"I am in {len(memory.guilds)} servers.")
```

[Shared values](shared-values.md) explains this for all kinds of things.

## What it does not know

- **Everything that is not in the table above**, such as who is online, invites, bans, or who is in a voice channel.
- **How many members a server has.** `event.member_count` is only in the event `GuildCreate`. For a number now, use `await app.rest.get_guild(guild_id, with_counts=True)`, and look at `approximate_member_count`.
- **What happened while the bot was away.** After a lost session, Discord sends all servers again, and the cache takes the new state.
- **Later reactions** to a message in the cache. If somebody edits the message, the cache takes the new text, but it does not count reactions.
- **The servers of other programs**, if your bot is [split into several](sharding.md#several-programs).

During an outage, a server stays in the cache, and `guild.unavailable` is true. When the bot leaves a server, everything of it is gone from the cache.

If something is missing, remember it yourself. A dictionary and two handlers are enough. This one knows who is in which voice channel:

```python
places: dict[int, dict[int, int]] = {}  # One for each server.


@app.listen()
async def fill(event: events.GuildCreate) -> None:
    places[event.id] = {
        state.user_id: state.channel_id
        for state in event.voice_states
        if state.channel_id is not None
    }


@app.listen()
async def follow(event: events.VoiceStateUpdate) -> None:
    if event.guild_id is None:
        return
    people = places.setdefault(event.guild_id, {})
    if event.channel_id is None:
        people.pop(event.user_id, None)
    else:
        people[event.user_id] = event.channel_id
```

`places[guild_id].get(user_id)` is the channel of a person, or `None`. The first handler starts again for each `GuildCreate`. That is important, because this event also comes after a lost session, and some people may have left the call in the meantime.

## Without a bot

The cache is a listener, so it works with any `listeners.Dispatcher`. If you have only a loop over events, give it each one with `feed`:

```python
async def main() -> None:
    memory = cache.Cache()
    async with gateway.GatewayClient(
        token, intents=intents.Intents.GUILDS
    ) as client:
        async for event in client:
            memory.feed(event)
            print("I know", len(memory.guilds), "servers.")
```

## What goes wrong

### `NotCachedError: This cache does not keep that. Make it with cache.Cache(members=True).`

You look for something that is turned off. The error says how to turn it on.

### `KeyError: 1100000000000000000`

This server, channel or person is not in the cache, or not yet. Use `.get(...)`, which returns `None` then.

### `RuntimeError: dictionary changed size during iteration`

An event has changed the cache while you went through it. [Go over a copy](#go-through-all-of-them).

### `Cache._hear would never hear GuildMemberAdd.`

The bot does not start, because the cache needs an intent that the bot does not have. There can be many lines like this, one for each event. The end of each line says what to add. For members, it is `GUILD_MEMBERS`. For everything else, take the normal ones: leave out `intents=` in `bot.Bot`, or start with `intents.UNPRIVILEGED`.

### ``ValueError: `messages` says how many messages to keep``

`messages` is a number and no switch: `cache.Cache(messages=1000)`.

### There are only a few members in it

Discord does not send all of them by itself. Ask with `request_guild_members`, [as above](#the-people-of-a-server).

### The deleted message is always `None`

- Was the cache added before your handler? Then it has forgotten the message already. Write `app.add_listener(memory)` below the handler.
- Was the message written before the bot has started? Then the bot has never seen it.
- Have more than `messages` new ones come since then?

--8<-- "help.md"

## Next

- [Events](events.md): everything that the cache learns from, and more
- [Models](models.md): what a server, a channel and a member can do
- [REST calls](rest.md): ask Discord for what is not in the cache
