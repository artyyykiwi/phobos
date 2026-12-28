# Commands

A command is something that people start by its name. They write `/roll` in Discord, choose it from the list, fill in the options and press Enter. Then Discord tells your bot, and your function answers. These commands work without any [intent](intents.md).

## The smallest command

You can write a command as a function or as a class. Both do the same:

=== "Function"

    ```python title="bot.py"
    import random

    from phobos import bot

    app = bot.Bot()


    @app.command()
    async def roll(context: bot.Context, sides: int = 6) -> None:
        """Roll a die."""
        await context.respond(f"You rolled {random.randint(1, sides)}.")


    app.run()
    ```

    The name of the function is the name of the command. The first line in `"""` is the text that people read in the list. Every parameter after `context` is an option that they can fill in.

=== "Class"

    ```python title="bot.py"
    import random
    from typing import override

    from phobos import bot
    from phobos import commands

    app = bot.Bot()


    class Roll(commands.Command):
        name = "roll"
        description = "Roll a die"
        sides = commands.integer("How many sides", default=6)

        @override
        async def run(self, context: bot.Context) -> None:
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
async def breakfast(context: bot.Context) -> None:
    """Make breakfast."""
    await context.respond("The coffee is ready.")
    await context.respond("There is no sugar left.", private=True)
```

With `private=True`, only the person who used the command sees the message. If that is true for all answers of a command, write `@app.command(ephemeral=True)`, or `ephemeral = True` in a class.

An answer can hold more than text. [Embeds, files](layouts.md) and [buttons](components.md) have a name: `context.respond("Sure?", components=[yes, no])`.

