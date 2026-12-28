# Cache

Discord tells your bot about its servers: their names, channels and roles, and later every change. Normally, each of these messages is gone when your function is done with it. A cache remembers them. So your bot can look something up at once, without asking Discord again.

## The smallest cache

```python title="bot.py"
from phobos import bot
from phobos import cache

app = bot.Bot(cache=cache.Cache())


@app.command()
async def size(context: bot.Context) -> None:
    """See how big this server is."""
    guild = app.cache.guilds.get(context.guild_id or 0)
    if guild is None:
        await context.respond("I do not know this server yet.")
        return
    await context.respond(
        f"{guild.name} has {len(guild.channels)} channels "
        f"and {len(guild.roles)} roles."
    )


app.run()
```

With `cache=`, the bot gives every event to the cache, before any of your functions runs. `app.cache` is this cache, and `app.cache.guilds` is like a dictionary: you give it the ID of a server, and you get the server. Discord's code calls a server a guild. `context.guild_id or 0` is for direct messages, which have no server. No server has the ID 0, so the answer is `None`.

## Do you need one?

A `bot.Bot` has no cache if you do not give it one. Many bots never need it, because there are other ways:

| Way | Good for | Costs |
| --- | --- | --- |
| Take what you have | An event or a command already brings the person, the message and the IDs. | nothing |
| Ask Discord: `await context.fetch_guild()` | Something that you need now and then. The answer is always new. | a call, which takes a moment and [counts](../how-it-works/rest.md#why-there-are-limits) |
| Look into the cache: `app.cache.guilds` | Something that you need often, or for every message. | memory |
| Look into the cache, for what is gone | The old name of a channel, or the text of a deleted message. Discord does not tell you that any more. | memory |

## What it remembers

You choose it when you make the cache:

```python
app = bot.Bot(cache=cache.Cache(messages=1000, voice_states=True))
```

| Name | Setting | Has | [Intent](intents.md) |
| --- | --- | --- | --- |
| `guilds` | none | servers, always | `GUILDS` |
| `channels` | `True` | channels without threads | `GUILDS` |
| `roles` | `True` | roles | `GUILDS` |
| `threads` | `True` | threads that are not in the archive | `GUILDS` |
| `members` | `False` | people of a server | `GUILD_MEMBERS` |
| `messages` | `0` | so many of the newest messages, from all channels together | `GUILD_MESSAGES`, `DIRECT_MESSAGES` |
| `voice_states` | `False` | who is in a voice channel | `GUILD_VOICE_STATES` |

You find each thing by its ID, such as `app.cache.channels[channel_id]`. Only members and voice states need two: `app.cache.members[guild_id][user_id]`, because one person can be in several servers.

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

So `app.cache.guilds[guild_id]` can fail with a `KeyError` in the first moments. Take `app.cache.guilds.get(guild_id)`. It returns `None` if the server is not there. In a handler for [`bot.Started`][phobos.bot.Started], all servers are in the cache:

```python
@app.listen()
async def count(event: bot.Started) -> None:
    print("I am in", len(app.cache.guilds), "servers.")
```

After a restart, the cache starts empty again. It never writes anything into a file.

## Work with what you find

What you find in the cache can act, like everything that comes from Discord:

```python
@app.command()
async def announce(context: bot.Context) -> None:
    """Write into the channel with the name news."""
    guild = app.cache.guilds.get(context.guild_id or 0)
    news = models.find(guild.channels, name="news") if guild else None
    if news is None:
        await context.respond("This server has no channel with this name.")
        return
    await news.send("There is news.")
    await context.respond("Done.")
```

[`models.find`](models.md#find-something-by-its-name) returns the first one that fits, and names can be there twice. If you look for the same thing often, write down its ID in your [settings](settings.md).

The channels and roles of a server are the same objects as in `app.cache.channels` and `app.cache.roles`. So the two never disagree.

### Go through all of them

Go over a copy, which you make with `list(...)`:

```python
for guild in list(app.cache.guilds.values()):
    print(guild.name)
    await asyncio.sleep(1)
```

At every `await`, an event can arrive and change the cache. Python does not allow a dictionary to change while you go through it, and stops with an error. The copy does not change.

You cannot change anything in the cache yourself. To give a channel another name, call `await channel.edit(name="...")`. Discord then sends an event, and the cache learns it from there.

## The people of a server

For members, the bot needs the intent `GUILD_MEMBERS`. Turn on **Server Members Intent** in the Developer Portal, on the page **Bot**, and name it in your code:

```python title="bot.py"
from phobos import bot
from phobos import cache
from phobos import intents

app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS,
    cache=cache.Cache(members=True),
)


@app.command()
async def bots(context: bot.Context) -> None:
    """Count the bots in this server."""
    people = app.cache.members.get(context.guild_id or 0, {})
    count = sum(
        member.user is not None and member.user.bot
        for member in people.values()
    )
    await context.respond(f"{count} of {len(people)} members are bots.")


app.run()
```

Discord sends only a few people of a server by itself. The bot asks for all the others, one server after the other, and the cache takes the answers. This begins when a server comes, and it also happens after a lost session or an outage. Then the cache forgets the people of a server, because some may have left in the meantime.

It takes a while. Discord allows only so many questions in a minute, so the bot asks for about 90 servers in this time. In 1,000 servers, the last people come after more than ten minutes. `bot.Started` does not wait for them. If you want to know when a server is complete, listen to [`events.GuildMembersChunk`][phobos.events.GuildMembersChunk], and look at `event.is_last`.

Often you do not need all people. `await guild.fetch_member(user_id)` asks for one of them, and `await guild.search_members("ada")` looks for a name.

## Messages, and what was there before

Discord tells you that a message was deleted, but not what was in it. The cache may still know it. `app.cache.before(event)` says what was there before an event has changed or deleted it:

```python title="bot.py"
from phobos import bot
from phobos import cache
from phobos import events
from phobos import intents

app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
    cache=cache.Cache(messages=1000),
)


@app.listen()
async def show_deleted(event: events.MessageDelete) -> None:
    old = app.cache.before(event)
    if old is not None:
        print(old.author.username, "had written:", old.content)


@app.listen()
async def show_renamed(event: events.ChannelUpdate) -> None:
    old = app.cache.before(event)
    if old is not None and old.name != event.name:
        print(old.name, "is now called", event.name)


app.run()
```

It works in every function that gets the event, also after an `await` and in a [plugin](plugins.md) that you load later. If the cache did not know the thing, you get `None`.

| Event | What you get |
| --- | --- |
| `MessageUpdate`, `MessageDelete` | the old message |
| `MessageDeleteBulk` | all the old messages that the cache knew |
| `GuildMemberUpdate`, `GuildMemberRemove` | the member, with the old roles and the old nickname |
| `GuildRoleUpdate`, `GuildRoleDelete` | the old role |
| `ChannelUpdate`, `ChannelDelete`, `ThreadUpdate`, `ThreadDelete` | the old channel or thread |
| `VoiceStateUpdate` | where the person was, or `None` if they were in no channel |
| `GuildUpdate`, `GuildDelete`, `GuildEmojisUpdate`, `GuildStickersUpdate` | the old server |

For each of them, the cache must keep these things. Without `messages=1000`, the cache keeps nothing of a message, and `before` raises a `NotCachedError`. Give `before` the event itself and no copy of it.

To read messages of other people, the bot needs the intent `MESSAGE_CONTENT`. Without it, the text is empty, and the log warns you at the start.

!!! warning "People delete messages for a reason"

    Do not show deleted messages to everybody. If you need them for moderation, tell people about it, and let only moderators see them. The cache forgets a deleted message as soon as the last function that got the event has ended. All other messages go when newer ones come, and when the bot stops.

## Who is in a voice channel

```python
app = bot.Bot(cache=cache.Cache(voice_states=True))


@app.command()
async def listeners(context: bot.Context) -> None:
    """Count the people in the voice channels of this server."""
    states = app.cache.voice_states.get(context.guild_id or 0, {})
    await context.respond(f"{len(states)} people are in a voice channel.")


@app.listen()
async def note(event: events.VoiceStateUpdate) -> None:
    old = app.cache.before(event)
    if old is None:
        print(event.user_id, "has joined a channel.")
    elif event.channel_id is None:
        print(event.user_id, "has left.")
    elif old.channel_id != event.channel_id:
        print(event.user_id, "has moved.")
```

`app.cache.voice_states[guild_id][user_id]` says where a person is: `channel_id`, `is_muted` and [more][phobos.models.VoiceState]. Whoever is in no channel is not in it. For the people in one channel, look at the `channel_id` of each.

`VoiceStateUpdate` also comes when somebody only turns off the microphone. That is why the last line compares the two channels.

## In a plugin

A [plugin](plugins.md) in another file has no `app`. There, a function can ask for the cache, because [the bot shares it](shared-values.md#what-is-shared-already):

```python
plugin = plugins.Plugin("numbers")


@plugin.command()
async def servers(
    context: plugins.Context, memory: shared.Shared[cache.Cache]
) -> None:
    """Count my servers."""
    await context.respond(f"I am in {len(memory.guilds)} servers.")
```

## What it does not know

- **Everything that is not in the table above**, such as who is online, invites or bans.
- **How many members a server has.** `event.member_count` is only in the event `GuildCreate`. For a number now, use `await app.rest.get_guild(guild_id, with_counts=True)`, and look at `approximate_member_count`.
- **What happened while the bot was away.** After a lost session, Discord sends all servers again, and the cache takes the new state.
- **Later reactions** to a message in the cache. If somebody edits the message, the cache takes the new text, but it does not count reactions.
- **The servers of other programs**, if your bot is [split into several](sharding.md#several-programs).

During an outage, a server stays in the cache, and `guild.unavailable` is true. When the bot leaves a server, everything of it is gone from the cache.

## Without a bot

The cache is a listener, so it works with any `listeners.Dispatcher`: call `dispatcher.add_listener(memory)` before you add your other handlers. Then nobody asks for the members, so call `request_guild_members` of the gateway after each `GuildCreate`.

`app.add_listener(memory)` works with a bot too, if the bot should not ask for them.

If you have only a loop over events, give it each one with `feed`:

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

### `NotCachedError: This cache hears no events, so it knows nothing.`

You have asked `before(event)`, but nobody gives the events to this cache. Write `bot.Bot(cache=memory)`.

### `/servers wants 'memory', but the bot has no cache. Write bot.Bot(cache=cache.Cache(...)).`

A function asks for the cache, and the bot was made without one.

### `KeyError: 1100000000000000000`

This server, channel or person is not in the cache, or not yet. Use `.get(...)`, which returns `None` then.

### `RuntimeError: dictionary changed size during iteration`

An event has changed the cache while you went through it. [Go over a copy](#go-through-all-of-them).

### `Cache._hear would never hear GuildMemberAdd.`

The bot does not start, because the cache needs an intent that the bot does not have. There can be many lines like this, one for each event. The end of each line says what to add. For members, it is `GUILD_MEMBERS`. For everything else, take the normal ones: leave out `intents=` in `bot.Bot`, or start with `intents.UNPRIVILEGED`.

### ``ValueError: `messages` says how many messages to keep``

`messages` is a number and no switch: `cache.Cache(messages=1000)`.

### There are only a few members in it

- Has the bot just started? In many servers, [this takes some minutes](#the-people-of-a-server).
- Have you added the cache with `app.add_listener(memory)`? Then the bot does not ask for the others. Write `bot.Bot(cache=memory)`.

### `before` always returns `None`

- Was the message written before the bot has started? Then the bot has never seen it.
- Have more than `messages` new ones come since then?

--8<-- "help.md"

## Next

- [Events](events.md): everything that the cache learns from, and more
- [Models](models.md): what a server, a channel and a member can do
- [REST calls](rest.md): ask Discord for what is not in the cache
