# Shards

A bot with one connection hears everything from all its servers over one line. That is fine for a long time. But a bot can be in 10,000 servers, and then one line is not enough. So Discord lets a bot have several lines, and gives each of them a part of the servers. Such a line is a shard. The word means a piece of something that was split.

You need shards only when your bot gets big. Discord wants them from 2,500 servers on. If your bot is in fewer, you can read this page for fun and change nothing.

## Why one line is not enough

- Everything on a line comes one after the other. The more servers, the more events, and one computer has to read and handle all of them.
- After a new connection, Discord sends every server by itself. For many thousand servers, that takes long, and all of them wait.
- When the line breaks, the bot is deaf in all servers at the same time.

So Discord has a limit: at most 2,500 servers for one shard. A bot that is in more and has only one line cannot connect any more. Discord closes the line with code 4011.

## The formula

Who decides which server belongs to which shard? Nobody. A small calculation does, and Discord, Phobos and you all get the same result:

```python
def find_shard(guild_id: int, count: int) -> int:
    return (guild_id >> 22) % count


print(find_shard(1100000000000000000, 4))  # 3
```

`count` is how many shards the bot has. Shards are numbered from 0 on, so 4 shards have the numbers 0, 1, 2 and 3.

You can do it with a calculator. Take the server with the ID 1100000000000000000 and 4 shards:

1. `>> 22` divides by 4,194,304 and throws away what is behind the point. That gives 262260437011.
2. `% 4` divides by 4 and keeps only the remainder, which is what is left over: 262260437011 is 65565109252 times 4, and 3 are left.
3. So the server belongs to shard 3.

Why this strange first step? The first part of an ID is the time at which the server was made, in milliseconds. `>> 22` cuts off everything else. Servers are made at all kinds of times, so their remainders are nicely mixed, and every shard gets about the same number of servers. [IDs and permissions](ids-and-permissions.md) shows what is in the part that is cut off.

This is how it looks with three shards. Each small box is a server. Its first number is what `>> 22` has left of the ID, and it is short here, so that you can check it:

<figure class="diagram">
--8<-- "docs/assets/diagrams/shards.svg"
</figure>

## What a shard hears, and what not

A shard is a normal connection, as on the page about [the gateway](gateway.md): with a Hello, a heartbeat and a session of its own. Only Identify has one more field: `"shard": [3, 4]`. The first number is the shard itself, and the second one is how many there are. From then on, Discord sends over this line only what belongs to its servers.

| | Which shard hears it |
| --- | --- |
| Everything that happens in a server | the shard of that server |
| Direct messages | shard 0 |
| Purchases: entitlements and subscriptions | shard 0 |
| Every other event without a server | shard 0 |
| `READY` | every shard gets its own, with its own servers |

So when somebody writes your bot a direct message, only shard 0 knows about it. When you run all shards in one program, you do not notice any of this. All events come together again, and a handler does not know which line its event came from.

One thing you do notice: [`events.Ready`][phobos.events.Ready] comes once for every shard. Its field `shard` says which one it is, and `guilds` has only the servers of that one. [`bot.Started`][phobos.bot.Started] comes only once, when all shards of the program are there.

## Shards in Phobos

[`sharding.ShardedGateway`][phobos.sharding.ShardedGateway] is the gateway with several lines. You make one and give it to your bot. Everything else in the bot stays as it is:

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


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