Discord waits only 3 seconds for the first answer. You do not have to think about that. If your command has no answer after 2 seconds, Phobos tells Discord that the bot is thinking. After that, you have 15 minutes. [Interactions](../how-it-works/interactions.md#thinking) explains what happens there.

### Change an answer, or take it back

`respond` returns the answer. Keep it, and you can do something with it later:

```python
@app.command()
async def tidy(context: bot.Context) -> None:
    """Tidy up the kitchen."""
    answer = await context.respond("Working ...")
    await asyncio.sleep(5)  # Your slow work.
    await answer.edit("Finished.")
```

| You write | What happens |
| --- | --- |
| `await answer.edit("...")` | The answer looks exactly like this from now on. Buttons and embeds that you do not name go away. |
| `await answer.delete()` | The answer goes away. |
| `await answer.fetch_message()` | You get the message itself, for example to react to it. This asks Discord. |
| `await context.update("...")` | The first answer changes. If there is none yet, this is it. |
| `await context.delete()` | The first answer goes away. |

After a slash command, all of this works for 15 minutes, also with a private answer. A message from `fetch_message` has no such limit, so you can still change it tomorrow. But its methods work only if the bot is in the channel, and never with a private answer:

```python
@app.command()
async def drinks(context: bot.Context) -> None:
    """Ask what people drink."""
    answer = await context.respond("Who wants coffee?")
    message = await answer.fetch_message()
    await message.react("\N{HOT BEVERAGE}")
```

### Who asks, and where

| You write | You get |
| --- | --- |
| `context.user` | the person |
| `context.member` | the person with their roles in this server. `None` in a direct message |
| `context.guild_id`, `context.channel_id` | where it is. Discord's code calls a server a guild |
| `context.locale` | the language of the person, such as `models.Locale.GERMAN`. `None` in chat, because Discord does not say it there |
| `context.message` | in chat, the message with the command. After a click, the message with the button. After a slash command `None` |
| `await context.fetch_channel()` | the channel, for example to write into it |
| `await context.fetch_guild()` | the whole server. In a direct message, the person reads that the command works only in a server |
| `await context.fetch_permissions()` | [what the person may do](permissions-and-checks.md#look-at-permissions-in-your-code) in this channel |

## Options

The type of a parameter decides what people can enter. Discord checks it before your bot hears anything:

| Type in a function | In a class | What people enter |
| --- | --- | --- |
| `str` | `commands.string(...)` | text |
| `int` | `commands.integer(...)` | a whole number |
| `float` | `commands.number(...)` | any number |
| `bool` | `commands.boolean(...)` | True or False |
| `Literal["tea", "coffee"]` | `commands.string(..., choices=[...])` | [one of these words](#offer-choices) |
| `datetime.timedelta` | `commands.duration(...)` | [a time](#ask-for-a-time), such as `10m` |
| `models.Member` | `commands.member(...)` | a member of the server |
| `models.User` | `commands.whole_user(...)` | anybody |
| `models.Channel` | `commands.whole_channel(...)` | a channel |
| `models.Role` | `commands.whole_role(...)` | a role |
| `models.Attachment` | `commands.attachment(...)` | [a file](#take-a-file) |

In a class, `...` stands for the description and other settings. In a function, a text behind the type is the description:

=== "Function"

    ```python
    @app.command()
    async def hug(
        context: bot.Context,
        who: Annotated[models.Member, "Who gets it"],
        reason: Annotated[str | None, "Why"] = None,
    ) -> None:
        """Give someone a hug."""
        text = f"A hug for {who}"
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
        async def run(self, context: bot.Context) -> None:
            text = f"A hug for {self.who}"
            if self.reason is not None:
                text += f", because {self.reason}"
            await context.respond(f"{text}.")


    app.add(Hug())
    ```

Without a description, people see the name of the option. If you like long docstrings, you can write a list with `Args:` in the place of `Annotated`. Take one of the two ways for each option.

An option is required if it has no default. With a default, people can leave it out. If you want to know whether they did, take `None`, as here.

One command takes at most 25 options. Discord wants the required ones first, and Phobos sorts them for you. There are no other types than those in the table. For something else, such as a date, take a `str`, read it in the command, and [say no](#when-something-fails) if it does not fit.

### The whole object, or only its ID

With `models.Member`, `models.User`, `models.Role` or `models.Channel`, you get the object. It has a name, and it can act, as in `await who.send("Hello!")`. A `{who}` in a text mentions the person:

```python
@app.command()
async def age(context: bot.Context, who: models.User) -> None:
    """See how old an account is."""
    when = markdown.time(who.created_at, "relative")
    await context.respond(f"{who} came to Discord {when}.")
```

A `models.Member` has roles, but the person must be in this server. A `models.User` can be anybody, also somebody who has left. After a slash command, no object costs a call, because Discord has sent it already. In chat, Phobos asks Discord for some of them.

Do you need only the number, for example for a database? Then `commands.UserId`, `commands.RoleId` and `commands.ChannelId` say so. In a class, they are `commands.user(...)`, `commands.role(...)` and `commands.channel(...)`:

```python
owners: dict[str, int] = {}


@app.command()
async def own(context: bot.Context, thing: str, who: commands.UserId) -> None:
    """Write down who owns something."""
    owners[thing] = who
    await context.respond("I will remember that.")
```

### Ask for a time

With `datetime.timedelta`, people write `10m`, `2h30m` or `1d`. The units are `w`, `d`, `h`, `m` and `s`, for weeks, days, hours, minutes and seconds:

```python
@app.command()
async def remind(
    context: bot.Context,
    text: Annotated[str, "What you want to remember"],
    after: Annotated[datetime.timedelta, "How long to wait, such as 10m"],
) -> None:
    """Remind me of something."""
    app.spawn(context.user.send(text), after=after)
    when = markdown.time(after, "relative")
    await context.respond(f"You will hear from me {when}.", private=True)
```

For Discord, this option is a text. So the person reads about a mistake only after they have sent the command. Say in the description how to write it, as here.

This reminder is lost if the bot stops in the meantime. For something that has to go on after a restart, see [Timers](timers.md#once-but-later).

### Set limits

In the first example, someone can enter a die with 0 sides, and the command fails. The functions of the table can set a limit. In a function, they stand in `Annotated`, in the place of the text:

=== "Function"

    ```python
    @app.command()
    async def dice(
        context: bot.Context,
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
        async def run(self, context: bot.Context) -> None:
            number = random.randint(1, self.sides)
            await context.respond(f"{number} {self.note}")


    app.add(Dice())
    ```

Discord then shows the limit to the person, and does not send anything else. Your code can rely on it, because Phobos looks at the value again.

| Option | Limits |
| --- | --- |
| `commands.integer`, `commands.number` | `min_value`, `max_value` |
| `commands.duration` | the same, such as `max_value=datetime.timedelta(days=28)`. Here only Phobos says no, and not Discord |
| `commands.string` | `min_length`, `max_length` |
| `commands.channel`, `commands.whole_channel` | `channel_types`, such as `[models.ChannelType.GUILD_TEXT]` |
| `commands.attachment` | `file_types`, such as `["image", ".pdf"]` |

`file_types` looks only at the name of the file and at what Discord says about it. It does not know what is really inside.

### Offer choices

`Literal` is the short way. With `choices`, people read one thing, and your code gets another:

```python
@app.command()
async def paint(
    context: bot.Context,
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

If there are more than 25 choices, or if they change, let your code suggest some:

=== "Function"

    ```python
    songs = ["Moonlight", "Moon River", "Here Comes the Sun"]


    @app.command()
    async def play(context: bot.Context, song: str) -> None:
        """Play a song."""
        if song not in songs:
            raise errors.CheckFailedError("I do not have this song.")
        await context.respond(f"Now you hear {song}.")


    @play.suggests("song")
    async def suggest_songs(
        context: bot.Context, text: str
    ) -> commands.Suggestions:
        return [song for song in songs if text.lower() in song.lower()]
    ```

    `"song"` is the name of the option.

=== "Class"

    ```python
    songs = ["Moonlight", "Moon River", "Here Comes the Sun"]


    class Play(commands.Command):
        name = "play"
        description = "Play a song"
        song = commands.string("Which", autocomplete=True)

        @override
        async def suggest_for(
            self, context: bot.Context, option: str, text: str
        ) -> commands.Suggestions:
            return [song for song in songs if text.lower() in song.lower()]

        @override
        async def run(self, context: bot.Context) -> None:
            if self.song not in songs:
                raise errors.CheckFailedError("I do not have this song.")
            await context.respond(f"Now you hear {self.song}.")


    app.add(Play())
    ```

    `autocomplete=True` turns the suggestions on. `option` is the name of the option, in case the command has several of them.

`text` is what the person has written so far. Return a list, or a mapping such as `{"Moonlight": "17"}` if your code should get something else than people read. Discord shows the first 25. The `context` says who is typing, for example to suggest only their own songs. It cannot answer, because the person has not sent the command yet.

Be fast here, because there is no "thinking" for suggestions. And check the value in the command, because people can ignore the suggestions and enter anything.

[Checks](permissions-and-checks.md) run here too, so nobody sees the suggestions of a command that they may not use. Hooks do not run.

### Take a file

A `models.Attachment` says what the file is, but the content is still at Discord. `read` loads it, and `most` says how many bytes it may have:

```python
@app.command()
async def lines(context: bot.Context, file: models.Attachment) -> None:
    """Count the lines of a text file."""
    if file.size > 1_000_000:
        raise errors.CheckFailedError("This file is too big for me.")
    content = await file.read(most=1_000_000)
    await context.respond(f"{len(content.splitlines())} lines.")
```

To keep the file, use `await file.save(...)` with a path. Never build that path from `file.filename`, because a stranger chose that name. `file.id` is a good one.

## Put commands into a group

If several commands belong together, give them the same first word. People then write `/music start` and `/music stop`:

```python
music = app.group("music", "Listen together")


@music.command()
async def start(context: bot.Context, song: str) -> None:
    """Play a song."""
    await context.respond(f"Now you hear {song}.")


@music.command()
async def stop(context: bot.Context) -> None:
    """Stop the music."""
    await context.respond("It is quiet now.")
```

One group can be inside another, but no deeper. With `lists = music.group("list", "Your lists")` and `@lists.command()`, people write `/music list show`. Each group can have 25 entries. The group itself does nothing: `/music` alone is no command.

A group takes `needs=`, `guild_only=`, `nsfw=`, `checks=` and `hooks=` for everything in it. [Who may use it](#who-may-use-it) says what they do.

In a file without the bot, or with commands that are classes, make the group first and add it later: `app.add(commands.Group("music", "Listen together", [Play()]))`.

## A right click

A command can also stand in the menu that opens after a right click, below **Apps**. On a phone, it is a long press. There are two kinds: one for a person, and one for a message.

=== "Function"

    ```python
    @app.user_command("Show the avatar")
    async def avatar(context: bot.Context, user: models.User) -> None:
        await context.respond(user.avatar_url or "No avatar.", private=True)


    @app.message_command("Count the words")
    async def count(context: bot.Context, message: models.Message) -> None:
        number = len(message.content.split())
        await context.respond(f"{number} words.", private=True)
    ```

=== "Class"

    ```python
    class Avatar(commands.UserCommand):
        name = "Show the avatar"

        @override
        async def run(self, context: bot.Context, target: models.User, /) -> None:
            await context.respond(target.avatar_url or "No avatar.")


    class Count(commands.MessageCommand):
        name = "Count the words"

        @override
        async def run(
            self, context: bot.Context, target: models.Message, /
        ) -> None:
            await context.respond(f"{len(target.content.split())} words.")


    app.add(Avatar())
    app.add(Count())
    ```

Here the name may have spaces and capitals. There is no description, and there are no options. A message command sees the whole text of the message, also without the intent `MESSAGE_CONTENT`.

A `models.User` has no roles. If you need them, write `member: models.Member` in the function, or take `commands.MemberCommand` for the class. Such a command works only in a server, and only on people who are in it.

## When something fails

There are two kinds of failing.

**The person did something wrong.** Raise [`errors.CheckFailedError`][phobos.errors.CheckFailedError] with a sentence for them. They read it, nobody else does, and the log stays quiet. The command above does this when it does not know a song.

**Your code has a mistake.** Then any other error comes. The person reads only `Something went wrong.`, so no secret can get out. If Discord says that the bot lacks a permission, they read `I am not allowed to do this. I need a permission or a higher role.` The log has the whole error.

If you want to say something else, write a function for the errors of this one command:

```python
@app.command()
async def divide(context: bot.Context, a: int, b: int) -> None:
    """Divide two numbers."""
    await context.respond(str(a / b))


@divide.handles_errors
async def explain(context: bot.Context, error: Exception) -> None:
    if not isinstance(error, ZeroDivisionError):
        raise error
    await context.respond("Nobody can divide by zero.", private=True)
```

With `raise error`, the function says that it is not for this error. In a class, it is the method `on_error`. [Errors and logging](errors-and-logging.md#handle-an-error-yourself) shows both, and one function for all commands, buttons and forms of the bot.

## Who may use it

With `needs`, you say which permission a person must have:

=== "Function"

    ```python
    @app.command(needs=permissions.Permissions.MANAGE_MESSAGES, ephemeral=True)
    async def purge(
        context: bot.Context,
        most: Annotated[
            int, commands.integer("How many", min_value=1, max_value=100)
        ],
    ) -> None:
        """Delete the newest messages of this channel."""
        channel = await context.fetch_channel()
        deleted = await channel.purge(most)
        await context.respond(f"{len(deleted)} messages are gone.")
    ```

=== "Class"

    ```python
    class Purge(commands.Command):
        name = "purge"
        description = "Delete the newest messages of this channel"
        needs = permissions.Permissions.MANAGE_MESSAGES
        ephemeral = True
        most = commands.integer("How many", min_value=1, max_value=100)

        @override
        async def run(self, context: bot.Context) -> None:
            channel = await context.fetch_channel()
            deleted = await channel.purge(self.most)
            await context.respond(f"{len(deleted)} messages are gone.")


    app.add(Purge())
    ```

People without the permission do not see `/purge`, and a check refuses them if they get to it in another way.

| Setting | What it does |
| --- | --- |
| `needs=` | people need these permissions, and they need a server |
| `guild_only=True` | the command does not work in direct messages, and nobody sees it there |
| `nsfw=True` | only for adults. The command works in channels with an age limit |

A command in a group can have `needs` and `guild_only` too. Then both only check, because Discord hides a group as a whole. `nsfw` belongs into the group itself.

[Permissions and checks](permissions-and-checks.md) shows who sees what, and all other rules, such as cooldowns.

### A name in other languages

This has no setting. A class can change what goes to Discord:

```python
class Coffee(commands.Command):
    name = "coffee"
    description = "Make some coffee"

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        model = super().to_model()
        if model is None:
            return None
        return models.replace(model, name_localizations={"de": "kaffee"})

    @override
    async def run(self, context: bot.Context) -> None:
        await context.respond("Here it is.")


app.add(Coffee())
```

[`models.ApplicationCommand`][phobos.models.ApplicationCommand] has the whole list. What you write here goes to Discord as it is, also if `needs` says something else.

## When Discord gets your commands

Phobos uploads your commands when the bot has connected, and again when a plugin brings new ones. The log says `Uploaded 3 commands`. You do not have to do anything, and it costs nothing to start the bot often.

If the upload fails, the bot goes on, and people see the old commands. The log says why. After that, you can try again with `await app.upload_commands()`.

With `bot.Bot(upload_commands=False)`, nothing is uploaded until you call `app.upload_commands()`. You can also give the commands to one server only, for example while you try them out:

```python
app = bot.Bot(upload_commands=False)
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

If your app has an activity, such as a game inside of Discord, then Discord makes a command called Launch, which opens it. Your uploads leave it alone. To change or delete it, use [`rest.edit_global_application_command`][phobos.restful.RESTClient.edit_global_application_command] or [`rest.delete_global_application_command`][phobos.restful.RESTClient.delete_global_application_command].

## Show a list of all commands

Discord shows the commands of your bot when somebody writes `/`, so most bots need no `/help`. If you want one anyway, `app.commands.payload()` has everything:

```python
@app.command(name="help", ephemeral=True)
async def show_help(context: bot.Context) -> None:
    """Show what I can do."""
    lines = [
        f"`/{command.name}` {command.description}"
        for command in app.commands.payload()
        if command.type == models.CommandType.CHAT_INPUT
    ]
    await context.respond("\n".join(lines))
```

## Commands in another file

`commands.command` makes a command and does not add it. So the file needs no bot, and a [plugin](plugins.md) or `app.add(party)` can take the command later:

```python
@commands.command()
async def party(context: bot.Context) -> None:
    """Celebrate."""
    await context.respond("Hooray!")
```

If your function should stay free of Phobos, name the options outside of it:

```python
async def add(context: bot.Context, a: int, b: int) -> None:
    await context.respond(str(a + b))


sizes = {
    "a": commands.integer("The first number", min_value=0),
    "b": commands.integer("The second number", min_value=0),
}
app.add(commands.command("add", "Add two numbers", options=sizes)(add))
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
    async def run(self, context: bot.Context) -> None:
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

    assert [answer.is_private for answer in answers] == [False, True]
```

[Testing](testing.md) shows how to test permissions, buttons and errors.

## What goes wrong

Phobos looks at a command when you add it. So most of these errors come when you start the bot, and not when somebody uses it.

### The command is not in Discord

- Does the log say `Uploaded`? If not, the bot is not connected, or `app.run()` stands above your command.
- Load Discord again, because the app keeps a copy of the list. On a computer, press Ctrl+R, or Cmd+R on a Mac.
- May you use it? With `needs`, only people with the permission see the command.
- Look at **Server Settings**, **Integrations**. Someone may have turned it off there.

### `Something went wrong.`

The person reads this when your code raised an error. The log has a line such as `/divide failed`, and the reason below it.

### `Done.`

Your command has ended without an answer. Discord wants one, so Phobos sends this word, and a warning goes into the log: `/silent ended without an answer`. Most of the time an `await context.respond(...)` is missing, or the `await` in front of it.

### `ping: it has no description. Write one into the class, such as description = "Roll a die". A function has it in the decorator or the docstring.`

Discord shows a description for every command. For a function, write one line in `"""` below `async def`.

### `ping: the first parameter must be the context, but 'sides' is int. Write context before it.`

Every command gets the context first. Add `context: bot.Context`. If the function has no parameter at all, the error is `ping: it needs a first parameter for what Phobos passes in.`

### `roll: 'where' cannot have the type Guild.`

Only the types in [the table](#options) work. The end of the error says what to write if it should be a [shared value](shared-values.md).

### `roll: 'sides' has a text beside its option. Write the text into the brackets of the option.`

The description of an option can stand in only one place. The same goes for `'sides' has a text in Annotated and another one in the docstring. Remove one of them.`

### `Ban: 'who' is a type and no option. Write who = commands.member("...").`

A class takes the functions from [the table](#options), and no types: `who = commands.member("Whom")`. `who: models.Member` makes no option either. If the attribute is for your own code, begin its name with an underscore.

### `give: Phobos does not read range(1, 101) in the type of 'amount', so it would limit nothing. ...`

Beside the type, only a text or an option counts. The error says how to write [the limit](#set-limits).

### `kick: commands.member(...) belongs into the type of 'who', and not behind the =. ...`

This is how a class writes it. In a function, write `who: Annotated[models.Member, "Whom"]`.

### `Purge: Phobos does not read 'default_member_permissions', so it would change nothing. ...`

In a class, a name from Discord does nothing. The error names the right one, such as `needs`. If a method of the class reads the attribute, as in `self.contexts`, there is no error.

### `Roll: 'Roll' cannot be a name in Discord. Use 1 to 32 small letters, digits, - or _.`

Capitals and spaces are not allowed in the name of a slash command or an option.

### `/play has autocomplete=True for 'song', but nobody suggests values.`

Write a function with `@play.suggests("song")` above it, or the method `suggest_for` in a class.

### `Roll.sides has no value yet. Phobos fills it in when someone uses the command.`

You have read an option from the class or from the object that you added. It has a value only in `run`, `suggest_for` and `on_error`.

### `Roll: Phobos cannot see the option 'sides', because __init__ makes it. Write it into the class.`

Write the option directly below `class`, beside the name and the description.

### `Purge: Discord knows contexts only for a whole group, and not for a part of it. Set it in to_model of the group around it.`

The command stands in a group, and its `to_model` sets something that counts only for the whole group. Write it into a class of the group. If it is a permission, `needs` is easier.

### `A form must be the first answer, and there is one already.`

A form has to be the first thing that a person gets. Call `context.open_form` before you call `respond`, and before slow work.

--8<-- "help.md"

## Next

- [Permissions and checks](permissions-and-checks.md) decides who may use a command, and how often.
- [Buttons, menus and forms](components.md) adds buttons, menus and forms to your answers.
- [Chat commands](chat-commands.md) lets the same commands work as `!roll`.
