# Commands

A command is something that people start by its name. They write `/roll` in Discord, choose it from the list, fill in the options and press Enter. Then Discord tells your bot, and your function answers. These commands work without any [intent](intents.md).

## The smallest command

You can write a command as a function or as a class. Both do the same:

=== "Function"

    ```python title="bot.py"
    import os
    import random

    from phobos import bot
    from phobos import interactions

    app = bot.Bot(os.environ["DISCORD_TOKEN"])


    @app.command()
    async def roll(context: interactions.Context, sides: int = 6) -> None:
        """Roll a die."""
        await context.respond(f"You rolled {random.randint(1, sides)}.")


    app.run()
    ```

    The name of the function is the name of the command. The first line in `"""` is the text that people read in the list. Every parameter after `context` is an option that they can fill in.

=== "Class"

    ```python title="bot.py"
    import os
    import random
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import interactions

    app = bot.Bot(os.environ["DISCORD_TOKEN"])


    class Roll(commands.Command):
        name = "roll"
        description = "Roll a die"
        sides = commands.integer("How many sides", default=6)

        @override
        async def run(self, context: interactions.Context) -> None:
            await context.respond(f"You rolled {random.randint(1, self.sides)}.")


    app.add(Roll())

    app.run()
    ```

    `name` and `description` are what people read in the list. Each option is an attribute of the class. In `run`, `self.sides` is what the person has entered. `app.add` gets an object, so do not forget the brackets after `Roll`.

    `@override` says that the class of Phobos has a `run` too. It is only [for your tools](typing.md#types-in-a-class), and the command works without it.

The name can have 1 to 32 small letters, digits, `-` and `_`. The description can have up to 100 characters. If the name should be different from that of the function, write it into the brackets: `@app.command("throw-dice", "Roll some dice")`.

If you do not know which one to take, start with functions. A class is good for a big command, because it can have more methods, and another class can build on it.

## Answer

[`context.respond`][phobos.interactions.Context.respond] sends the answer. You can call it more than once, and each call is one more message:

```python
@app.command()
async def breakfast(context: interactions.Context) -> None:
    """Make breakfast."""
    await context.respond("I am making coffee.")
    await context.respond("It is ready.")
    await context.respond("There is no sugar left.", private=True)
```

With `private=True`, only the person who used the command sees the message. If that is true for all answers of a command, write `@app.command(ephemeral=True)`, or `ephemeral = True` in a class.

`context.update` changes the first answer instead of adding one. Both return nothing. If you need the message itself, for example to react to it, send it with `app.rest.send_message(channel_id, "...")`, which returns it. The command still needs an answer of its own.

Text is not everything that you can send: [Messages and layouts](layouts.md) has embeds, files and more, and [Buttons, menus and forms](components.md) has buttons and forms.

Discord waits only 3 seconds for the first answer. You do not have to think about that. If your command has no answer after 2 seconds, Phobos tells Discord that the bot is thinking. After that, you have 15 minutes. [Interactions](../how-it-works/interactions.md#thinking) explains what happens there.

The `context` also knows who asks, and where:

| You write | You get |
| --- | --- |
| `context.user` | the person |
| `context.member` | the person with their roles in this server. `None` in a direct message |
| `context.guild_id`, `context.channel_id` | where it is. Discord's code calls a server a guild |
| `await context.fetch_guild()` | the whole server. In a direct message, the person reads that the command works only in a server |
| `await context.fetch_permissions()` | what the person may do in this channel |

## Options

The type of a parameter decides what people can enter. Discord checks it before your bot hears anything:

| Type in a function | In a class | What people enter | What you get |
| --- | --- | --- | --- |
| `str` | `commands.string(...)` | text | the text |
| `int` | `commands.integer(...)` | a whole number | the number |
| `float` | `commands.number(...)` | any number | the number |
| `bool` | `commands.boolean(...)` | True or False | the same |
| `Literal["tea", "coffee"]` | `commands.string(..., choices=[...])` | one of these words | the word |
| `models.Member` | `commands.member(...)` | a member of the server | [the member](models.md), with roles |
| `commands.UserId` | `commands.user(...)` | anybody | the ID of the person |
| `commands.ChannelId` | `commands.channel(...)` | a channel | its ID |
| `commands.RoleId` | `commands.role(...)` | a role | its ID |
| `models.Attachment` | `commands.attachment(...)` | a file | its name, its size and [its address](#take-a-file) |

In the table, `...` stands for the description and other settings.

There are no other types. For something else, such as a date, take a `str`, read it in the command, and [say no](#when-something-fails) if it does not fit.

An option is required if it has no default. With a default, people can leave it out. If you want to know whether they did, take `None`:

=== "Function"

    ```python
    @app.command()
    async def hug(
        context: interactions.Context,
        who: models.Member,
        reason: str | None = None,
    ) -> None:
        """Give someone a hug."""
        text = f"A hug for {who.mention}"
        if reason is not None:
            text += f", because {reason}"
        await context.respond(f"{text}.")
    ```

=== "Class"

    ```python
    class Hug(commands.Command):
        name = "hug"
        description = "Give someone a hug"
        who = commands.member("Who gets it")
        reason = commands.string("Why", default=None)

        @override
        async def run(self, context: interactions.Context) -> None:
            text = f"A hug for {self.who.mention}"
            if self.reason is not None:
                text += f", because {self.reason}"
            await context.respond(f"{text}.")


    app.add(Hug())
    ```

One command takes at most 25 options. Discord wants the required ones first, and Phobos sorts them for you.

### Say what an option means

In a class, each option has its description already. In a function, the shortest way is a list with `Args:` in the text of the function:

```python
@app.command()
async def remind(
    context: interactions.Context, text: str, minutes: int = 10
) -> None:
    """Remind me of something.

    Args:
        context: Where to answer.
        text: What you want to remember
        minutes: How long to wait
    """
    await context.respond(f"I will tell you in {minutes} minutes.")
    await asyncio.sleep(minutes * 60)
    await context.user.send(text)
```

Without a description, people see the name of the option.

This reminder is lost if the bot stops in the meantime. For something that has to go on after a restart, see [Timers](timers.md).

### Set limits

In the first example, someone can enter a die with 0 sides, and the command fails. The functions of the table above can set a limit. In a function, they stand in `Annotated`, right behind the type:

=== "Function"

    ```python
    @app.command()
    async def dice(
        context: interactions.Context,
        sides: Annotated[
            int, commands.integer("How many", min_value=2, max_value=100)
        ] = 6,
        note: Annotated[str, commands.string("A note", max_length=50)] = "",
    ) -> None:
        """Roll a die."""
        await context.respond(f"{random.randint(1, sides)} {note}")
    ```

=== "Class"

    ```python
    class Dice(commands.Command):
        name = "dice"
        description = "Roll a die"
        sides = commands.integer("How many", min_value=2, max_value=100, default=6)
        note = commands.string("A note", max_length=50, default="")

        @override
        async def run(self, context: interactions.Context) -> None:
            number = random.randint(1, self.sides)
            await context.respond(f"{number} {self.note}")


    app.add(Dice())
    ```

Discord then shows the limit to the person, and does not send anything else. Your code can rely on it.

### Offer choices

`Literal` is the short way. With `choices`, people read one thing, and your code gets another:

```python
@app.command()
async def paint(
    context: interactions.Context,
    color: Annotated[
        int, commands.integer("Which color", choices={"Red": 1, "Blue": 2})
    ],
    size: Literal["small", "large"] = "small",
) -> None:
    """Paint a picture."""
    await context.respond(f"Color {color}, {size}.")
```

An option can have up to 25 choices.

### Suggest while someone types

If there are more than 25 choices, or if they change, let your code suggest some. `autocomplete=True` asks for that:

=== "Function"

    ```python
    songs = ["Moonlight", "Moon River", "Here Comes the Sun"]


    @app.command()
    async def play(
        context: interactions.Context,
        song: Annotated[str, commands.string("Which", autocomplete=True)],
    ) -> None:
        """Play a song."""
        if song not in songs:
            raise errors.CheckFailedError("I do not have this song.")
        await context.respond(f"Now you hear {song}.")


    @play.suggests
    async def suggest_songs(option: str, text: str) -> commands.Suggestions:
        return [song for song in songs if text.lower() in song.lower()]
    ```

=== "Class"

    ```python
    songs = ["Moonlight", "Moon River", "Here Comes the Sun"]


    class Play(commands.Command):
        name = "play"
        description = "Play a song"
        song = commands.string("Which", autocomplete=True)

        @override
        async def suggest(self, option: str, text: str) -> commands.Suggestions:
            return [song for song in songs if text.lower() in song.lower()]

        @override
        async def run(self, context: interactions.Context) -> None:
            if self.song not in songs:
                raise errors.CheckFailedError("I do not have this song.")
            await context.respond(f"Now you hear {self.song}.")


    app.add(Play())
    ```

`option` is the name of the option, in case the command has several of them. `text` is what the person has written so far. Return a list, or a mapping such as `{"Moonlight": "17"}` if your code should get something else than people read. Discord shows the first 25.

Be fast here, because there is no "thinking" for suggestions. And check the value in the command, because people can ignore the suggestions and enter anything.

[Checks](permissions-and-checks.md) run here too, so nobody sees the suggestions of a command that they may not use. Hooks do not run.

### Take a file

A `models.Attachment` says what the file is, but the content is still at Discord. Get it from `file.url`, and look at the size before that:

```python
import aiohttp


@app.command()
async def lines(
    context: interactions.Context, file: models.Attachment
) -> None:
    """Count the lines of a text file."""
    if file.size > 1_000_000:
        raise errors.CheckFailedError("This file is too big for me.")
    async with aiohttp.ClientSession() as web, web.get(file.url) as answer:
        content = await answer.read()
    await context.respond(f"{len(content.splitlines())} lines.")
```

`aiohttp` is there already, because Phobos uses it too.

## Put commands into a group

If several commands belong together, give them the same first word. People then write `/music start` and `/music stop`:

```python
music = commands.Group("music", "Listen together")


@music.command()
async def start(context: interactions.Context, song: str) -> None:
    """Play a song."""
    await context.respond(f"Now you hear {song}.")


@music.command()
async def stop(context: interactions.Context) -> None:
    """Stop the music."""
    await context.respond("It is quiet now.")


app.add(music)
```

A group can also take objects: `commands.Group("music", "Listen together", [Play()])`. One group can be inside another, as in `/music list show`, but no deeper. Each group can have 25 entries. The group itself does nothing: `/music` alone is no command.

## A right click

A command can also stand in the menu that opens after a right click, below **Apps**. On a phone, it is a long press. There are two kinds: one for a person, and one for a message.

=== "Function"

    ```python
    @app.user_command("Show the avatar")
    async def avatar(context: interactions.Context, user: models.User) -> None:
        await context.respond(user.avatar_url or "No avatar.", private=True)


    @app.message_command("Count the words")
    async def count(
        context: interactions.Context, message: models.Message
    ) -> None:
        number = len(message.content.split())
        await context.respond(f"{number} words.", private=True)
    ```

=== "Class"

    ```python
    class Avatar(commands.UserCommand):
        name = "Show the avatar"

        @override
        async def run(
            self, context: interactions.Context, target: models.User, /
        ) -> None:
            await context.respond(target.avatar_url or "No avatar.")


    class Count(commands.MessageCommand):
        name = "Count the words"

        @override
        async def run(
            self, context: interactions.Context, target: models.Message, /
        ) -> None:
            await context.respond(f"{len(target.content.split())} words.")


    app.add(Avatar())
    app.add(Count())
    ```

Here the name may have spaces and capitals. There is no description, and there are no options. A message command sees the whole text of the message, also without the intent `MESSAGE_CONTENT`.

A command for a person gets a `models.User`, and this has no roles. If you need the member, ask for it: `await (await context.fetch_guild()).fetch_member(user.id)`.

## When something fails

There are two kinds of failing.

**The person did something wrong.** Raise [`errors.CheckFailedError`][phobos.errors.CheckFailedError] with a sentence for them. They read it, nobody else does, and the log stays quiet. The command above does this when it does not know a song.

**Your code has a mistake.** Then any other error comes. The person reads only `Something went wrong.`, so no secret can get out. The log has the whole error.

If you want to say something else, write a function for the errors of this one command:

```python
@app.command()
async def divide(context: interactions.Context, a: int, b: int) -> None:
    """Divide two numbers."""
    await context.respond(str(a / b))


@divide.handles_errors
async def explain(context: interactions.Context, error: Exception) -> None:
    if not isinstance(error, ZeroDivisionError):
        raise error
    await context.respond("Nobody can divide by zero.", private=True)
```

With `raise error`, the function says that it is not for this error. In a class, it is the method `on_error`. [Errors and logging](errors-and-logging.md#handle-an-error-yourself) shows both, and one function for all commands, buttons and forms of the bot.

## Who may use it

There are two places for a rule. In your code, a check runs before the command, and it can look at anything:

```python
@app.command(checks=[hooks.Needs(permissions.Permissions.MANAGE_MESSAGES)])
async def purge(context: interactions.Context) -> None:
    """Delete some messages."""
    await context.respond("Done.", private=True)
```

[Permissions and checks](permissions-and-checks.md) is about this. It also has cooldowns.

In Discord, the owner of a server can choose who sees a command, under **Server Settings**, **Integrations**. You can set what it is at the beginning. Phobos has no setting for it, but a class can change what goes to Discord:

```python
class Purge(commands.Command):
    name = "purge"
    description = "Delete some messages"
    checks = (hooks.Needs(permissions.Permissions.MANAGE_MESSAGES),)

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        if model is None:
            return None
        return models.replace(
            model,
            default_member_permissions=permissions.Permissions.MANAGE_MESSAGES,
            contexts=(models.InteractionContextType.GUILD,),
        )

    @override
    async def run(self, context: interactions.Context) -> None:
        await context.respond("Done.", private=True)


app.add(Purge())
```

Now people without this permission do not see `/purge` at all, and nobody sees it in direct messages. Keep the check too, because the owner of a server can change what Discord does.

In the same way, you can give a command a name in other languages with `name_localizations`, or keep it for adults with `nsfw=True`. [`models.ApplicationCommand`][phobos.models.ApplicationCommand] has the whole list.

A command in a [group](#put-commands-into-a-group) can have names in other languages too. But Discord knows the other settings only for the whole group. So if `Purge` stands in a group, make a class of `commands.Group`, and write them into `to_model` there. If you leave them in `Purge`, you get an error before the bot connects.

## When Discord gets your commands

Phobos uploads your commands when the bot has connected, and again when a plugin brings new ones. The log says `Uploaded 3 commands`. You do not have to do anything, and it costs nothing to start the bot often.

If the upload fails, the bot goes on, and people see the old commands. The log says why. After that, you can try again with `await app.upload_commands()`.

An app can have an activity, such as a game that people play inside of Discord. Then Discord makes a command called Launch by itself, which opens it. Your uploads leave it alone, so you do not have to write it. To change or delete it, use [`rest.edit_global_application_command`][phobos.restful.RESTClient.edit_global_application_command] or [`rest.delete_global_application_command`][phobos.restful.RESTClient.delete_global_application_command].

With `bot.Bot(token, upload_commands=False)`, nothing is uploaded until you call `app.upload_commands()`. You can also give the commands to one server only, for example while you try them out:

```python
app = bot.Bot(token, upload_commands=False)
TEST_SERVER_ID = 1100000000000000000  # The ID of your own server.


@app.listen()
async def upload(event: events.Ready) -> None:
    application = await app.rest.get_current_application()
    await app.rest.bulk_overwrite_guild_application_commands(
        application.id, TEST_SERVER_ID, commands=app.commands.payload()
    )
```

These stay in the server until you upload an empty list there. If you forget it, the server shows each command twice later: its own one, and the one for all.

Discord allows 100 slash commands in one bot. Groups help here, because a whole group counts as one. [Interactions](../how-it-works/interactions.md#how-commands-get-to-discord) shows what the upload looks like.

## Show a list of all commands

Discord shows the commands of your bot when somebody writes `/`, so most bots need no `/help`. If you want one anyway, `app.commands.payload()` has everything:

```python
@app.command(name="help", ephemeral=True)
async def show_help(context: interactions.Context) -> None:
    """Show what I can do."""
    lines = [
        f"`/{command.name}` {command.description}"
        for command in app.commands.payload()
        if command.type == models.CommandType.CHAT_INPUT
    ]
    await context.respond("\n".join(lines))
```

## Two more ways to write a function

Both do the same as above. Use what fits your code.

If your function should stay free of Phobos, name the options outside of it. `commands.command` makes a command and does not add it, so you can also use it for a list in another file:

```python
async def add(context: interactions.Context, a: int, b: int) -> None:
    await context.respond(str(a + b))


sizes = {
    "a": commands.integer("The first number", min_value=0),
    "b": commands.integer("The second number", min_value=0),
}
app.add(commands.command("add", "Add two numbers", options=sizes)(add))
```

And `app.add` returns a function that takes the command away again:

```python
@commands.command()
async def party(context: interactions.Context) -> None:
    """Celebrate, but only today."""
    await context.respond("Hooray!")


remove = app.add(party)
remove()
```

## One object for everybody

A command that is a class is one object, and all people use it. For each use, Phobos makes a copy with the options in it. So two people never get the options of each other, and what you write into `self` in `run` is gone afterwards.

If something should stay, put it into an object that you make in `__init__`. The copies share it:

```python
class Visits(commands.Command):
    name = "visits"
    description = "Count how often this was used"

    def __init__(self) -> None:
        self.counts = collections.Counter[int]()

    @override
    async def run(self, context: interactions.Context) -> None:
        self.counts[context.user.id] += 1
        await context.respond(f"{self.counts[context.user.id]} times.")


app.add(Visits())
```

After a restart, this is gone too. For more, use a database and [share it](shared-values.md).

## Test it

`testing.run` uses a command as a person would, but without Discord. It returns every answer:

```python
async def test_the_die_has_a_smallest_size() -> None:
    answers = await testing.run(dice, sides=2)

    assert answers[0].content.strip() in {"1", "2"}


async def test_only_one_person_reads_the_last_answer() -> None:
    answers = await testing.run(breakfast)

    assert [answer.is_private for answer in answers] == [False, False, True]
```

[Testing](testing.md) shows how to test permissions, buttons and errors.

## What goes wrong

Phobos looks at a command when you add it. So most of these errors come when you start the bot, and not when somebody uses it.

### The command is not in Discord

- Does the log say `Uploaded`? If not, the bot is not connected, or `app.run()` stands above your command.
- Load Discord again, because the app keeps a copy of the list. On a computer, press Ctrl+R, or Cmd+R on a Mac.
- Look at **Server Settings**, **Integrations**. Someone may have turned it off there.

### `Something went wrong.`

The person reads this when your code raised an error. The log has a line such as `/divide failed`, and the reason below it.

### `Done.`

Your command has ended without an answer. Discord wants one, so Phobos sends this word, and a warning goes into the log: `/silent ended without an answer`. Most of the time an `await context.respond(...)` is missing, or the `await` in front of it.

### `ping: it has no description. Write one into the class, such as description = "Roll a die". A function has it in the decorator or the docstring.`

Discord shows a description for every command. For a function, write one line in `"""` below `async def`.

### `command needs brackets. Write @...command() above ping.`

Write `@app.command()`, not `@app.command`.

### `ping: the first parameter must be the context, but 'sides' is int. Write context before it.`

Every command gets the context first. Add `context: interactions.Context`. If the function has no parameter at all, the error is `ping: it needs a first parameter for what Phobos passes in.`

### `roll: 'sides' has no type. Write a type, such as sides: int, or list it in options=.`

Without a type, Phobos does not know what people should enter.

### `roll: 'who' cannot have the type User. Use commands.UserId or models.Member.`

Only the types in [the table](#options) work. For a person, take `models.Member` in a server, or `commands.UserId` if it can be anybody.

### `roll: the type of 'sides' cannot be read. commands.integer needs brackets: commands.integer(...).`

Write `commands.integer()` in the `Annotated`, even if there is nothing to say.

### `Roll: 'Roll' cannot be a name in Discord. Use 1 to 32 small letters, digits, - or _.`

Capitals and spaces are not allowed in the name of a slash command or an option.

### `<class '__main__.Roll'> is no command. Add an object, such as Roll()`

The brackets are missing in `app.add(Roll())`.

### `play: /play is taken by play. Rename one of them.`

Two commands have the same name. If you have copied a function, change its name too.

### `/play has autocomplete=True for 'song', but nobody suggests values.`

Write a function with `@play.suggests` above it, or the method `suggest` in a class.

### `Discord allows choices or autocomplete, not both. Remove one of them.`

With 25 choices or fewer, take `choices`. With more, take `autocomplete`.

### `Roll.sides has no value yet. Phobos fills it in when someone uses the command.`

You have read an option from the class or from the object that you added. It has a value only in `run`, `suggest` and `on_error`.

### `Roll: Phobos cannot see the option 'sides', because __init__ makes it. Write it into the class.`

Write the option directly below `class`, beside the name and the description.

### `Purge: Discord knows default_member_permissions only for a whole group, and not for a part of it. Set it in to_model of the group around it.`

The command stands in a group, and it has a setting that counts only for all commands of the group together. Take it out of the command, and write it into the class of the group, [as above](#who-may-use-it). It is the same with `contexts` and `nsfw`.

### `Group('admin'): a group has no ephemeral, so it would change nothing. Write it into each command.`

Take `ephemeral = True` out of the class of the group, and write it into every command that should answer in private.

### `A form must be the first answer, and there is one already.`

A form has to be the first thing that a person gets. Call `context.open_form` before you call `respond`, and before slow work.

--8<-- "help.md"

## Next

- [Permissions and checks](permissions-and-checks.md) decides who may use a command, and how often.
- [Buttons, menus and forms](components.md) adds buttons, menus and forms to your answers.
- [Chat commands](chat-commands.md) lets the same commands work as `!roll`.