app.run()
```

First, the program asks Discord two things, because the bot has to know them before it starts. `shards` is the number of shards that Discord recommends for your bot. `max_concurrency` is explained in the next section. If Discord does not say one of them, the program takes 1.

`asyncio.run(ask_discord())` runs only this one question and waits for the answer. Everything below it is a normal bot, and `app.run()` starts it. The guide to [sharding](../guides/sharding.md) shows more ways. You can also choose a `count` yourself, as long as no shard has more than 2,500 servers.

## Starting in turns

When a program starts with 16 shards, they may not all call at once. Discord allows only a few new sessions in 5 seconds. How many is written in `max_concurrency`, and Discord decides it for each bot. Phobos takes 1 if you do not give it a number, because that is always allowed. So the shards have to take turns, and the lower numbers go first.

With 6 shards and a `max_concurrency` of 2, it looks like this:

| Shards | They start |
| --- | --- |
| 0 and 1 | at once |
| 2 and 3 | after about 5 seconds |
| 4 and 5 | after about 10 seconds |

A bot with many shards needs some time to start:

| Shards | `max_concurrency` | The last one starts after |
| --- | --- | --- |
| 4 | 1 | about 15 seconds |
| 16 | 1 | about 80 seconds |
| 16 | 16 | at once |
| 64 | 16 | about 15 seconds |

Phobos does this for you. It waits a quarter of a second longer each time than Discord wants, because not every message is equally fast on its way. If a shard calls too early anyway, Discord answers with Invalid Session. Then the shard waits a moment and tries again, and the others go on.

Only new sessions have to wait for their turn. A shard that lost its line and resumes comes back at once.

There is one more limit: 1,000 new sessions a day. It is for all shards together, not for each one. A bot with 100 shards uses 100 of them for one start, so it can start nine times a day, and Phobos refuses the tenth start, because [ten sessions must remain](sessions.md#how-long-phobos-waits). While the bot runs, it is different. When a shard loses its session again and again, Phobos waits longer each time, but it counts for each shard alone. Together they can still reach the limit. So if a bot with many shards cannot stay connected, stop it and read the log first.

## Several programs

One Python program can have many shards. But it uses only one core of your processor for your code. When that is no longer enough, start the program several times and give each one a part of the shards. This is the first of two programs, and it has the shards 0 to 7 of 16:

```python
shards = sharding.ShardedGateway(
    token,
    intents=intents.UNPRIVILEGED,
    count=16,
    numbers=range(0, 8),
)
```

The second one has `numbers=range(8, 16)`. `count` stays 16 in both, because it is the number of the whole bot. They can run on different computers. They do not have to talk to each other, because Discord sends each one only its own servers.

But they also know nothing of each other, and that has consequences:

- **[The cache](../guides/cache.md)** of each program knows only its own servers. So does everything else that you keep in memory, such as the number of times that somebody has used a command. What all programs need belongs into a database.
- **[Timers](../guides/timers.md)** run in every program. If one of them posts the news every morning, the news comes twice. Start it only in the program that has shard 0.
- **Direct messages** arrive only in the program with shard 0.
- **Turns** are not shared either. Start the second program when the first one is done, or their shards call at the same time.
- **The limit for REST calls**, 50 a second, is for the whole bot. Each program counts only its own calls. See [REST calls and their limits](rest.md).

To find out in how many servers the bot is, do not count them in one program. Ask Discord:

```python
application = await rest.get_current_application()
print(application.approximate_guild_count)
```

## Changing the number of shards

Look at the formula again. When `count` changes, the remainder changes for many servers. This is where the server from above goes:

| `count` | Shard of the server 1100000000000000000 |
| --- | --- |
| 1 | 0 |
| 2 | 1 |
| 3 | 1 |
| 4 | 3 |
| 7 | 6 |

So you cannot add one more shard to a running bot. All of them have to start again with the new `count`. The simple way is to stop the bot and to start it with the new number. For a short time, it is offline.

Discord also allows a second way. It does not mind if a bot has two sets of shards at the same time, for example 4 old ones and 8 new ones. So you can start the new set, wait until it is ready, and stop the old one then. In between, every event comes to both, and your bot must not answer twice. Phobos has nothing ready-made for that.

## Very large bots

From about 150,000 servers on, Discord changes some rules. It writes to the owner of the bot when that happens.

- Discord names a number of shards, and `count` must be that number or 2, 3, 4 times as much. Anything else ends with code 4010. `get_gateway_bot` always gives a right number, so the program above needs no change.
- `max_concurrency` gets bigger, so more shards can start at once.
- The bot may start more new sessions in a day: 5 for each 1,000 servers, but at least 2,000.
- [`rest.get_current_user_guilds`][phobos.restful.RESTClient.get_current_user_guilds] needs a `shard`. This is a different number from the one on this page. It goes from 0 to `max_concurrency - 1`.

## What goes wrong

### `Discord closed the gateway with 4011. The bot is in too many servers for one connection. Use shards.`

Your bot has grown. Give it a `ShardedGateway`, as [above](#shards-in-phobos). If it has one already, `count` is too small.

### `Discord closed the gateway with 4010. This shard does not exist.`

A very large bot has a `count` that Discord does not accept. Ask with `get_gateway_bot`. When Discord refuses one shard for good, Phobos closes the others too. Half a bot would be harder to notice than none.

### `The server 1100000000000000000 belongs to shard 3, but only [0, 1] run here.`

Your program wants something from the gateway for a server that another program has, for example to join a voice channel there. Only the program with that shard can do it. REST calls work for every server, in every program.

### `numbers must have at least one shard, and all from 0 to 1, but it is [2].`

The first shard has the number 0. So with `count=2`, the shards are 0 and 1.

### `The bot and its gateway_client have different intents.`

The intents belong to the gateway. Give them to `ShardedGateway`, and leave them out in `bot.Bot`.

### `Shard 1 of 2: Could not connect to Discord. Discord refused the session.`

A shard has called too early. Phobos tries again by itself after some seconds, so you have to do nothing. One or a few refused shards at the start are harmless. If many are refused each time, maybe two programs start their shards at the same time. Then start one after the other.

If the text says `Lost the connection.` instead, Discord has ended a session that was running. Phobos comes back from that by itself too. See [Sessions and lost connections](sessions.md).

--8<-- "help.md"

## Next

- [Sharding](../guides/sharding.md), the guide: how to do it, step by step
- [Sessions and lost connections](sessions.md): every shard has a session of its own
- [REST calls and their limits](rest.md): the limits that all shards share
