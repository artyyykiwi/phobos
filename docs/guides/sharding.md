# Sharding

A bot in very many servers needs more than one connection to Discord. Each of these connections is a shard, and each one gets a part of the servers. This guide shows how you give your bot shards, step by step. What a shard is and how Discord splits the servers, you can read in [Shards](../how-it-works/sharding.md).

## Do you need it?

Discord tells you how many shards it recommends for your bot:

```python title="how_many.py"
import asyncio
import os

from phobos import restful


async def main() -> None:
    async with restful.RESTClient(os.environ["DISCORD_TOKEN"]) as rest:
        information = await rest.get_gateway_bot()
    print("Shards that Discord recommends:", information.shards)


asyncio.run(main())
```

If it says 1, you need nothing from this page. You can also count the servers. Discord knows about how many there are, and it does not matter which program asks:

```python
application = await rest.get_current_application()
print("Servers:", application.approximate_guild_count)
```

| Servers | What to do |
| --- | --- |
| up to about 2,000 | Nothing. One connection is enough. |
| more than 2,000 | Follow this page now. It is easier before you have to. |
| 2,500 and more | Without shards, Discord does not let the bot connect any more. |

One shard can have at most 2,500 servers.

## Try it with two shards

You do not need a big bot to try it. Discord lets every bot have more shards than it needs. Make a [`sharding.ShardedGateway`][phobos.sharding.ShardedGateway], and give it to the bot:

```python title="bot.py"
import os

from phobos import bot
from phobos import events
from phobos import intents
from phobos import sharding

token = os.environ["DISCORD_TOKEN"]
shards = sharding.ShardedGateway(token, intents=intents.UNPRIVILEGED, count=2)
app = bot.Bot(gateway_client=shards)


@app.listen()
async def show_shard(event: events.Ready) -> None:
    print("Shard", event.shard, "has", len(event.guilds), "servers.")


app.run()
```

The [intents](intents.md) belong to the connection. So they move from `bot.Bot` to `ShardedGateway`, and so does `presence=`. A `ShardedGateway` does not look for the token itself, so you pass it on.

After some seconds, you see something like this:

```text
Shard (0, 2) has 1 servers.
Shard (1, 2) has 3 servers.
```

The second shard comes about 5 seconds after the first one. Discord does not let them all start at once, and Phobos waits for you.

This is all that you have to change. Commands, buttons, handlers and plugins stay as they are. They do not know which shard an event came from.

## Let Discord choose the number

A fixed number is wrong again when your bot grows. So ask Discord at each start. This is the program for a real bot:

```python title="bot.py"
import asyncio
import os

from phobos import bot
from phobos import intents
from phobos import models
from phobos import restful
from phobos import sharding

token = os.environ["DISCORD_TOKEN"]


async def ask_discord() -> models.GatewayInformation:
    async with restful.RESTClient(token) as rest:
        return await rest.get_gateway_bot()


information = asyncio.run(ask_discord())
limit = information.session_start_limit
shards = sharding.ShardedGateway(
    token,
    intents=intents.UNPRIVILEGED,
    count=information.shards or 1,
    max_concurrency=limit.max_concurrency if limit else 1,
)
app = bot.Bot(gateway_client=shards)

# Your commands and handlers stand here.

app.run()
```

`max_concurrency` says how many shards may start within 5 seconds. For most bots it is 1. Do not write a bigger number than Discord tells you, or it refuses the shards that come too early.

`information.shards` is for the servers that the bot has now. You need a new number only when you restart. If your bot grows fast and runs for months, take some more, such as `(information.shards or 1) * 2`.

## What changes in your code

Not much, but look for these things:

- **`events.Ready` comes once for each shard.** For something that should happen only once, take [`bot.Started`](bot.md#do-something-before-it-connects). It comes when all shards of the program are online.
- **Direct messages** come to shard 0. If all shards run in one program, you notice nothing.
- **`app.gateway`** finds the right shard by itself. `app.gateway.request_guild_members(guild_id)` and `app.gateway.update_voice_state(guild_id, channel_id)` work as before.
- **Which shard has a server?** `shards.find_shard(guild_id)` gives you its connection. The number of the shard is `(guild_id >> 22) % count`, and [Shards](../how-it-works/sharding.md#the-formula) explains this calculation.
- **What the bot is doing** is the same on all shards. `app.gateway.update_presence(...)` changes it on each of them.
- **`app.is_connected`** is true when all shards of this program are connected, and `app.latency` is their average. For one server, ask `shards.find_shard(guild_id).is_connected`.
- **The [cache](cache.md)** and the [timers](timers.md) work as before. There is one cache for all shards of the program, and every timer runs once.

## Several programs

One program uses one core of your computer for your code. For a long time, that is enough. When it is not, start the program several times, and give each one a part of the shards. The number of its first shard comes from the environment, so the code is the same for all:

```python title="bot.py"
import os

from phobos import bot
from phobos import intents
from phobos import sharding

token = os.environ["DISCORD_TOKEN"]
first = int(os.environ.get("FIRST_SHARD", "0"))
shards = sharding.ShardedGateway(
    token,
    intents=intents.UNPRIVILEGED,
    count=16,
    numbers=range(first, first + 8),
)
app = bot.Bot(gateway_client=shards, upload_commands=0 in shards.numbers)

app.run()
```

Start the first one with `FIRST_SHARD=0`, and wait until all its shards are online. Then start the second one with `FIRST_SHARD=8`.

- `count` is the number of the whole bot, so it is the same in all programs.
- `numbers` are the shards of this program.
- `upload_commands` is on only in the program with shard 0. All programs have the same commands, so one upload is enough.

The programs do not know each other. Each has its own cache, its own timers and its own memory:

- What all of them need belongs into a database.
- Start a timer only in one of them. `shards.numbers` tells you where you are:

    ```python
    async def post_news() -> None:
        print("Here is the news.")


    shards = sharding.ShardedGateway(
        token, intents=intents.UNPRIVILEGED, count=16, numbers=range(0, 8)
    )
    if 0 in shards.numbers:
        app.every(hours=1)(post_news)
    ```

- 50 REST calls in a second is the limit for the whole bot, not for one program. If all of them write a lot, Discord refuses some calls, and Phobos waits and tries again.

[Shards](../how-it-works/sharding.md#several-programs) has more about this.

## Without a bot

`ShardedGateway` does what [`GatewayClient`](gateway-alone.md) does, so it also works alone. All shards come out of one loop:

```python title="listen.py"
import asyncio
import os

from phobos import events
from phobos import intents
from phobos import sharding


async def main() -> None:
    many = sharding.ShardedGateway(
        os.environ["DISCORD_TOKEN"],
        intents=intents.UNPRIVILEGED,
        count=2,
    )
    async with many:
        async for event in many:
            if isinstance(event, events.GuildCreate):
                print(event.name)


asyncio.run(main())
```

One loop reads for all shards. If your code in the loop is slow, all of them wait. A `bot.Bot` does not have this problem, because each event gets a task of its own there.

## What goes wrong

### `Discord closed the gateway with 4011. The bot is in too many servers for one connection. Use shards.`

Your bot has no shards, or `count` is too small. Let [Discord choose the number](#let-discord-choose-the-number).

### ``ValueError: The bot and its gateway_client have different intents. Leave out the `intents` of the bot.``

Write `intents=` only in `ShardedGateway`.

### `ValueError: numbers must have at least one shard, and all from 0 to 1, but it is [2].`

The first shard has the number 0. With `count=2`, there are the shards 0 and 1.

### `ValueError: The server 1100000000000000000 belongs to shard 3, but only [0, 1] run here.`

This program has asked the gateway for something about a server that another program has. REST calls work for all servers, but the gateway works only for its own.

### It takes minutes until all servers are there

With a `max_concurrency` of 1, a shard starts about every 5 seconds. 16 shards need more than a minute. This is Discord's rule, and you cannot make it faster. Restart such a bot less often, also because Discord counts [how many shards start in a day](../how-it-works/sharding.md#starting-in-turns).

### A command answers twice

Two programs have the same shards. Look at `numbers` in both of them. The same happens if an old program still runs somewhere.

--8<-- "help.md"

## Next

- [Shards](../how-it-works/sharding.md): the calculation, the turns and very large bots
- [The gateway alone](gateway-alone.md): one connection without a bot
- [Security](security.md): before many people use your bot
