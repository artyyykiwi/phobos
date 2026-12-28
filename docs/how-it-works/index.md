# How Discord works

This section is for curious people. You can write a whole bot without it. But when you know what happens between Discord and your bot, the errors explain themselves, and you see why some things are the way they are.

This page is the map. It follows one single command: Ada writes `/ping`, and the bot answers "Pong!". On the way, you meet nearly everything that the other pages explain.

## One /ping, step by step

Time goes from top to bottom. The numbers in the drawing are the steps below.

<figure class="diagram">
--8<-- "docs/assets/diagrams/ping-way.svg"
</figure>

### 1. Ada presses Enter

When Ada types `/`, her app shows a list of commands, and `/ping` is in it. The app did not ask your bot for that. Your bot uploaded the list to Discord earlier, with a name and a description for each command. [How commands get to Discord](interactions.md#how-commands-get-to-discord) tells more about it.

Ada presses Enter. Her app sends the command to Discord, and not to your bot. The two never talk to each other. The app does not even know where your bot runs.

### 2. Discord makes an interaction

Discord now writes down everything that a bot has to know: who it was, in which server and in which channel, and which command. This is called an *interaction*. It also gets two things that did not exist before:

- an **ID**, a long number that belongs to this interaction. [IDs and permissions](ids-and-permissions.md) shows how to read the time from it.
- a **token**, the key for the answer. It is not the token of your bot. It opens only this one interaction, and [only for 15 minutes](interactions.md#the-token-and-its-15-minutes).

### 3. The event goes over the gateway

When your bot started, it opened a line to Discord, and this line is still open. It is called [the gateway](gateway.md). Because of it, Discord can send something at any moment, and the bot does not have to ask. What arrives is text in a format called JSON. It looks like this, but longer:

```json
{
    "op": 0,
    "t": "INTERACTION_CREATE",
    "s": 42,
    "d": {
        "type": 2,
        "id": "1588346014924939267",
        "token": "aW50ZXJhY3Rpb24",
        "guild_id": "1",
        "channel_id": "2",
        "data": {"name": "ping"}
    }
}
```

| Part | What it says |
| --- | --- |
| `op` | what kind of message this is. 0 means that something happened, an event |
| `t` | what happened |
| `s` | the number of the event. Later events have larger numbers |
| `d` | the interaction, with the ID and the token from step 2 |

Discord's code calls a server a *guild*, so `guild_id` says in which server Ada is.

Such a line can break. Then the number in `s` tells Discord where the bot stopped listening. [Sessions and lost connections](sessions.md) explains that. A very large bot has several lines, and each one brings the events of some servers. These are [shards](sharding.md).

With this event, a clock starts. The bot has **3 seconds** for its first answer. After that, the token is worth nothing, and Ada reads that the app did not respond.

### 4. Phobos finds your function

Phobos turns the JSON into an object of Python, an [`events.InteractionCreate`][phobos.events.InteractionCreate]. It starts a task for it, so the next event does not have to wait for this one. Then it looks for the command with the name `ping`. If the command has options, Phobos reads what Ada has entered. If it has [checks](../guides/permissions-and-checks.md), rules such as "only for moderators", Phobos asks them whether Ada may use it.

[Inside Phobos](phobos-inside.md) goes through all these parts.

### 5. Your function runs

```python
@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")
```

This is the only part that you write, and [Commands](../guides/commands.md) shows all that it can be. It can also do something that takes long, such as asking a website. If there is no answer after 2 seconds, Phobos tells Discord that the bot is [thinking](interactions.md#thinking). Ada sees that, and now you have 15 minutes and not only 3 seconds.

### 6. The answer goes out over REST

Discord takes no answers over the gateway. So `context.respond` makes a new request to Discord, as a browser does when it sends a form. All these requests together are called [REST](rest.md). This one looks like this:

```text
POST /api/v10/interactions/1588346014924939267/aW50ZXJhY3Rpb24/callback
Content-Type: application/json

{"type":4,"data":{"allowed_mentions":{"parse":["users"]},"content":"Pong!"}}
```

The ID and the token from step 2 are in the address. They are enough, so this request does not carry the token of your bot. `"type": 4` means "show this message". And `allowed_mentions` is a safety belt from Phobos: even if the text had `@everyone` in it, nobody would get a notification because of that.

A bot may make 50 requests a second, and Phobos waits when there are more. Answers like this one do not count there.

### 7. Discord says yes

Discord answers with the number 204. It means: "Done, and there is nothing more to say." Now `await context.respond(...)` is over, and the next line of your function would run.

If Discord says no, the `await` raises an error instead. [What comes back](rest.md#what-comes-back) has the numbers, and [Where errors go](phobos-inside.md#where-errors-go) says who hears about it.

### 8. Everybody sees it

At the same time, Discord shows "Pong!" to Ada and to everybody else who can see the channel. If you write `context.respond("Pong!", private=True)`, only Ada sees it.

A new message is an event again. So Discord sends it over the gateway to the bots that want to hear about messages in this channel, and for them, step 3 begins.

## How long does it take?

| What | Time |
| --- | --- |
| Phobos: from the event to the first line of your function | less than 1 millisecond |
| Phobos: from `context.respond` to the finished request | less than 1 millisecond |
| Your function | as long as you make it |
| The ways between Discord and your bot, in steps 3, 6 and 7 | depends on where your bot runs |
| Phobos says "thinking" | after 2 seconds |
| The first answer must be there | within 3 seconds |
| The token ends, and with it every later answer | after 15 minutes |

The first two rows are measured with a small Discord on the same computer, so without the internet. A slow or busy computer needs longer, but the numbers stay small. So when a command feels slow, look at your function first, and then at the distance between your bot and Discord.

## The same without a gateway

A bot does not need the gateway for commands. It can also be a web server, and Discord calls it. Then only step 3 is different: the interaction comes as a request over HTTP, with a signature that proves that it is from Discord. Phobos says at once that it has arrived, and the answer for Ada goes out over REST as before.

Such a bot hears commands, clicks and forms, but not the messages that people write. [Over the gateway or over HTTP](interactions.md#over-the-gateway-or-over-http) compares the two, and the guide [Commands over HTTP](../guides/http-endpoint.md) has a whole program.

## The pages of this section

You can read them in any order. Each one starts simple and gets deeper, so stop where you have enough.

| Page | The questions that it answers |
| --- | --- |
| [The gateway](gateway.md) | How does Discord tell the bot what happens? What is a heartbeat? |
| [Sessions and lost connections](sessions.md) | What happens when the line breaks? Can an event get lost? |
| [Shards](sharding.md) | Why does a large bot need several lines? |
| [REST calls and their limits](rest.md) | How does the bot tell Discord what to do? Why does it sometimes have to wait? |
| [Interactions](interactions.md) | What is behind a command, a button and a form? Why only 3 seconds? |
| [How the login works](login.md) | How does a website know who you are, without your password? |
| [IDs and permissions](ids-and-permissions.md) | What is in an ID? How does Discord work out who may do what? |
| [Voice from zero](voice/start.md) | How does a bot play a song, and who can listen? A course in small steps. At the end, you have built a small voice client yourself |
| [Inside Phobos](phobos-inside.md) | Which parts does Phobos have? Where do errors go? |

Discord describes all of this too, in [its documentation for developers](https://docs.discord.com/developers). That is the place where new things appear first.

--8<-- "help.md"
