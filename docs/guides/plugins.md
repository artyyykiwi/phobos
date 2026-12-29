# Plugins

A plugin is one feature of your bot: its commands, its buttons, its events and its timers, together in one file. The bot can load it, turn it off, and read it again after a change, all while it runs. In other libraries, this is called a cog or an extension.

You do not need plugins for a small bot. When `bot.py` gets so long that you search for things in it, they help.

## The smallest plugin

Make a folder `features` beside your `bot.py`, and put this file into it:

```python title="features/dice.py"
import random
from typing import Annotated

from phobos import commands
from phobos import plugins

plugin = plugins.Plugin("dice")


@plugin.command()
async def roll(
    context: plugins.Context,
    sides: Annotated[int, commands.integer("How many", min_value=1)] = 6,
) -> None:
    """Roll a die."""
    await context.respond(f"You rolled {random.randint(1, sides)}.")
```

It looks like a normal bot, with `plugin` in the place of `app`. The word `"dice"` is the name of the plugin. Now the bot itself:

```python title="bot.py"
from phobos import bot

app = bot.Bot()

app.run(lambda: app.plugins.load_folder("features"))
```

`load_folder` loads every file in the folder. `app.run` calls it before the bot connects, so a mistake in a plugin shows up at once. The `lambda:` in front of it makes a small function out of the line, because `app.run` has to choose the moment. The log says what was loaded:

```text
2026-12-27 12:31:05 INFO    phobos.bot       Phobos 0.0.5 on Python 3.14.6
2026-12-27 12:31:05 INFO    phobos.plugins   Loaded the plugin dice
2026-12-27 12:31:05 INFO    phobos.gateway   Connecting to Discord
2026-12-27 12:31:06 INFO    phobos.gateway   Connected to Discord
2026-12-27 12:31:06 INFO    phobos.bot       Online as my-bot in 1 server
2026-12-27 12:31:06 INFO    phobos.bot       Uploaded 1 command
```

For the next feature, add another file to the folder. `bot.py` stays as it is.

## A function or a class

A plugin can be an object with decorators, as above, or a class. Both can do the same. A class is handy when the feature has to remember something, because each part finds it in `self`. This plugin counts messages, and tells people how many they have written:

=== "Function"

    ```python title="features/activity.py"
    import collections

    from phobos import events
    from phobos import plugins

    plugin = plugins.Plugin("activity")
    counts = collections.Counter[int]()


    @plugin.listen()
    async def count(event: events.MessageCreate) -> None:
        if not event.author.bot:
            counts[event.author.id] += 1


    @plugin.command()
    async def activity(context: plugins.Context) -> None:
        """See how much you have written."""
        await context.respond(f"{counts[context.user.id]} messages.")


    @plugin.every(hours=1)
    async def report() -> None:
        print(counts.total(), "messages since the start")
    ```

=== "Class"

    ```python title="features/activity.py"
    import collections
    from collections.abc import Sequence
    from typing import override

    from phobos import commands
    from phobos import events
    from phobos import listeners
    from phobos import plugins
    from phobos import tasks


    class Activity(plugins.Plugin):
        name = "activity"

        def __init__(self) -> None:
            super().__init__()
            self.counts = collections.Counter[int]()

        @override
        def provide_commands(self) -> Sequence[commands.AnyCommand]:
            return [commands.command()(self.activity)]

        @listeners.listen()
        async def count(self, event: events.MessageCreate) -> None:
            if not event.author.bot:
                self.counts[event.author.id] += 1

        async def activity(self, context: plugins.Context) -> None:
            """See how much you have written."""
            number = self.counts[context.user.id]
            await context.respond(f"{number} messages.")

        @tasks.every(hours=1)
        async def report(self) -> None:
            print(self.counts.total(), "messages since the start")


    plugin = Activity()
    ```

    A method becomes a handler or a timer with a mark above it. Commands are different: `provide_commands` returns them in a list. Python reads the class before there is an object, and a command must know its object. A command that is a class of its own, such as `Roll()`, can be in this list too.

This is everything that a plugin can hold, and how you add it:

| Part | On an object | In a class |
| --- | --- | --- |
| [Command](commands.md) | `@plugin.command()`, or `plugin.add(Roll())` | `provide_commands` |
| Commands in a group | `plugin.add(commands.Group(...))` | `provide_commands` |
| Command after a right click | `@plugin.user_command(...)`, `@plugin.message_command(...)` | `provide_commands` |
| [Event](events.md) | `@plugin.listen()` | `@listeners.listen()` |
| [Button, menu, form](components.md) | `@plugin.button(...)`, `@plugin.menu(...)`, `@plugin.form(...)` | `provide_components` |
| Any other component | `plugin.add_component(Pages())` | `provide_components` |
| [Timer](timers.md) | `@plugin.every(...)`, `@plugin.daily(...)` | `@tasks.every(...)`, `@tasks.daily(...)` |
| A whole listener | `plugin.add_listener(...)` | `self.add_listener(...)` in `__init__` |

You can mix the two. A class has all the decorators of the object as well, and they work in `__init__`.

## What the file must have

Phobos looks for one of two things in the file:

- a variable with the name `plugin`, as above
- a function with the name `create`. It gets your `app` and returns the plugin.

A command, a button, a timer or a function for an event can [ask for what it needs](shared-values.md#what-is-shared-already), such as `rest: shared.Shared[restful.RESTClient]`. If your plugin wants the whole `app`, take `create`:

```python title="features/morning.py"
import datetime

from phobos import bot
from phobos import plugins

CHANNEL_ID = 1100000000000000000  # The ID of a channel of yours.


class Morning(plugins.Plugin):
    name = "morning"

    def __init__(self, app: bot.Bot) -> None:
        super().__init__()
        self.app = app
        time = datetime.time(8, tzinfo=datetime.UTC)
        self.daily(time)(self.greet)

    async def greet(self) -> None:
        await self.app.rest.send_message(CHANNEL_ID, "Good morning.")


def create(app: bot.Bot) -> Morning:
    return Morning(app)
```

Do not write `from bot import app` in a plugin. Python would then run your `bot.py` a second time. Usually [that fails](#apprun-starts-an-event-loop-but-one-runs-already), and at worst you have two bots.

## Three ways to load

| Call | What it loads |
| --- | --- |
| `await app.plugins.load_folder("features")` | every file in a folder, or nothing if one of them has a mistake |
| `await app.plugins.load_file("features.dice")` | one file. Write the name as in an import: a point for each folder, and no `.py` |
| `await app.plugins.load(Activity())` | a plugin that is an object already, for example from the same file |

All of them can run before the bot connects, and later. If you want more than one call before the start, write a function:

```python
async def prepare() -> None:
    await app.plugins.load_folder("features")
    if "DEBUG" in os.environ:
        await app.plugins.load(plugins.Plugin("test-tools"))


app.run(prepare)
```

A few things are good to know:

- Files that start with an underscore are left out. So `features/_words.py` is a good place for code that several plugins share. They get it with `from features import _words`.
- A folder inside the folder counts as one plugin if it has an `__init__.py`. That file then holds the `plugin` or the `create`.
- A plugin loads completely or not at all. If something in it fails, nothing of it is left.
- `prepare` runs before the bot has connected. REST calls work there, but `app.me` does not yet.
- What you load later has missed all earlier events, such as `events.Ready` and `events.GuildCreate`.
- If a plugin brings new commands while the bot runs, Phobos uploads them by itself.

The dictionary `app.plugins.loaded` has every loaded plugin by its name.

## Open something, and close it again

A database, a file or a job in the background has to end together with the plugin. If not, you have two of them after a reload. This is what the scope is for. Every plugin gets one when it loads:

=== "Function"

    ```python
    plugin = plugins.Plugin("clock")


    async def tick() -> None:
        while True:
            print("tick")
            await asyncio.sleep(10)


    @plugin.when_loaded
    async def start(scope: plugins.Scope) -> None:
        scope.spawn(tick())
    ```

=== "Class"

    ```python
    class ClockPlugin(plugins.Plugin):
        name = "clock"

        @override
        async def on_load(self, scope: plugins.Scope) -> None:
            scope.spawn(self.tick())

        async def tick(self) -> None:
            while True:
                print("tick")
                await asyncio.sleep(10)
    ```

| Call | What it does | At the end |
| --- | --- | --- |
| `scope.spawn(job())` | runs a job in the background. With `after=60`, it starts a minute later | cancels it |
| `await scope.enter(thing)` | opens what you would write after `with` or `async with`, and returns it | closes it |
| `scope.subscribe(...)`, `scope.add(...)`, `scope.add_component(...)`, `scope.add_timer(...)` | adds a handler, a command, a component or a timer | takes it away |

The scope also has the decorators of a plugin. You can keep it in `self` and use it later, for example to start a job when somebody uses a command. The error of a job goes to the log, and nothing else stops.

Here is a plugin with a database. It uses `sqlite3`, which is a part of Python and keeps everything in one file:

```python title="features/notes.py"
from collections.abc import Sequence
import contextlib
import sqlite3
from typing import Annotated, override

from phobos import commands
from phobos import plugins


class Notes(plugins.Plugin):
    name = "notes"

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        file = sqlite3.connect("notes.db", autocommit=True)
        self.database = await scope.enter(contextlib.closing(file))
        self.database.execute(
            "CREATE TABLE IF NOT EXISTS notes (person INTEGER, text TEXT)"
        )

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        settings = commands.command(ephemeral=True)
        return [settings(self.note), settings(self.notes)]

    async def note(
        self,
        context: plugins.Context,
        text: Annotated[str, commands.string("Which", max_length=300)],
    ) -> None:
        """Write a note that only you can read."""
        self.database.execute(
            "INSERT INTO notes VALUES (?, ?)", (context.user.id, text)
        )
        await context.respond("I will remember it.")

    async def notes(self, context: plugins.Context) -> None:
        """Read your last notes."""
        found = self.database.execute(
            "SELECT text FROM notes WHERE person = ? "
            "ORDER BY rowid DESC LIMIT 5",
            (context.user.id,),
        )
        lines = [f"- {text}" for (text,) in found]
        await context.respond("\n".join(lines) or "You have no notes.")


plugin = Notes()
```

`contextlib.closing` makes something for `with` out of everything that has a `close`. `max_length=300` is there because a message can have only 2,000 characters, and `/notes` puts five notes into one.

Do you want to run code of your own at the end? Write a function with a `yield`. What stands behind the `yield` runs when the plugin unloads:

```python
@contextlib.contextmanager
def goodbye() -> Iterator[None]:
    yield
    print("The plugin has ended.")


class Polite(plugins.Plugin):
    name = "polite"

    @override
    async def on_load(self, scope: plugins.Scope) -> None:
        await scope.enter(goodbye())
```

`Iterator` comes from `collections.abc`. A voice call can belong to the scope too: [Voice](voice.md#a-call-that-belongs-to-a-plugin) has an example.

!!! warning "Do not use `asyncio.create_task` in a plugin"

    The scope does not know about such a task. It goes on after the plugin has unloaded, and after a reload you have two of them. Take `scope.spawn`.

## Plugins that need each other

A shop needs coins. So the plugin `shop` says in `needs` which other plugin must be there first:

```python title="features/coins.py"
import collections

from phobos import plugins


class Coins(plugins.Plugin):
    name = "coins"

    def __init__(self) -> None:
        super().__init__()
        self.balances = collections.Counter[int]()


plugin = Coins()
```

```python title="features/shop.py"
from phobos import errors
from phobos import plugins

from features import coins

plugin = plugins.Plugin("shop", needs=("coins",))


@plugin.command()
async def hat(context: plugins.Context) -> None:
    """Buy a hat for 10 coins."""
    balances = coins.plugin.balances
    if balances[context.user.id] < 10:
        raise errors.CheckFailedError("You need 10 coins.")
    balances[context.user.id] -= 10
    await context.respond("What a nice hat.")
```

`load_folder` finds the right order by itself. As long as `shop` is loaded, nobody can unload or reload `coins`. In a class, `needs` is an attribute: `needs = ("coins",)`.

If many plugins use the same thing, such as one database, it often does not have to be a plugin. Open it in `prepare`, and [share it](shared-values.md).

## Rules for the whole plugin

`checks` and `hooks` go around every command, button and form of the plugin. So all commands for moderators can have one rule in one place:

=== "Function"

    ```python
    plugin = plugins.Plugin(
        "moderation",
        checks=(hooks.Needs(permissions.Permissions.KICK_MEMBERS),),
    )
    ```

=== "Class"

    ```python
    class Moderation(plugins.Plugin):
        name = "moderation"
        checks = (hooks.Needs(permissions.Permissions.KICK_MEMBERS),)
    ```

The rules do not touch events and timers, because nobody has asked for those. People who may not use the commands still see them in the list. To hide a command too, write `needs=` at the command itself: `@plugin.command(needs=permissions.Permissions.KICK_MEMBERS)`. The `needs` of a plugin is something else: [the other plugins](#plugins-that-need-each-other) that it wants.

[Permissions and checks](permissions-and-checks.md) shows which checks there are, and how to write a hook, which is code around a command.

### Off in some servers

Maybe one server does not want your games. `is_enabled` gets the ID of a server, and says if the plugin works there:

=== "Function"

    ```python title="features/games.py"
    from phobos import plugins

    switched_off: set[int] = set()

    plugin = plugins.Plugin(
        "games",
        is_enabled=lambda guild_id: guild_id not in switched_off,
    )
    ```

=== "Class"

    ```python title="features/games.py"
    from typing import override

    from phobos import plugins

    switched_off: set[int] = set()


    class Games(plugins.Plugin):
        name = "games"

        @override
        def is_enabled(self, guild_id: int) -> bool:
            return guild_id not in switched_off


    plugin = Games()
    ```

In a server that is switched off, the plugin hears no events, and its commands answer `This is turned off in this server.` People still see the commands in the list. Direct messages always work, and timers go on.

Phobos asks for every single event, so the answer has to be quick. Look into a `set`, not into a database.

The command that fills the set belongs into another plugin. Otherwise nobody can use it to turn the games on again. This one imports the games, as `shop` does with `coins`:

```python title="features/switch.py"
from phobos import permissions
from phobos import plugins

from features import games

plugin = plugins.Plugin("switch", needs=("games",))


@plugin.command(needs=permissions.Permissions.MANAGE_GUILD)
async def toggle(context: plugins.Context) -> None:
    """Turn the games off, or on again."""
    guild_id = context.guild_id or 0  # `needs` wants a server.
    if guild_id in games.switched_off:
        games.switched_off.remove(guild_id)
        await context.respond("The games are on.")
    else:
        games.switched_off.add(guild_id)
        await context.respond("The games are off.")
```

After a restart, the set is empty again. If it has to last, write it into a database too.

## Change the code while the bot runs

`reload` reads the file of a plugin again. This is nice while you write a bot, because you do not have to restart it after each change. This plugin gives you a command for it:

```python title="features/admin.py"
from typing import Annotated

from phobos import bot
from phobos import errors
from phobos import hooks
from phobos import plugins
from phobos import shared

OWNER_ID = 1100000000000000000  # Your own user ID.
plugin = plugins.Plugin("admin", checks=[hooks.OnlyFor(OWNER_ID)])


@plugin.command(ephemeral=True)
async def reload(
    context: plugins.Context,
    name: Annotated[str, "Which plugin"],
    app: shared.Shared[bot.Bot],
) -> None:
    """Read the code of a plugin again."""
    try:
        await app.plugins.reload(name)
    except errors.PluginError as error:
        await context.respond(str(error))
    else:
        await context.respond(f"The new code of {name} runs.")
```

Change something in `features/dice.py`, save it, and use `/reload` with the name `dice`. If the new code has a mistake, the old version goes on, and the answer says why:

```text
features.dice: ModuleNotFoundError: No module named 'randon'. The old version still runs.
```

!!! danger "Not everybody may reload"

    Without the check, everybody who sees the command could use it. `/reload` runs only what is in your folder, but it also shows errors from your code.

Some things to know:

- `reload` takes the name of the plugin, not of its file.
- It reads the file of the plugin again, and nothing that this file imports. After a change in `_words.py`, restart the bot.
- For a moment, neither the old nor the new version hears events.
- A plugin that another one `needs` cannot be reloaded. Unload the other one first, and load it again after that.
- It is made for writing a bot. When people use your bot, restart it for a new version. After a restart you know exactly which code runs.

### Keep what the plugin knows

After a reload, a plugin starts from zero. `save` and `restore` carry something over:

```python
class Score(plugins.Plugin):
    name = "score"

    def __init__(self) -> None:
        super().__init__()
        self.points: dict[int, int] = {}

    @override
    def save(self) -> dict[int, int]:
        return dict(self.points)

    @override
    def restore(self, state: dict[int, int]) -> None:
        self.points = state
```

The old version saves, and the new one restores before its `on_load` runs. Use only simple things: numbers, texts, lists and dictionaries. This works for a reload and not for a restart. What must survive a restart belongs into a file or a database, as in the plugin `notes` above.

## Unload

```python
await app.plugins.unload("dice")
```

This happens then, in this order:

1. No new events, commands and clicks come in.
2. Whatever runs in the plugin may finish, for up to 5 seconds. Then it is stopped. If a command or a click fails, also because it was stopped, its [handler for errors](errors-and-logging.md#handle-an-error-yourself) gets time too: up to 5 seconds more, to clean up and to answer the person.
3. Timers and jobs are cancelled. Files and databases close, the newest first.

Nothing of the plugin is left, and [Inside Phobos](../how-it-works/phobos-inside.md#what-a-plugin-leaves-behind) explains how that works. When the bot stops, all plugins unload in the same way.

## Without a bot

Plugins need no `bot.Bot`. A [`plugins.PluginManager`][phobos.plugins.PluginManager] takes what you have, such as only a dispatcher for events:

```python
async def main() -> None:
    dispatcher = listeners.Dispatcher()
    manager = plugins.PluginManager(dispatcher=dispatcher)
    client = gateway.GatewayClient(token, intents=intents.UNPRIVILEGED)
    async with manager, client:
        await manager.load_folder("features")
        async for event in client:
            dispatcher.dispatch(event)
```

If a plugin has a command and the manager has no place for commands, it does not load, and the error says so. [examples/plugins_alone.py](https://github.com/artyyykiwi/phobos/blob/main/examples/plugins_alone.py) is a whole program with commands.

## What goes wrong

Every text starts with the file or the plugin that has the problem. If several files are broken, you see all of them in one error.

### `There is no plugin in this file.`

The file has no variable `plugin` and no function `create`. If it is only a helper for other files, start its name with an underscore.

### `create returned NoneType, but it must return a plugin.`

The last line of `create` has to be `return plugin`.

### `app.run() starts an event loop, but one runs already.`

A plugin has `from bot import app` in it. Write a function `create(app)`, [as above](#what-the-file-must-have). It gets the bot without an import.

### `There is no such file. Write its name as in an import, such as my_bot.plugins.dice.`

Phobos looks for the folder beside the file that you start. Write points between the names and no `.py`: `features.dice`, not `features/dice.py`.

### `'dice' was loaded as an object, so there is no file to read again.`

`reload` works only for a plugin that came from `load_folder` or `load_file`.

### `No plugin with the name 'dicee' is loaded. Did you mean dice?`

`reload` and `unload` want the name that stands in `plugins.Plugin("dice")`, not the name of the file. `app.plugins.loaded` has all names.

### `Dice.roll: it is a method, and there is no object to call it on.`

There is a `@commands.command()` above a method. Take it away, and return `commands.command()(self.roll)` in `provide_commands`, [as in the class above](#a-function-or-a-class).

### `Activity.on_message_create: nobody calls it.`

A method of a plugin needs the mark `@listeners.listen()`. Its name alone does nothing. That is so for every name of an event, also for names from other libraries, such as `on_message`. Only `on_load` works without a mark. If your own code calls the method, give it another name, or call it with `self.` in the same class. With a name that is no event, such as `on_paid`, the plugin loads, and the log warns if nothing in the class calls the method.

### `A loaded plugin takes nothing new.`

Something calls `@plugin.command()` or `plugin.add(...)` after the plugin was loaded. Use the scope: `scope.add(...)`.

### `The plugin 'games' is not loaded any more, so its scope takes nothing new.`

A task of the old version still runs. It was started with `asyncio.create_task`. Start it with `scope.spawn`.

### `/roll is taken by roll. Rename one of them.`

Two plugins have a command with the same name.

### My change does nothing

Have you saved the file and used `/reload`? Is the change in a file that the plugin only imports? Then restart the bot.

--8<-- "help.md"

## Next

- [Timers](timers.md): work that comes back every hour or every day
- [Settings](settings.md): one file for the token, the prefix and the channels
- [Testing](testing.md): try a plugin without Discord
