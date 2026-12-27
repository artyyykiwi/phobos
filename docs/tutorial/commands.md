# Commands with options

A command can ask for something: a word, a number, a person. On this page your bot learns that, and it gets a real job.

The job is film night. Everybody in your server knows a good film, and nobody can decide. Soon people can write `/add` to put a film on a list, and `/films` to see the list. On the next pages, the bot gets nice messages, buttons to vote, reminders and a file that keeps the films.

You need the file `bot.py` from the end of [Your first bot](first-bot.md). If you lose your way, the finished file is [at the end of this page](#the-whole-program).

## Ask for something

What a person can fill in is called an option. This command has one, and it is called `title`:

```python
@app.command()
async def add(
    context: interactions.Context,
    title: Annotated[str, commands.string("What it is called")],
) -> None:
    """Add a film to the list."""
    await context.respond(f"New on the list: {title}")
```

Every parameter after `context` becomes an option. `Annotated` puts two things together:

- the type: what your function gets. `str` is text.
- the option: what Discord shows. Here it is a text field, with a short explanation for the person who types.

`Annotated` comes from Python and `commands` from Phobos, so the file needs two more imports at the top:

```python
from typing import Annotated

from phobos import commands
```

Stop the bot, put the command above `app.run()`, and start the bot again. `app.run()` always stays the last line, because the bot never learns of a function below it. Now write `/add` in Discord. It asks for a title, and nobody can send the command without one.

There is an option for each kind of thing:

| Type | Option | People enter |
| --- | --- | --- |
| `str` | `commands.string` | text |
| `int` | `commands.integer` | a whole number |
| `float` | `commands.number` | any number |
| `bool` | `commands.boolean` | yes or no |
| `models.Member` | `commands.member` | somebody from this server |
| `commands.UserId` | `commands.user` | a person |
| `commands.ChannelId` | `commands.channel` | a channel |
| `commands.RoleId` | `commands.role` | a role |
| `models.Attachment` | `commands.attachment` | a file |

With the three types that end in `Id`, your function gets only a number, the ID. A `models.Member` is the whole person, with name and roles.

## Remember the films

One title is not enough. A film also has a length and a genre, which is the kind of film. A small class holds it all together, and a dictionary holds the films:

```python
@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int

    def describe(self) -> str:
        """Returns one line about the film."""
        return f"**{self.title}** ({self.genre}, {self.minutes} minutes)"


films: dict[int, Film] = {}
numbers = itertools.count(1)
```

`@dataclasses.dataclass` comes from Python. It lets you write `Film(1, "Robot Soup", "Comedy", 95)` without any more code. Every film has a number. It is short and never changes, so the commands below can say with it which film they mean. `next(numbers)` will give 1, then 2, and so on. The top of the file needs `import dataclasses` and `import itertools`.

`describe` returns one line about the film. The two stars make text bold in Discord.

This list lives only as long as the program runs. When you stop the bot, it forgets the films. That is fine while you try things, and [Settings and storage](settings-and-storage.md) changes it.

## Set limits

Now the real `/add`, with three options. It takes the place of the first one:

```python
GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")


@app.command()
async def add(
    context: interactions.Context,
    title: Annotated[str, commands.string("What it is called", max_length=80)],
    minutes: Annotated[
        int, commands.integer("How long it is", min_value=1, max_value=600)
    ],
    genre: Annotated[
        str, commands.string("What kind of film", choices=GENRES)
    ] = "Other",
) -> None:
    """Add a film to the list."""
    film = Film(next(numbers), title, genre, minutes)
    films[film.number] = film
    await context.respond(f"New on the list: {film.describe()}")
```

Each option says what fits:

- `max_length=80` lets nobody write a title with more than 80 characters.
- `min_value=1` and `max_value=600` allow only a number from 1 to 600.
- `choices=GENRES` shows a list to choose from. Nothing else can be entered. A list can have up to 25 choices.

Discord checks all this before it sends the command, so your function never has to. Phobos checks it once more.

`= "Other"` at the end is a default. It makes the option optional: who leaves it out gets `"Other"`.

## An option that can stay empty

`/films` shows the list. A person can ask for one genre, or for everything:

```python
@app.command("films")
async def list_films(
    context: interactions.Context,
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    lines = [
        f"- {film.describe()}"
        for film in films.values()
        if genre in (None, film.genre)
    ]
    await context.respond("\n".join(lines) or "There is no film yet.")
```

Two things are new:

- `@app.command("films")` gives the command a name of its own. Without it, the command would be called `list_films`, like the function.
- `str | None` with `= None` says that there may be no answer. Then `genre` is `None`, and the list shows all films.

The brackets after `lines =` build a list with one line for each film that fits. A film fits if nobody asked for a genre, or if it has this one. `"\n".join(lines)` puts the lines together, with a line break between them. If the list is empty, the text after `or` is sent.

## Suggest while people type

`/film` shows one film, and `/watched` takes one off the list. Both need to know which film. The films change all the time, so `choices` cannot help. Suggestions can. Discord calls this autocomplete:

```python
def find(number: int) -> Film:
    """Returns a film, or tells the person that it is not there."""
    if number not in films:
        raise errors.CheckFailedError("This film is not on the list.")
    return films[number]


@app.command("film")
async def show_film(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Look at one film."""
    await context.respond(find(film).describe())


@app.command()
async def watched(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Take a film off the list."""
    title = find(film).title
    del films[film]
    await context.respond(f"**{title}** is off the list.")


@show_film.suggests
@watched.suggests
async def find_titles(option: str, text: str) -> dict[str, int]:
    """Finds films by a part of their title."""
    return {
        film.title: film.number
        for film in films.values()
        if text.casefold() in film.title.casefold()
    }
```

`autocomplete=True` tells Discord to ask your bot while somebody types, and `find_titles` answers. It gets the name of the option and the text so far, and returns what fits. In a dictionary, the key is what people see, and the value is what your command gets. So people read a title, and `film` is a number. Discord shows at most 25 suggestions, and Phobos takes the first 25.

With `@show_film.suggests` and `@watched.suggests` above it, the same function works for both commands. `casefold` makes the letters small, so `robot` finds `Robot Soup`.

A suggestion is only a help. A person can have an old one on the screen, from before the film was taken away. So `find` looks if the film is still there.

## Tell people what is wrong

If the film is gone, `find` raises an [`errors.CheckFailedError`][phobos.errors.CheckFailedError]. The file needs `from phobos import errors` for it. You can raise it anywhere in a command, also in a function that the command calls. The command stops there, and the person reads the text:

```text
This film is not on the list.
```

Only this person sees it. For every other error, people read "Something went wrong.", and the details go to your terminal. So nobody sees what is inside your program.

## A function or a class

All commands of this tutorial are functions. Phobos also knows commands as classes. Discord gets the same command from both, and you can mix them:

=== "Function"

    ```python
    @app.command()
    async def double(
        context: interactions.Context,
        number: Annotated[int, commands.integer("Which number")],
    ) -> None:
        """Double a number."""
        await context.respond(str(number * 2))
    ```

=== "Class"

    ```python
    class Double(commands.Command):
        name = "double"
        description = "Double a number"
        number = commands.integer("Which number")

        async def run(self, context: interactions.Context) -> None:
            await context.respond(str(self.number * 2))


    app.add(Double())
    ```

Take what you like to read. The guide about [commands](../guides/commands.md) shows both for everything, and also groups such as `/film add`.

## The whole program

```python title="bot.py"
import dataclasses
import itertools
import os
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import errors
from phobos import events
from phobos import interactions

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")

app = bot.Bot(os.environ["DISCORD_TOKEN"])


@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int

    def describe(self) -> str:
        """Returns one line about the film."""
        return f"**{self.title}** ({self.genre}, {self.minutes} minutes)"


films: dict[int, Film] = {}
numbers = itertools.count(1)


def find(number: int) -> Film:
    """Returns a film, or tells the person that it is not there."""
    if number not in films:
        raise errors.CheckFailedError("This film is not on the list.")
    return films[number]


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


@app.command()
async def add(
    context: interactions.Context,
    title: Annotated[str, commands.string("What it is called", max_length=80)],
    minutes: Annotated[
        int, commands.integer("How long it is", min_value=1, max_value=600)
    ],
    genre: Annotated[
        str, commands.string("What kind of film", choices=GENRES)
    ] = "Other",
) -> None:
    """Add a film to the list."""
    film = Film(next(numbers), title, genre, minutes)
    films[film.number] = film
    await context.respond(f"New on the list: {film.describe()}")


@app.command("films")
async def list_films(
    context: interactions.Context,
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    lines = [
        f"- {film.describe()}"
        for film in films.values()
        if genre in (None, film.genre)
    ]
    await context.respond("\n".join(lines) or "There is no film yet.")


@app.command("film")
async def show_film(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Look at one film."""
    await context.respond(find(film).describe())


@app.command()
async def watched(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Take a film off the list."""
    title = find(film).title
    del films[film]
    await context.respond(f"**{title}** is off the list.")


@show_film.suggests
@watched.suggests
async def find_titles(option: str, text: str) -> dict[str, int]:
    """Finds films by a part of their title."""
    return {
        film.title: film.number
        for film in films.values()
        if text.casefold() in film.title.casefold()
    }


app.run()
```

Start it with `uv run bot.py`. The log now says `Uploaded 5 commands`. Add a few films, and ask for the list.

## What goes wrong

### ``'genre' is wrong. `default` must be one of these: Comedy, Adventure, Horror, Animation, Other.``

The default is not in the list of choices. Look for a typing mistake. If there should be no default choice, write `str | None` and `= None`.

### `/watched has autocomplete=True for 'film', but nobody suggests values.`

An option asks for suggestions, but no function gives them. Write `@watched.suggests` above the function that does.

### `'title' is str, so its option must be commands.string(...), not commands.integer(...).`

The type and the option do not fit together. The table above shows the pairs.

### `'Films' cannot be a name in Discord. Use 1 to 32 small letters, digits, - or _.`

Names of commands and options have only small letters. Write `films`.

### `show_film: /film is taken by list_films. Rename one of them.`

Two commands have the same name. Look at the text in the brackets of `@app.command("...")`.

### `SyntaxError: parameter without a default follows parameter with a default`

In Python, the parameters with `=` come last. So first write the options that everybody must fill in, and then the others.

### `content: 2089 characters, the limit is 2000`

The list is too long for one message. The [next page](messages.md) shows only the first ten films.

### Discord shows no suggestions

Look into the terminal. If `find_titles` fails, the person gets an empty list, and the log has the error.

--8<-- "help.md"

## Next

The bot works, but its answers are plain text. The [next page](messages.md) gives them a frame, a color and a file.
