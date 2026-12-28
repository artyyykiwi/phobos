# Events

An event is a short message from Discord to your bot. Someone wrote something, a channel is new, a member has left: each of these is an event. You say which ones you want, and Phobos calls your function every time.

## The smallest example

```python title="bot.py"
from phobos import bot
from phobos import events

app = bot.Bot()


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    if event.author.bot:
        return
    print(event.author.display_name, "wrote a message.")
    if app.me in event.mentions:
        await event.respond("Hello!")


app.run()
```

- `@app.listen()` tells the bot to call the function below it when something happens. Such a function is called a handler.
- `event: events.MessageCreate` says for what. [`events.MessageCreate`][phobos.events.MessageCreate] is a new message. The name of the function is free, but the type is not.
- `async def` lets the bot do other work while this function waits for something.
- `event.author` is the person who wrote. The first `if` skips other bots, and also your own. Without it, two bots could answer each other for ever.
- `await event.respond(...)` writes into the same channel.

## The events that you need most

| It happens | Event | What it needs |
| --- | --- | --- |
| Someone writes, changes or deletes a message | `events.MessageCreate`, `events.MessageUpdate`, `events.MessageDelete` | for the text, the intent `MESSAGE_CONTENT` |
| Someone reacts, or takes a reaction back | `events.MessageReactionAdd`, `events.MessageReactionRemove` | |
| Someone joins or leaves the server | `events.GuildMemberAdd`, `events.GuildMemberRemove` | the intent `GUILD_MEMBERS` |
| A member gets a role or another name | `events.GuildMemberUpdate` | the intent `GUILD_MEMBERS` |
| Someone joins or leaves a voice channel | `events.VoiceStateUpdate` | |
| A channel or a thread is new | `events.ChannelCreate`, `events.ThreadCreate` | |
| Someone bans a person | `events.GuildBanAdd` | the permission Ban Members or View Audit Log |
| A moderator does anything | `events.GuildAuditLogEntryCreate` | the permission View Audit Log |
| Your bot is online and knows its servers | [`bot.Started`][phobos.bot.Started] | |
| A server is there: after each start, and when your bot joins one | `events.GuildCreate` | |

Discord's code calls a server a guild, so the names do too. An intent is a switch for a group of events, and you have to turn some of them on in the Developer Portal. [Intents](intents.md) explains them.

The [reference](../reference/events/index.md) lists every event. The names are those of Discord, only written differently: `TYPING_START` is `events.TypingStart`.

Two kinds are special. If Discord invents an event that your version of Phobos does not know, it comes as [`events.UnknownEvent`][phobos.events.UnknownEvent]. And a few events, such as `events.ApplicationAuthorized`, never come over the connection of the bot. Discord sends them only to a web address of yours, as [Commands over HTTP](http-endpoint.md) shows. If your bot listens for one of these, the log has a warning.

## What is in an event

Everything that Discord sent is an attribute of the event. Your editor shows the list when you write `event.` and wait. Many events are more than that. A `MessageCreate` is a whole message, and a `GuildMemberAdd` is a whole member. So they can do the same things:

```python
NEWCOMER_ID = 1100000000000000000  # The ID of a role of yours.


@app.listen()
async def welcome(event: events.GuildMemberAdd) -> None:
    await event.add_role(NEWCOMER_ID)


@app.listen()
async def pin_it(event: events.MessageReactionAdd) -> None:
    if event.emoji == "\N{PUSHPIN}":
        message = await event.fetch_message()
        await message.pin()
```

The first function gives a role to every new member. It needs the intent `GUILD_MEMBERS` and the permission Manage Roles. The second one pins a message when someone reacts with a pin. A reaction brings only the ID of the message, so `event.fetch_message()` asks Discord for the rest. This needs the permissions Read Message History and Pin Messages. [Models](models.md) shows what messages, members and channels can do.

Some events tell you less than you may expect:

- After `MessageDelete` and `GuildRoleDelete`, only IDs are left. If you want to know what was deleted, somebody has to remember it before that. The [cache](cache.md#messages-and-what-was-there-before) does that for roles, and also for messages if you ask it to: `app.cache.before(event)`.
- `MessageUpdate` has the new text, and not the old one. It also comes when nobody has changed the text, for example when Discord adds the preview of a link. `event.edited_timestamp` is `None` if the text was never changed.
- `event.guild_id` is `None` in a direct message.
- `GuildDelete` also comes when a server of Discord has a problem. Then `event.is_outage` is true, and your bot is still a member.

You cannot change an event. It is a note about something that has happened.

### When the answer takes a while

A person who writes a message does not see that your bot works on it. `event.typing()` shows "is typing ..." until the block ends:

```python
@app.listen()
async def weigh(event: events.MessageCreate) -> None:
    if event.author.bot or not event.attachments:
        return
    async with event.typing():
        data = await event.attachments[0].read()
    await event.respond(f"This file has {len(data):,} bytes.")
```

[Models](models.md#files) has more about files.

## Several events in one function

Related events have a common class. This function hears every change of a role:

```python
@app.listen()
async def watch_roles(event: events.RoleEvent) -> None:
    if isinstance(event, events.GuildRoleDelete):
        print("A role is gone.")
    else:
        print("A role is new, or it has changed.")
```

The groups that you need most are `events.MessageEvent`, `events.ReactionEvent`, `events.ChannelEvent`, `events.ThreadEvent`, `events.RoleEvent` and `events.MemberEvent`. The [reference](../reference/events/index.md) has the others, right above the events that belong to them. Every event belongs to [`events.Event`][phobos.events.Event]. With that one, a function hears everything:

```python
@app.listen()
async def show(event: events.Event) -> None:
    print(type(event).__name__)
```

This is a good way to find out which event you need. Start the bot, do the thing in Discord, and look at the terminal.

For events without a common class, use `app.subscribe` once for each:

```python
async def count(event: events.GuildBanAdd | events.InviteCreate) -> None:
    print("One more", type(event).__name__)


app.subscribe(events.GuildBanAdd, count)
app.subscribe(events.InviteCreate, count)
```

## Choose your style

There are several ways to write the same thing. None of them is better, and you can mix them. If your code has to remember something between two events, a class gives it a place:

=== "Function"

    ```python
    counts = collections.Counter[int]()


    @app.listen()
    async def count_messages(event: events.MessageCreate) -> None:
        counts[event.channel_id] += 1


    @app.listen()
    async def report(event: events.ChannelDelete) -> None:
        print(event.name, "had", counts.pop(event.id, 0), "messages.")
    ```

=== "Class"

    ```python
    class Statistics(listeners.Listener):
        def __init__(self) -> None:
            self.counts = collections.Counter[int]()

        @listeners.listen()
        async def count_messages(self, event: events.MessageCreate) -> None:
            self.counts[event.channel_id] += 1

        @listeners.listen()
        async def report(self, event: events.ChannelDelete) -> None:
            number = self.counts.pop(event.id, 0)
            print(event.name, "had", number, "messages.")


    app.add_listener(Statistics())
    ```

    In a class, the mark is `@listeners.listen()` and not `@app.listen()`, because the object does not exist yet. `app.add_listener` adds the object with all its methods. The brackets after `Statistics` make the object, so do not forget them.

There are four more ways:

- `@app.listen(events.MessageCreate)` names the event above the function. It is good to read when the function is long.
- `app.subscribe(events.MessageCreate, function)` adds a function that stands somewhere else, for example in another file.
- In a [`listeners.NamedListener`][phobos.listeners.NamedListener], the name of the method says which event it hears.
- A [`listeners.EventHandler`][phobos.listeners.EventHandler] is a class for exactly one event.

```python
class Doors(listeners.NamedListener):
    async def on_guild_create(self, event: events.GuildCreate) -> None:
        print("I am in", event.name)

    async def on_guild_delete(self, event: events.GuildDelete) -> None:
        if not event.is_outage:
            print("Gone:", event.id)


class Topics(listeners.EventHandler[events.ChannelUpdate]):
    event_type = events.ChannelUpdate

    @override
    async def handle(self, event: events.ChannelUpdate) -> None:
        print(event.name, "is about", event.topic)


app.add_listener(Doors())
app.add_listener(Topics())
```

The name is `on_` and then the name of the event in small letters. If you write it wrong, Phobos says so before the bot starts.

[every_style.py](https://github.com/artyyykiwi/phobos/blob/main/examples/every_style.py) is one bot with all of them.

## Wait for the next event

Sometimes one function needs an answer in the middle of its work. `wait_for` waits for one event:

```python
@app.command()
async def feedback(context: bot.Context) -> None:
    """Tell us what you think."""
    await context.respond("Write your opinion in the next minute.")
    try:
        answer = await app.wait_for(
            events.MessageCreate,
            seconds=60,
            author=context.user,
            channel_id=context.channel_id,
        )
    except TimeoutError:
        await context.respond("That took too long.")
        return
    await answer.react("\N{THUMBS UP SIGN}")
```

`author` and `channel_id` are fields of the event. Only a message from this person in this channel is the right one. Without them, the first message of anybody would count. You can write any field of the event, and an ID in the place of the object. An emoji can be a text, such as `emoji="👍"`. If a value could never fit, Phobos says so at once, and nobody waits for nothing.

If you need more than "is the same", pass a function. It says whether an event is the right one:

```python
async def wait_for_a_question() -> events.MessageCreate:
    return await app.wait_for(
        events.MessageCreate,
        lambda event: event.content.endswith("?"),
        seconds=60,
    )
```

`stream` gives you all events until the block ends. It takes the same fields and the same function:

```python
@app.command()
async def applause(context: bot.Context) -> None:
    """Count the reactions of the next half minute."""
    question = await context.respond("React to this!")
    message = await question.fetch_message()
    count = 0
    with app.stream(
        events.MessageReactionAdd, message_id=message.id
    ) as reactions:
        try:
            async with asyncio.timeout(30):
                async for _ in reactions:
                    count += 1
        except TimeoutError:
            await context.respond(f"{count} reactions.")
```

!!! tip "For a question, a button is often better"

    `wait_for` forgets everything when the bot restarts, and people have to type. Buttons and forms do not have these two problems. See [Buttons, menus and forms](components.md).

## Stop listening

`app.subscribe` and `app.add_listener` return a function. Call it, and the bot does not listen any more:

```python
async def shout(event: events.MessageCreate) -> None:
    print("New message!")


stop = app.subscribe(events.MessageCreate, shout)
stop()
```

If you want to turn a whole feature on and off, put it into a [plugin](plugins.md).

## Events of your own

One part of your bot can tell another part that something happened. Write a class for the event, and send it with `app.dispatcher.dispatch`:

```python
@dataclasses.dataclass(frozen=True)
class LevelUp(events.Event):
    user_id: int
    level: int


@app.listen()
async def celebrate(event: LevelUp) -> None:
    user = await app.rest.get_user(event.user_id)
    await user.send(f"You are at level {event.level} now.")


@app.command()
async def cheat(context: bot.Context) -> None:
    """Go up one level."""
    app.dispatcher.dispatch(LevelUp(user_id=context.user.id, level=2))
    await context.respond("Look at your direct messages.")
```

All styles work with your own events, except for `NamedListener`. It knows only the names of Discord.

`dispatch` starts the functions and does not wait for them.

## What you can rely on

- **Functions run at the same time.** Each call has a task of its own. If one takes a minute, the others go on. So a later event can be finished first.
- **Your own actions are events too.** When your bot writes a message or adds a reaction, it gets the event for it. Compare `event.author.bot`, or `event.user_id == app.me.id` for a reaction.
- **`GuildCreate` does not mean that the bot is new in the server.** It comes for every server after each start, and when a server is back after a problem. `event.is_new` is true only if the bot was added just now.
- **`events.Ready` can come again.** Discord sends it for every new session, and nobody knows when the next one starts. For work that must happen only once, take [`bot.Started`](bot.md#do-something-before-it-connects).
- **An event can come twice, or not at all.** This is rare, and it is the price for a bot that connects again by itself. [Twice, or never](../how-it-works/sessions.md#twice-or-never) shows what to do about it.
- **One error does not stop the bot.** The error goes into the log, and the next event comes as usual.
- **Do not use `time.sleep`.** It stops the whole bot, also the connection. Use `await asyncio.sleep(...)`.

A function can also ask for things that your bot shares, such as a database. Add a parameter for it, as [Shared values](shared-values.md) shows.

## Test it

A function with `@app.listen()` stays a normal function, so a test can call it. `testing.message` makes the event, and `context.rest.calls` shows what the function asked of Discord:

```python
@app.listen()
async def be_polite(event: events.MessageCreate) -> None:
    if event.content == "hello":
        await event.respond("Hello!")


async def test_the_bot_is_polite() -> None:
    context = testing.FakeContext()

    await be_polite(testing.message("hello", context))

    (call,) = context.rest.calls
    assert call.name == "send"
    assert call.arguments[1] == "Hello!"
```

[Testing](testing.md) has more.

## What goes wrong

### Nothing happens, and there is no error

Go through this list from the top:

1. Does the log say `Online as`? If not, the bot is not connected.
2. Is `app.run()` the last line of the file? Functions below it are never added.
3. Can the bot see the channel? In a private channel, it needs a role that may read there.
4. Does the event need an intent? [Intents](intents.md) has the table.
5. Listen for `events.Event` as above. If the event is not in the list, Discord does not send it.

### `welcome would never hear GuildMemberAdd. Write intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS, and turn it on in Discord's developer portal.`

This event needs an intent that your bot does not ask for. Do what the text says, and see [Intents](intents.md#turn-on-a-privileged-intent) for the portal. Phobos looks at this before the bot connects. For `app.wait_for` and `app.stream`, it looks when you call them, and the text starts with `wait_for` or `stream`.

### The text of a message is empty

`event.content` is `""`, although the person wrote something. Your bot may not read messages in servers. It needs the intent [`MESSAGE_CONTENT`](intents.md#read-the-text-of-messages). The log says so once, when the first message of this kind comes.

### `greet: the type of the first parameter must be one event class.`

You have written `@app.listen()`, but not which event you want. Write the type: `event: events.MessageCreate`. The text also comes when the type is no event, or when there are several with a `|` between them.

### `greet gets MessageCreate, but its parameter has the type MessageDelete. Change one of them.`

The decorator and the parameter name two different events. Change one, or write `@app.listen()` without a name.

### `greet: write it with async def, so it can wait.`

Put `async` in front of `def`.

### `greet: nothing fills 'name'.`

Phobos passes in only the event. Every other parameter needs a default, or the type `shared.Shared[...]`.

### `Greeter.on_mesage_create fits no event. Did you mean on_message_create?`

In a `NamedListener`, each method that starts with `on_` has to be the name of an event. If the names are those of another library, they can be different: Discord calls a new member `GUILD_MEMBER_ADD`, so the method is `on_guild_member_add`.

### `Greeter is a class. Add an object, such as Greeter().`

The brackets are missing in `app.add_listener(Greeter())`.

### `Greeter has no handler. Mark a method with @listeners.listen, or extend NamedListener.`

No method of the class has a mark. Write `@listeners.listen()` above each one that should hear an event.

### `greet: Python does not know 'evnts' in the type of 'event'.`

The name is written wrong, or its import is missing. It also happens when the import stands below `if TYPE_CHECKING:`. Phobos has to read the type while the bot runs, so it needs [a normal import](typing.md#the-types-that-phobos-reads).

### `greet failed on MessageCreate`

This is in the log, with a traceback below it. Your function raised an error. The last line of the traceback says which one, and the lines above it say where. The content of the event is not in the log, because it may be private.

### `AttributeError: immutable type: 'MessageCreate'`

Your code tries to change the event, as in `event.content = "..."`. Put the new value into a variable of your own.

--8<-- "help.md"

## Next

- [Intents](intents.md) decides which events you get.
- [Models](models.md) shows what you can do with a message, a member or a channel.
- [Timers](timers.md) starts something at a time, and not after an event.
