# Messages that look good

A message can be more than text. On this page, a film gets a card with a color, the list gets a frame, and people can download the list as a file.

You need the file `bot.py` from the end of [Commands with options](commands.md). The finished file is [at the end of this page](#the-whole-program).

## A card

Discord calls this kind of card an embed. This is a small one:

```python
card = layouts.Embed(
    title="Robot Soup",
    description="A robot opens a restaurant.",
    color=0xC1543A,
)
await context.respond(layouts.Message(embeds=[card]))
```

Until now, `context.respond` got a text. For everything else, give it a [`layouts.Message`][phobos.layouts.Message]. It can hold text, up to 10 embeds, buttons and files. The file needs `from phobos import layouts` at the top.

The color is the line on the left side of the card. `0xC1543A` is the same as `#C1543A` on a website: two characters each for red, green and blue. This one is the red of Mars.

Always write the names, as in `title=...`. Without them, Python does not know which text is which.

## A card for each film

The method `describe` can go now. The class only says what a film is, and a new function draws it. `numbers` and `find` stay as they are:

```python
RUST = 0xC1543A


@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int


films: dict[int, Film] = {}
numbers = itertools.count(1)


def find(number: int) -> Film:
    """Returns a film, or tells the person that it is not there."""
    if number not in films:
        raise errors.CheckFailedError("This film is not on the list.")
    return films[number]


def draw_film(film: Film) -> layouts.Message:
    """Returns the card of one film."""
    length = f"{film.minutes} minutes"
    card = layouts.Embed(
        title=film.title,
        color=RUST,
        fields=[
            layouts.Field(name="Kind", value=film.genre, inline=True),
            layouts.Field(name="Length", value=length, inline=True),
        ],
        footer=layouts.Footer(text=f"Film {film.number}"),
    )
    return layouts.Message(embeds=[card])
```

A field is a small title with a text below it. With `inline=True`, several fields stand next to each other. A footer is small text at the bottom. An embed can have more, such as pictures, links and a time, and [`layouts.Embed`][phobos.layouts.Embed] shows it all.

The function only returns a message and sends nothing. So `/add` and `/film` can both use it, and a film looks the same everywhere. In each of them, only the last line changes. In `/add`, it is `await context.respond(draw_film(film))`, and this is `/film`:

```python
@app.command("film")
async def show_film(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Look at one film."""
    await context.respond(draw_film(find(film)))
```

## A list in a box

For the list, there is something newer than embeds: a layout. You build it from parts, and you choose the order.

```python
MOST = 10


def draw_list(genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = [film for film in films.values() if genre in (None, film.genre)]
    parts = [
        layouts.text(f"**{film.title}**\n{film.genre}, {film.minutes} minutes")
        for film in found[:MOST]
    ]
    if not parts:
        parts = [layouts.text("There is no film yet. Use `/add`.")]
    return layouts.layout(
        layouts.box(
            layouts.text(f"## {genre or 'All films'}"),
            layouts.separator(),
            *parts,
            color=RUST,
        )
    )
```

Read it from the inside to the outside:

- [`layouts.text`][phobos.layouts.text] is text. `##` at the start makes a heading, and `**` makes bold letters.
- [`layouts.separator`][phobos.layouts.separator] is a thin line.
- [`layouts.box`][phobos.layouts.box] puts a frame around its parts, with a line in your color at the side.
- [`layouts.layout`][phobos.layouts.layout] makes a message out of everything.

`*parts` takes the parts out of the list, as if you had written them one after the other. `found[:MOST]` takes only the first ten films, because a layout has room for 40 parts, and the parts inside of a box count too.

`/films` has less to do now. Under its description there is only one line left, `await context.respond(draw_list(genre))`.

Should you take an embed or a layout? Both are fine. An embed is quick, and everybody knows how it looks. A layout is free, and it can put a button next to each film. The [next page](buttons-and-forms.md) does that. One message is either a layout or it has text and embeds, never both. The guide [compares the two](../guides/layouts.md#which-kind-should-you-take).

## Send a file

`/download` gives you the list as a text file:

```python
@app.command()
async def download(context: interactions.Context) -> None:
    """Get the whole list as a file."""
    lines = [
        f"{film.title}, {film.genre}, {film.minutes} minutes"
        for film in films.values()
    ]
    if not lines:
        raise errors.CheckFailedError("There is no film yet.")
    data = "\n".join(lines).encode()
    file = layouts.File(name="films.txt", data=data)
    message = layouts.Message(content="Here is the list.", files=[file])
    await context.respond(message, private=True)
```

A [`layouts.File`][phobos.layouts.File] needs a name and its content. The content is not text but bytes, and `encode` makes them. For a picture that lies beside `bot.py`, read the bytes from there, with `import pathlib` at the top:

```python
@app.command()
async def poster(context: interactions.Context) -> None:
    """Show the poster of the film night."""
    picture = pathlib.Path("poster.png").read_bytes()
    file = layouts.File(name="poster.png", data=picture)
    await context.respond(layouts.Message(files=[file]))
```

A picture can also stand inside of a card. The guide shows [how](../guides/layouts.md#files-and-pictures).

## Only for one person

`private=True` hides an answer from the others. Discord writes "Only you can see this" below it. It is good for things that nobody else needs, such as the file here, or a mistake. Refusals with `errors.CheckFailedError` are always private.

Private answers are only possible for commands, buttons, menus and forms. A normal message in a channel is for everybody who can read the channel.

## Nobody gets a ping by accident

What happens when somebody adds a film with the title `@everyone`? The bot repeats the title, and everybody sees the word. But nobody gets a ping. In Phobos, a message pings only people that its text mentions, and never `@everyone` or a role, unless you allow it. You do not have to do anything for that.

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
from phobos import layouts

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")
RUST = 0xC1543A
MOST = 10

app = bot.Bot(os.environ["DISCORD_TOKEN"])


@dataclasses.dataclass
class Film:
    """A film that somebody wants to see."""

    number: int
    title: str
    genre: str
    minutes: int


films: dict[int, Film] = {}
numbers = itertools.count(1)


def find(number: int) -> Film:
    """Returns a film, or tells the person that it is not there."""
    if number not in films:
        raise errors.CheckFailedError("This film is not on the list.")
    return films[number]


def draw_film(film: Film) -> layouts.Message:
    """Returns the card of one film."""
    length = f"{film.minutes} minutes"
    card = layouts.Embed(
        title=film.title,
        color=RUST,
        fields=[
            layouts.Field(name="Kind", value=film.genre, inline=True),
            layouts.Field(name="Length", value=length, inline=True),
        ],
        footer=layouts.Footer(text=f"Film {film.number}"),
    )
    return layouts.Message(embeds=[card])


def draw_list(genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = [film for film in films.values() if genre in (None, film.genre)]
    parts = [
        layouts.text(f"**{film.title}**\n{film.genre}, {film.minutes} minutes")
        for film in found[:MOST]
    ]
    if not parts:
        parts = [layouts.text("There is no film yet. Use `/add`.")]
    return layouts.layout(
        layouts.box(
            layouts.text(f"## {genre or 'All films'}"),
            layouts.separator(),
            *parts,
            color=RUST,
        )
    )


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
    await context.respond(draw_film(film))


@app.command("films")
async def list_films(
    context: interactions.Context,
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    await context.respond(draw_list(genre))


@app.command("film")
async def show_film(
    context: interactions.Context,
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Look at one film."""
    await context.respond(draw_film(find(film)))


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


@app.command()
async def download(context: interactions.Context) -> None:
    """Get the whole list as a file."""
    lines = [
        f"{film.title}, {film.genre}, {film.minutes} minutes"
        for film in films.values()
    ]
    if not lines:
        raise errors.CheckFailedError("There is no film yet.")
    data = "\n".join(lines).encode()
    file = layouts.File(name="films.txt", data=data)
    message = layouts.Message(content="Here is the list.", files=[file])
    await context.respond(message, private=True)


app.run()
```

## What goes wrong

When a message cannot be sent, people read "Something went wrong.", and the terminal has the reason.

### `TypeError: Extra positional arguments provided`

You wrote `layouts.Embed("Robot Soup")` without the name. Write `layouts.Embed(title="Robot Soup")`.

### `AttributeError: 'int' object has no attribute 'strip'`

A field of an embed got a number, such as `value=film.minutes`. Make text out of it with `str(film.minutes)`.

### `Discord would refuse this message. parts: 45, the limit is 40`

A layout has too many parts. Show fewer things, as `MOST` does here. Phobos counts before it sends, so you see the reason in words.

### `TypeError: a bytes-like object is required, not 'str'`

The `data` of a file is text. Write `.encode()` behind it.

### The bot answers, but the answer looks as before

Did you save the file, stop the bot and start it again? A running bot does not see your changes.

--8<-- "help.md"

## Next

People can read the list now, but they still have to write to change something. The [next page](buttons-and-forms.md) adds buttons.
