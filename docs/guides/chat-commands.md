# Chat commands

People can also use your [commands](commands.md) in an ordinary message, such as `!roll 20`. The `!` is called the prefix. You do not write these commands again: the same function answers `/roll` and `!roll`.

## Turn it on

A chat command needs two things: a prefix, and the right to read messages. Turn on **Message Content Intent** in the Developer Portal first, as [Intents](intents.md#turn-on-a-privileged-intent) shows. Then write both into the bot:

=== "Function"

    ```python title="bot.py"
    import random

    from phobos import bot
    from phobos import intents

    app = bot.Bot(
        intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
        prefix="!",
    )


    @app.command(aliases=["dice"])
    async def roll(context: bot.Context, sides: int = 6) -> None:
        """Roll a die."""
        await context.respond(f"You rolled {random.randint(1, sides)}.")


    app.run()
    ```

=== "Class"

    ```python title="bot.py"
    import random
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import intents

    app = bot.Bot(
        intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
        prefix="!",
    )


    class Roll(commands.Command):
        name = "roll"
        description = "Roll a die"
        aliases = ("dice",)
        sides = commands.integer("How many sides", default=6)

        @override
        async def run(self, context: bot.Context) -> None:
            await context.respond(f"You rolled {random.randint(1, self.sides)}.")


    app.add(Roll())

    app.run()
    ```

Now `/roll`, `!roll`, `!roll 20` and `!dice 20` all work. An alias is one more name for a command. It works only in chat, because Discord has no aliases.

The bot answers with a reply to the message. The answer pings nobody, except the person who asked, if their name is in the text.

## Slash or chat

Slash commands are easier for people. Discord shows them in a list, explains the options, and checks what people enter. They also need no intent. So use chat commands as something extra, for people who like to type.

You can turn off one of the two for each command:

```python
@app.command(chat=False)
async def settings(context: bot.Context) -> None:
    """Change my settings."""
    await context.respond("Here they are.", private=True)


@app.command(slash=False)
async def secret(context: bot.Context) -> None:
    """Find the hidden command."""
    await context.respond("You have found me.")
```

In a class, write `chat = False` or `slash = False`. Commands of a right click never work in chat, because they need something to click on.

## Choose a prefix

| You write | What works |
| --- | --- |
| `prefix="!"` | `!roll` |
| `prefix=("!", "?")` | `!roll` and `?roll` |
| `prefix="mars "` | `mars roll` |
| `prefix=()` | only `@YourBot roll` |
| nothing | no commands in chat |

People can always mention the bot in the place of the prefix. Capitals do not matter in the name of a command, and there may be a space after the prefix.

### A prefix for each server

If every server should have a prefix of its own, write a `chat.ChatReader` and leave out the `prefix` of the bot:

```python title="bot.py"
from typing import override

from phobos import bot
from phobos import chat
from phobos import events
from phobos import intents
from phobos import permissions

prefixes: dict[int, str] = {}


class Reader(chat.ChatReader):
    @override
    async def prefix_for(self, event: events.MessageCreate) -> chat.Prefix:
        return prefixes.get(event.guild_id or 0, "!")


app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
)
app.add_listener(Reader(app.commands, app.rest))


@app.command(needs=permissions.Permissions.MANAGE_GUILD)
async def prefix(context: bot.Context, new: str) -> None:
    """Choose what stands before my commands."""
    if context.guild_id is not None:
        prefixes[context.guild_id] = new
    await context.respond(f"Write `{new}` from now on.")


app.run()
```

Only people who may manage the server can change it, because of [`needs`](permissions-and-checks.md). In a real bot, the prefixes belong into a database. Phobos calls `prefix_for` for every message that a person writes, so do not ask the database each time. Keep the prefixes in a dictionary too, as here.

## How words become options

In a slash command, each option has a field of its own. In chat, there is only one line. Phobos goes through the words from left to right:

- The words fill the options in the order that Discord shows: first the required ones, then the others.
- If the last option is a text, it gets everything that is left. For all others, people put several words into double quotes: `!play "Here Comes the Sun" 3`.
- An empty pair of quotes, `""`, skips an option that has a default.
- For yes or no, these words work: `yes`, `y`, `true`, `on`, `1`, and `no`, `n`, `false`, `off`, `0`.
- A time such as `2h30m` is one word. With spaces, it needs quotes, except at the end.
- A person, a channel or a role can be a mention or an ID. An option with the type `models.Member` needs the mention.
- With `models.User`, `models.Role` or `models.Channel`, you get the whole object, as in a slash command. Phobos may have to ask Discord for it. A role must be one of this server.
- A channel must be in this server, and the person must be able to see it. Otherwise, somebody could write the ID of a hidden channel, or of a channel in another server where your bot is. In a direct message, there is no channel to choose.
- Files come from the message itself. The first one fills the first option for a file.
- Choices work by what people read, or by the value behind it.

All limits that you have set count here too. If something does not fit, the person reads what is wrong and how to write it:

```text
`sides` must be a whole number. Usage: `!roll [sides]`
```

`[sides]` can be left out, and `<sides>` cannot. Your function does not run in this case. Whoever may not use the command reads only that.

There are no suggestions in chat. If a command has [suggestions](commands.md#suggest-while-someone-types), people can write anything, so check it in the command.

Commands in a group work as well: `!music start Moonlight`. If someone writes only `!music`, the bot lists what can follow. It lists nothing for people who may not use the group.

## What is different in chat

You write `context.respond` as always. But a message is not a slash command, so a few things behave in another way:

| | Slash command | Chat command |
| --- | --- | --- |
| `private=True`, `ephemeral=True` | only the person sees the answer | the answer goes to the person as a direct message |
| the command takes longer than 2 seconds | "thinking" | the bot is "typing" |
| `context.update(...)`, `context.delete()` | is about the first answer | the same |
| `context.open_form(...)` | opens a form | the person reads that they should use the slash command |
| `context.fetch_permissions()` | Discord has sent them already | asks Discord, so it is a little slower |
| an option for a channel | Discord offers the channels | Phobos asks Discord whether the person sees the channel |
| a check says no, or an option is wrong | only the person reads why | the bot replies in the channel |
| `needs=` | Discord hides the command too | only the check |
| `nsfw=True` | Discord looks at the channel | Phobos does it, and that is a call for each use |
| the command does not answer | the person reads `Done.` | nothing happens |

In chat, `context.message` is the message with the command. After a slash command, it is `None`. This command deletes it:

```python
@app.command()
async def say(context: bot.Context, text: str) -> None:
    """Let the bot say something."""
    if context.message is None:
        await context.respond(text)
        return
    await context.message.delete()
    await context.message.respond(text)
```

To delete messages of others, the bot needs the permission Manage Messages.

Not every message starts a command. Phobos ignores other bots, webhooks, and messages that somebody changed later. It also says nothing about a name that it does not know. In a server with several bots, the message may be for another one.

## Without MESSAGE_CONTENT

Discord always shows your bot the messages that mention it, and direct messages. So this bot reads `@YourBot roll 20` without any privileged intent:

```python
app = bot.Bot(prefix=())
```

## Without a bot

The `chat` part also works alone. It needs a list of commands and something that sends the answers. [chat_alone.py](https://github.com/artyyykiwi/phobos/blob/main/examples/chat_alone.py) is a whole program without `bot.Bot`.

If the answers should look different everywhere, extend [`chat.ChatContext`][phobos.chat.ChatContext] and return your class from `build_context` of the reader. This one does not reply, but writes an ordinary message:

```python
class Plain(chat.ChatContext):
    @override
    async def send(self, message: layouts.Message, *, private: bool) -> None:
        if private:
            await super().send(message, private=True)
        else:
            await self.event.respond(message)


class PlainReader(chat.ChatReader):
    @override
    def build_context(self, event: events.MessageCreate) -> bot.Context:
        return Plain(event, app.rest)


app.add_listener(PlainReader(app.commands, app.rest, prefix="!"))
```

This `send` returns nothing, so nobody can change such an answer later. If your commands need `answer.edit(...)`, return a [`interactions.Answer`][phobos.interactions.Answer] of your own.

## Test it

`testing.say` writes a message to a bot with the prefix `!`, and returns the texts of the answers:

```python
@app.command()
async def add(context: bot.Context, a: int, b: int) -> None:
    """Add two numbers."""
    await context.respond(str(a + b))


async def test_adding_in_chat() -> None:
    assert await testing.say("!add 2 3", add) == ["5"]

    (answer,) = await testing.say("!add 2", add)
    assert answer == "`b` is missing. Usage: `!add <a> <b>`"
```

## What goes wrong

### `Without the intent MESSAGE_CONTENT, a command with the prefix works only in direct messages.`

This is a warning in the log. The bot has a prefix, but Discord does not show it what people write. Add the intent to the bot, and turn it on in the portal. See [Intents](intents.md#turn-on-a-privileged-intent).

### Nothing happens after `!roll`

1. Try `@YourBot roll`. If that works, the intent is missing. With a `ChatReader` of your own, no warning tells you.
2. Look at the prefix. Without the setting `prefix`, there are no chat commands.
3. Look at the name. The bot says nothing about names that it does not know.
4. Can the bot read and write in this channel?
5. Does your command answer? If you have forgotten `await context.respond(...)`, there is no answer and no warning in chat.

### `There are too many words. Usage: ...`

The person has written more words than the command has options. If one option should get a whole sentence, make it the last one, and give it the type `str`. Otherwise, people need quotes.

### `` `who` must be a mention of someone who is in this server. ``

An option with the type `models.Member` needs a real mention in chat. If an ID should work too, take `models.User`, or `commands.UserId` if the ID is enough for you.

### `` `where` must be a channel of this server that you can see. ``

The channel is in another server, it is hidden from this person, or it does not exist. The answer is always the same, so that nobody can find out which channels there are. If the person does see the channel, there are two more reasons:

- The bot cannot look. It must see the channel too, and in a voice channel it needs the permission Connect.
- It is a private thread. Phobos cannot know who has an invitation. So only people with the permission Manage Threads can name one from outside. Inside the thread, everybody can.

If Discord cannot answer Phobos at that moment, the command does not run either. The person reads `Something went wrong.`, and the log says why. [`handles_errors`](errors-and-logging.md#handle-an-error-yourself) gets no such error, because the command has not begun.

### `A chat message cannot open a form, so please use the slash command instead.`

Discord opens a form only after a slash command or a click. If your command is about a form, write `chat=False`.

### `This answer is only for you, but I cannot send you a direct message.`

The answer is private, and the person takes no direct messages from this server. Nobody has seen the answer. The person can use the slash command.

### `A prefix cannot be empty, or every message would be a command. If only a mention should work, use prefix=().`

You have written `prefix=""`. Take a sign, or `()`.

--8<-- "help.md"

## Next

- [Commands](commands.md) has everything about options and groups.
- [Intents](intents.md#read-the-text-of-messages) says which messages your bot can read.
- [Permissions and checks](permissions-and-checks.md) works for chat commands too.
