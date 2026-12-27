# One file for each feature

Your `bot.py` has nearly 400 lines. On this page you cut it into four files. Then each file has one subject, and you can change a feature while the bot runs.

You need the file `bot.py` from the end of [Listen to events](events.md). All files are [at the end of this page](#all-files). The bot will do the same as before, and one new command comes with it.

## The plan

```text
my-bot/
  bot.py            starts the bot
  storage.py        keeps the films
  features/
    films.py        /add, /films, votes, comments, snacks
    night.py        /setup, /notify, /announce, /invite, the welcome
```

A file with a feature is called a plugin. In other libraries, it is a cog or an extension. A plugin has its own commands, buttons and events, and the bot loads it.

`storage.py` is not a plugin. It is a normal Python file that the plugins use.

## A plugin

A plugin looks like a small bot. With its imports, this would be a whole one:

```python
plugin = plugins.Plugin("greetings")


@plugin.command()
async def hi(context: interactions.Context) -> None:
    """Say hi."""
    await context.respond(f"Hi, {context.user.display_name}!")
```

`plugins.Plugin("greetings")` makes the plugin and gives it a name. It stands where `app` stood before, so `@app.command()` becomes `@plugin.command()`. It is the same for `@plugin.listen()`, `@plugin.button(...)`, `@plugin.form(...)` and `plugin.add_component(...)`.

The variable must be called `plugin`, because Phobos looks for this name in the file.

There is no `app` in a plugin, and it does not need one. A plugin must never import `bot.py`. That would start the bot a second time.

## One place for the films

Until now, the films were in the variable `films`, and every function could use it. Now two files need the same list. So the list becomes an object of a class, and the class has a method for everything that people do with films:

```python title="storage.py"
import dataclasses
import itertools

from phobos import errors

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")


@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int
    votes: set[int] = dataclasses.field(default_factory=set)
    comments: list[str] = dataclasses.field(default_factory=list)


class Films:
    """The list of films. It lives as long as the bot runs."""

    def __init__(self) -> None:
        """Starts with an empty list."""
        self._films: dict[int, Film] = {}
        self._numbers = itertools.count(1)

    def add(self, title: str, genre: str, minutes: int) -> Film:
        """Puts a new film on the list."""
        film = Film(next(self._numbers), title, genre, minutes)
        self._films[film.number] = film
        return film

    def find(self, number: int) -> Film:
        """Returns a film, or tells the person that it is not there."""
        if number not in self._films:
            raise errors.CheckFailedError("This film is not on the list.")
        return self._films[number]

    def remove(self, number: int) -> None:
        """Takes a film off the list."""
        del self._films[number]

    def search(self, text: str = "", genre: str | None = None) -> list[Film]:
        """Returns the films that fit, those with many votes first."""
        found = [
            film
            for film in self._films.values()
            if text.casefold() in film.title.casefold()
            and genre in (None, film.genre)
        ]
        return sorted(found, key=lambda film: len(film.votes), reverse=True)

    def vote(self, number: int, user_id: int) -> None:
        """Counts a vote. The second one of a person takes it back."""
        votes = self.find(number).votes
        if user_id in votes:
            votes.remove(user_id)
        else:
            votes.add(user_id)

    def comment(self, number: int, text: str) -> None:
        """Keeps what somebody thinks about a film."""
        self.find(number).comments.append(text)
```

Most of it is your old code. `search` finds films by a part of their title, by their genre, or simply all of them.

`bot.py` makes one such object and shares it with all plugins:

```python
import storage

app.share(storage.Films, storage.Films())
```

A command asks for it with one more parameter:

```python
import storage


@app.command("howmany")
async def count(
    context: interactions.Context, films: shared.Shared[storage.Films]
) -> None:
    """Say how many films there are."""
    await context.respond(f"There are {len(films.search())} films.")
```

`shared.Shared[storage.Films]` says: this is not an option for people, it is something that the bot shares. Phobos finds the object by its class and passes it in. It works the same in listeners, buttons, forms and suggestions.

Why not write `films = storage.Films()` in each plugin? Then each one would have its own list, and `/announce` would know nothing about the votes. [Shared values](../guides/shared-values.md) has more about this.

## Load the folder

The last line of `bot.py` is now this one:

<!-- unchecked: The file `bot.py` below ends with this line, and that one is checked. -->

```python
app.run(lambda: app.plugins.load_folder("features"))
```

`load_folder` loads every file in the folder `features`. `app.run` does that before the bot connects, so you see a mistake at once. The word `lambda:` makes a small function out of the rest of the line, because `app.run` has to choose the moment.

The log now has one more line:

```text
2026-12-27 12:31:05 INFO    phobos.plugins   Loaded the plugins films, night
```

## Change it while the bot runs

You know the way: stop the bot, change something, start it again. With plugins there is a shorter one. `/reload` reads the file of one plugin again:

```python
async def is_owner(context: interactions.Context) -> None:
    """Refuses everybody who does not own the bot."""
    application = await app.rest.get_current_application()
    if context.user.id != application.owner_id:
        raise errors.CheckFailedError("Only the owner of the bot may do this.")


@app.command(checks=[is_owner], ephemeral=True)
async def reload(
    context: interactions.Context,
    plugin: Annotated[
        str, commands.string("Which one", choices=("films", "night"))
    ],
) -> None:
    """Read the file of a plugin again."""
    try:
        await app.plugins.reload(plugin)
    except errors.PluginError as error:
        await context.respond(str(error))
    else:
        await context.respond(f"The new version of {plugin} runs.")
```

`is_owner` is a check that you write yourself. A check is a function that gets the context. If it raises an error, the command does not run. This one asks Discord who owns the app, and refuses everybody else.

`ephemeral=True` makes every answer of the command private.

Try it: change the text "There is no film yet." in `features/films.py`, save the file, and use `/reload`. If your new code has a mistake, the old version goes on, and the answer tells you why:

```text
features.films: SyntaxError: invalid syntax (films.py, line 18). The old version still runs.
```

The films are still there after a reload, because the list lives in `bot.py` and not in the plugin.

`/reload` reads only the file of the plugin. After a change in `storage.py` or `bot.py`, start the bot again. And when other people use your bot, always start it again. Then you know for sure which code runs.

## All files

Make the folder `features` beside `bot.py`, and put these two files into it:

```python title="features/films.py"
--8<--
film-bot/features/films.py:3
--8<--
```

```python title="features/night.py"
--8<--
film-bot/features/night.py:3
--8<--
```

`storage.py` is [above](#one-place-for-the-films), and it lies beside `bot.py`. What is left in `bot.py` is short:

```python title="bot.py"
import os
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import errors
from phobos import events
from phobos import intents
from phobos import interactions

import storage

app = bot.Bot(
    os.environ["DISCORD_TOKEN"],
    intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS,
)
app.share(storage.Films, storage.Films())


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


async def is_owner(context: interactions.Context) -> None:
    """Refuses everybody who does not own the bot."""
    application = await app.rest.get_current_application()
    if context.user.id != application.owner_id:
        raise errors.CheckFailedError("Only the owner of the bot may do this.")


@app.command(checks=[is_owner], ephemeral=True)
async def reload(
    context: interactions.Context,
    plugin: Annotated[
        str, commands.string("Which one", choices=("films", "night"))
    ],
) -> None:
    """Read the file of a plugin again."""
    try:
        await app.plugins.reload(plugin)
    except errors.PluginError as error:
        await context.respond(str(error))
    else:
        await context.respond(f"The new version of {plugin} runs.")


app.run(lambda: app.plugins.load_folder("features"))
```

A plugin can also be a class. Then it can open something when it loads and close it when it unloads. The guide about [plugins](../guides/plugins.md) shows that, and everything else.

## What goes wrong

### `/film wants 'films', but no Films was shared.`

`bot.py` does not share the object. Write `app.share(storage.Films, storage.Films())` above `app.run`.

### `Nothing in features was loaded. features.helpers: There is no plugin in this file.`

Every file in the folder must be a plugin. If yours only helps the others, start its name with an underscore, as in `_helpers.py`. Phobos then skips it.

### `features.films: SyntaxError: invalid syntax (films.py, line 18).`

Python cannot read the file. Look at this line, and at the one above it. If one plugin has a mistake, Phobos loads none of them.

### `The plugin 'night' was not loaded. announce: /ping is taken by ping. Rename one of them.`

Two files have a command with the same name. Did you copy a command into a plugin and forget to remove it from `bot.py`?

### `app.run() starts an event loop, but one runs already.`

A plugin imports `bot.py`, and so the last line of that file ran again. Take the import out. If a plugin really needs `app`, the guide shows [how it gets it](../guides/plugins.md#what-the-file-must-have).

### `What prepares the bot must be a function. Write lambda: in front of it`

You wrote `app.run(app.plugins.load_folder("features"))`. The `lambda:` is missing.

### `feature: There is no such file.`

There is no folder with this name beside `bot.py`. Compare the name in `load_folder` with the name of the folder.

### The log says `Uploaded 2 commands`

The plugins are not loaded. The last line of `bot.py` must be the one with `load_folder`, and not `app.run()` alone.

### My change does nothing

Did you save the file? Did you change `storage.py`? Then `/reload` is not enough, and you have to start the bot again.

--8<-- "help.md"

## Next

The bot still forgets all films when it stops. The [next page](settings-and-storage.md) puts them into a file, and because only `storage.py` knows how films are kept, only that file has to change.
