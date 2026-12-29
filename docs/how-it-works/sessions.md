# Sessions and lost connections

A bot runs for weeks. Its connection to Discord does not. It breaks, again and again, and that is normal. This page explains why, how a bot comes back without missing a message, and when it does miss something.

Phobos does all of this by itself. You need this page when you read your log, when a bot does something twice, or when you are curious. It goes on where [The gateway](gateway.md) ends.

## Why connections break all the time

- Discord asks for it. Behind the gateway are many computers, and from time to time, one of them wants its bots to connect again.
- The internet between you and Discord has a short problem. Your router restarts. Your phone changes from the wireless network to the mobile one.
- Your laptop sleeps, so no heartbeat goes out.
- Your program was busy with something else and forgot the heartbeat.

Discord says this openly in its documentation: lost connections come from the way its servers are built, and every bot has to expect them.

## A connection is not a session

These two words are the key to this page.

| | Connection | Session |
| --- | --- | --- |
| What it is | the open line | what Discord remembers about your bot |
| Starts with | opening the WebSocket | Identify, and then `READY` |
| Its name | none | `session_id` |
| When the line breaks | it is gone | it lives on for a few minutes |

Think of a phone call with a friend. The call drops in the middle of a sentence. That was the connection. But your friend still knows who you are and what you talked about. That is the session. When you call again and say "It's me, I heard everything up to the dog", your friend goes on from there. You do not have to start again with your name.

## Resume: going on after a break

While the bot is away, Discord keeps the events for it. When the bot comes back, it asks for them. This is called Resume. Time goes from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/resume.svg"
</figure>

For this, the bot has to remember three things:

- the `session_id` from `READY`
- the `resume_gateway_url`, also from `READY`. This is the address where Discord wants this session back. A bot that goes to the normal address instead loses its connection more often.
- the number of the last event. This is what the numbers are for.

After Hello, the bot does not send Identify this time. It sends opcode 6:

```json
{
  "op": 6,
  "d": {
    "token": "the token of the bot",
    "session_id": "a1b2c3",
    "seq": 42
  }
}
```

Discord sends every event after number 42, in the right order. The last one is called `RESUMED`, and it says: that was all, from now on everything is new.

For your code, it looks as if nothing had happened. The events come a bit late, but they come. There is no second `READY`, and Resume does not count as one of the 1,000 new sessions a day. If you want to know about it, there is [`events.Resumed`][phobos.events.Resumed].

## When the session is lost

Sometimes there is nothing to go on with:

- The bot was away for too long. Discord keeps a session only for some minutes.
- The bot itself has said goodbye. More about this [below](#who-says-goodbye-and-how).
- A part of Discord had a problem and has forgotten the session.
- Your program has ended and started again. The session was in its memory, and that is empty now. Phobos does not write it into a file.

Then the bot starts a new session with Identify. `READY` comes again, and `GUILD_CREATE` for every server. So the bot knows again what its servers look like now. But the events from the time between are gone. Discord does not send them any more, and nobody can get them back over the gateway.

What you can do is ask with REST. This bot remembers the last message of each channel in which somebody has written since the start. After a new `READY`, it reads what it has missed there:

```python
last_seen: dict[int, int] = {}


@app.listen()
async def remember(event: events.MessageCreate) -> None:
    last_seen[event.channel_id] = event.id


@app.listen()
async def catch_up(event: events.Ready) -> None:
    for channel_id, message_id in list(last_seen.items()):
        messages = app.rest.history(channel_id, after=message_id, most=100)
        async for message in messages:
            print("missed:", message.id)
            newest = max(last_seen[channel_id], message.id)
            last_seen[channel_id] = newest
```

With `after=`, `history` starts with the first message that the bot has missed and goes on to the newest, here up to 100. This works because a newer message has a bigger ID. [IDs and permissions](ids-and-permissions.md) shows why. The last two lines write down what the bot has read, or it would report the same messages again after the next lost session. If somebody writes while the bot is reading, that one message can still come both ways. [Twice, or never](#twice-or-never) says what helps.

Most bots do not need this. If yours does, keep the IDs in a file or a database, so that they are still there after a restart.

## When Discord asks: Reconnect and Invalid Session

Discord does not always cut the line. There are two polite ways.

**Reconnect** is opcode 7. It means: "I have to close this line soon. Please come back." The bot closes the line itself, opens a new one and resumes. Discord sends this at any time, even before Hello.

**Invalid Session** is opcode 9. It means: "I do not accept this session." There are three reasons for it: an Identify that came too early, a Resume that is not possible, or a problem at Discord in the middle of a session. Its data is one word:

```json
{"op": 9, "d": false}
```

With `true`, the bot may try Resume once more. With `false`, which is much more common, it has to start a new session. In both cases, Phobos waits first, for at least one to five seconds. The wait is random, so that many bots do not come back at the same moment. After several breaks it is longer, and [below](#how-long-phobos-waits) you see how long.

## All close codes

When a WebSocket closes, the side that closes it can send a number, the close code. Discord has its own ones, from 4000 on.

After these, Phobos comes back by itself:

| Code | What it means | How Phobos goes on |
| --- | --- | --- |
| none, or 1006 | the line was cut, nobody said goodbye | Resume |
| 1000, 1001 | a normal end | Resume |
| 4000 | Discord does not know what went wrong | Resume |
| 4001 | the bot sent an opcode that does not exist, or wrong data with it | Resume |
| 4002 | the bot sent something that nobody can read, or more than 4,096 bytes | Resume |
| 4003 | the bot sent something before Identify, or the session has ended | Resume |
| 4005 | the bot sent Identify twice on one line | Resume |
| 4007 | the number in Resume was wrong | new session |
| 4008 | the bot sent more than 120 frames in a minute | Resume |
| 4009 | the bot was away for too long | new session |

Discord never sends 1006. It is the number that a library on your side shows when no code came. [The tiny client](gateway.md#a-tiny-gateway-client) prints it, for example. The log of Phobos says `The network cut it without a close code.`

You have to do nothing. If you see 4001, 4002, 4003, 4005 or 4008 again and again, Phobos has a mistake. Please [report it](https://github.com/artyyykiwi/phobos/issues). If Resume does not work after all, Discord answers with Invalid Session, and Phobos starts a new session.

After these, coming back would give the same answer again. So Phobos stops, and `app.run()` ends with an [`errors.GatewayClosedError`][phobos.errors.GatewayClosedError]:

| Code | What it means | What you do |
| --- | --- | --- |
| 4004 | the token is wrong | get a new one in the Developer Portal |
| 4010 | the shard numbers make no sense, or a very large bot has the wrong number of shards | look at `count` and `numbers`. See [Shards](sharding.md) |
| 4011 | too many servers for one connection | use [shards](sharding.md) |
| 4012 | Discord no longer speaks this version of the API | update Phobos |
| 4013 | the number of the intents has a switch that does not exist | use only names from [`intents.Intents`][phobos.intents.Intents] |
| 4014 | a privileged intent is not turned on for this bot | turn it on in the Developer Portal, or leave it out |

The error has the number in `code`, if your program wants to look at it.

If Discord invents a new code, Phobos treats it like 4000 and tries to resume.

## Who says goodbye, and how

The bot can close the line too, and then its code matters. If the bot sends 1000 or 1001, Discord ends the session at once and shows the bot as offline. After any other code, or none, Discord thinks that the bot will come back. The session stays for some minutes.

Phobos uses this:

- You stop the bot with Ctrl+C: Phobos sends 1000. The bot is offline at once.
- Phobos wants to come back, for example after a missing answer to a heartbeat: it sends 4000 and resumes.

This explains something that surprises many people. If you close the terminal window, pull the plug or kill the program in another way, nobody says goodbye. Then the bot still looks online for some minutes, although nothing runs any more.

## How long Phobos waits

Coming back at once is good if the line was fine for hours. It is bad if Discord has a problem and a million bots knock on its door every second. So Phobos looks at how the last connections went:

- After a connection that was fine for a long time, it comes back at once.
- If the next one breaks too, it waits up to 1 second, then up to 3, 7, 14, 27 and 47 seconds. If it goes on like this, a wait is about 2 minutes long, and never more than 3.
- Every wait is up to a quarter shorter, by chance, so that bots do not come back all together.
- Every two minutes that go well take one step back.

There is a hard reason for this too: [the limit of 1,000 new sessions a day](gateway.md#the-limits). With these waits, one connection cannot start more than about 730 in a day, whatever goes wrong. This works only while the program runs. If it ends and something starts it again at once, the new program knows nothing about the starts before. So [`bot.Bot`][phobos.bot.Bot] asks Discord before each start how many sessions are left. The log warns when less than a fifth of them would remain. If fewer than ten would remain, the bot does not start, because the token is worth more than one more try. The error says when the sessions come back.

Without `Bot`, for example with a `GatewayClient` alone, nobody asks. Then look at the number [yourself](gateway.md#the-limits), or let your system give up after some crashes, as [this file for systemd](../tutorial/running-it.md#4-let-systemd-start-it) does.

What your bot wants from the gateway in the meantime is not lost. `app.gateway.update_presence(...)` and `app.gateway.update_voice_state(...)` wait and go out as soon as the bot is back. REST is a different way to Discord and works all the time, so a handler that still runs can send its message.

## Twice, or never

Most of the time, every event comes exactly once. But you cannot rely on it, and it helps to know the cases.

### An event can come twice

- **`Ready` comes with every new session.** So a handler for it runs again after some lost connections, maybe after three weeks. Do not start things there that must start only once. [Give them to `app.run`](../guides/bot.md#do-something-before-it-connects) instead, which calls your function once, before the bot connects:

    ```python
    async def prepare() -> None:
        print("only once")


    app.run(prepare)
    ```

- **`GuildCreate` comes again** after every new session, and also when a server was away and is back. It does not mean that the bot is new there.
- **Your program runs twice.** Discord does not forbid it. Two programs with the same token are two sessions, and both get every event. So the bot answers twice. This happens when an old copy still runs on another computer or in another terminal.

If something must happen only once, let your data decide and not the event. For example, save the ID of a message that you have paid out coins for, and look there first.

### An event can be missing

- The session was lost, as above.
- The bot was not running.
- The bot does not have the [intent](../guides/intents.md) for it, or may not see the channel.
- Phobos could not read it. Then the log says `Skipped the event`, with the name of the field that was wrong. Please [report that](https://github.com/artyyykiwi/phobos/issues), because it is a mistake in Phobos.
- Your loop was too slow. This is possible only without a `bot.Bot`, and [the gateway page](gateway.md#what-goes-wrong) explains it.

Commands are a special case. A person waits for the answer, and Discord waits only 3 seconds. If somebody uses a command while the line is broken, your bot may get it too late. Then the person sees that the app did not respond, and has to use the command again.

## See it yourself

Start your bot, wait until it is online, and turn off the network of your computer. The bot may notice it only when the answer to a heartbeat is missing, so give it two minutes. Then turn the network on again. The log tells the story:

```text
2026-12-27 02:06:05 WARNING phobos.gateway   Lost the connection. Discord did not answer a heartbeat. Connecting again in 0.7 seconds
2026-12-27 02:06:05 WARNING phobos.gateway   Could not connect to Discord. ClientConnectorDNSError: Cannot connect to host gateway-example.discord.gg:443 ssl:default [Temporary failure in name resolution]. Connecting again in 2.1 seconds
2026-12-27 02:06:07 WARNING phobos.gateway   Could not connect to Discord. ClientConnectorDNSError: Cannot connect to host gateway.discord.gg:443 ssl:default [Temporary failure in name resolution]. Connecting again in 5.3 seconds
2026-12-27 02:06:13 WARNING phobos.gateway   Could not connect to Discord. ClientConnectorDNSError: Cannot connect to host gateway-example.discord.gg:443 ssl:default [Temporary failure in name resolution]. Connecting again in 11.1 seconds
2026-12-27 02:06:24 WARNING phobos.gateway   Could not connect to Discord. ClientConnectorDNSError: Cannot connect to host gateway.discord.gg:443 ssl:default [Temporary failure in name resolution]. Connecting again in 18.3 seconds
2026-12-27 02:06:42 INFO    phobos.gateway   The connection is back. Nothing was missed
```

The second and the third line name different computers. `gateway-example.discord.gg` is the `resume_gateway_url`, the address of the session. A real one looks a little different. If the bot does not get through there, every second try goes to the normal address, because Discord takes the session back there too.

## What goes wrong

Lines that start with `Lost the connection` or `Could not connect to Discord` are no error. The first one means that the bot was connected, and the second one that a try to connect did not work. Phobos writes them so that you know what happened, and it says when it tries again. If they come a few times a day, all is well.

### `Lost the connection. Discord asked for a new one.`

This was Reconnect. Nothing is wrong.

### `Lost the connection. Discord did not answer a heartbeat.`

The line was dead. If this comes often, the internet connection of the computer is bad.

### `Lost the connection.` again and again

Look at your own code. Maybe a function blocks the whole program. Then no heartbeat can go out, and Discord closes the line. `time.sleep(60)` does that, and so do a long calculation and libraries that cannot `await`, such as `requests`. Use `await asyncio.sleep(60)`, or put the slow function into a thread:

```python
def draw_picture() -> bytes:
    time.sleep(10)  # Something slow that cannot wait with `await`.
    return b"..."


picture = await asyncio.to_thread(draw_picture)
```

### `Could not connect to Discord. Discord refused the session.`

This was Invalid Session, mostly because the old session is over. Phobos then starts a new one. In the middle of a session, the line starts with `Lost the connection.` instead. If it comes at the start of a bot with shards, one of them has called too early. See [Shards](sharding.md#starting-in-turns).

### `Could not connect to Discord. ClientConnectorDNSError`

The computer has no internet, or it cannot find Discord. Phobos goes on trying, so you can repair the network and wait.

### `Could not connect to Discord. The server points to another address (status 302)`

Something answered, but it was not Discord's gateway. It said that the bot should go to another address. Phobos does not do that, because the other server would get the token. Look at `url`, if you have set it. If not, something in your network stands between the bot and Discord, such as a proxy.

### The bot answers everything twice

It runs twice. Look for the old program on every computer where you have ever started it, and stop it. If you cannot find it, press **Reset Token** in the Developer Portal. Then the old one stops working, and only the program with the new token goes on.

### The bot looks online, but it does nothing

If you have just killed the program, wait some minutes. Discord has not noticed it yet. If the program runs, look into its log. It says if the bot is connected.

--8<-- "help.md"

## Next

- [Shards](sharding.md): several sessions for one bot
- [REST calls and their limits](rest.md): the other way to Discord
- [Errors and logging](../guides/errors-and-logging.md): how to read the log
