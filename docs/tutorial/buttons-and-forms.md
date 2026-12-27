# Buttons and forms

A message of your bot can have buttons and menus, and a click can open a form. On this page people vote for a film with a click, write a comment about it, and say who brings the snacks.

You need the file `bot.py` from the end of [Messages that look good](messages.md). The finished file is [at the end of this page](#the-whole-program).

## The first button

A button has two halves. One is a function that runs when somebody clicks. The other is the button in a message:

```python
@app.button("hello", "Say hello", components.Empty)
async def hello(
    context: interactions.Context, state: components.Empty
) -> None:
    """Says hello to everybody."""
    await context.respond(f"{context.user.mention} says hello.")


@app.command()
async def wave(context: interactions.Context) -> None:
    """Show a button."""
    button = hello.build(components.Empty())
    await context.respond("Who is there?", components=[layouts.row(button)])
```

`"hello"` is the name of the button. Nobody sees it, but it must be different for each one. `"Say hello"` stands on the button. A button can carry data. This one has none, and `components.Empty` says so. You will change that in a moment. `hello.build(...)` makes the button for a message, and [`layouts.row`][phobos.layouts.row] puts buttons next to each other. A row has room for five. The button is grey. The guide shows [the other styles](../guides/components.md#a-button). The top of the file needs `from phobos import components`.

Put both functions above `app.run()` and try `/wave`. The film night does not need them, so take them out again after that.

The person who clicks needs an answer within three seconds, as with a command. [Interactions](../how-it-works/interactions.md) shows what happens between the finger and your function.

## Which film is it?

Every film in the list gets its own button. When somebody clicks, the bot must know which film it belongs to. So the button carries this with it:

```python
class Place(models.Model, frozen=True, kw_only=True):
    """What a button knows: its film, and which list it stands in."""

    film: int
    genre: str | None = None
```

This is a small class for data that travels. `film` is the number of the film. `genre` says which list the button stands in, so that the bot can draw the same list again. `frozen=True` and `kw_only=True` belong to every such class. The file needs `from phobos import models` at the top.

Phobos writes these values into the button itself, and Discord sends them back with the click. Your bot remembers nothing. So an old button still works after you start the bot again, even a week later. There is not much room: a button carries at most 100 characters, with its name. A number is short, and that is why films have one. [A place for data in every button](../how-it-works/interactions.md#a-place-for-data-in-every-button) shows how it looks inside.

## Vote

A film now remembers who voted, and what people think. This is the top of the file, below the imports. Only the marked lines are new:

```python hl_lines="16 17"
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
    votes: set[int] = dataclasses.field(default_factory=set)
    comments: list[str] = dataclasses.field(default_factory=list)


films: dict[int, Film] = {}
numbers = itertools.count(1)


def find(number: int) -> Film:
    """Returns a film, or tells the person that it is not there."""
    if number not in films:
        raise errors.CheckFailedError("This film is not on the list.")
    return films[number]
```

`votes` is a set. It holds the ID of each person, and nobody can be in it twice. Put the class `Place` below `Film`.

The button and the list belong together, because the list shows the button, and the button draws the list again. This `draw_list` takes the place of the old one:

```python
@app.button("vote", "Vote", Place)
async def vote(context: interactions.Context, place: Place) -> None:
    """Counts a vote. The second click takes it back."""
    film = find(place.film)
    if context.user.id in film.votes:
        film.votes.remove(context.user.id)
    else:
        film.votes.add(context.user.id)
    await context.update(draw_list(place.genre))


def draw_list(genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = [film for film in films.values() if genre in (None, film.genre)]
    found.sort(key=lambda film: len(film.votes), reverse=True)
    parts: list[models.Component] = [
        layouts.section(
            f"**{film.title}**\n{film.genre}, {film.minutes} minutes",
            f"Votes: {len(film.votes)}",
            beside=vote.build(Place(film=film.number, genre=genre)),
        )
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

`@app.button("vote", "Vote", Place)` says that this button carries a `Place`. The function gets it as its second parameter. A click counts your vote, and another click takes it back.

[`context.update`][phobos.interactions.Context.update] changes the message with the button. With `context.respond`, every click would send a new one.

In the list, `layouts.section` puts text on the left and one thing beside it on the right. `vote.build(Place(...))` makes the button for exactly this film. The films with the most votes now come first.

## Ask for text

A form is a window with fields. Discord calls it a modal. A command can open one, and a button too. Here a button on the card of a film opens it. `draw_film` shows this button and the last five comments, and the marked lines in it are new:

```python hl_lines="35 40 41 42 46 47"
@app.button("write", "Write a comment", Place)
async def write(context: interactions.Context, place: Place) -> None:
    """Opens the form."""
    await context.open_form(comment.build(place))


@app.form(
    "comment",
    "Your comment",
    Place,
    fields={
        "text": components.TextField(
            "What do you think?", long=True, max_length=200
        ),
        "seen": components.CheckField("I have seen it before"),
    },
)
async def comment(
    context: interactions.Context, place: Place, text: str, seen: bool
) -> None:
    """Puts the comment on the card."""
    film = find(place.film)
    name = context.user.display_name
    if seen:
        name += " (has seen it)"
    film.comments.append(f"{name}: {text}")
    await context.update(draw_film(film))


def draw_film(film: Film) -> layouts.Message:
    """Returns the card of one film."""
    length = f"{film.minutes} minutes"
    card = layouts.Embed(
        title=film.title,
        description="\n".join(film.comments[-5:]) or None,
        color=RUST,
        fields=[
            layouts.Field(name="Kind", value=film.genre, inline=True),
            layouts.Field(name="Length", value=length, inline=True),
            layouts.Field(
                name="Votes", value=str(len(film.votes)), inline=True
            ),
        ],
        footer=layouts.Footer(text=f"Film {film.number}"),
    )
    button = write.build(Place(film=film.number))
    return layouts.Message(embeds=[card], components=[layouts.row(button)])
```

The first function belongs to the button. It has only one job: `context.open_form` shows the form. This must be the first answer to the click, so do slow work later, when the form comes back.

The form itself has a name, a title and its fields:

- `TextField` is a field for text. With `long=True`, it has several lines.
- `CheckField` is a box to tick.

There are two more kinds, a list to choose from and a place for files. [Buttons, menus and forms](../guides/components.md) has them.

The keys in `fields` are the names of the parameters: what somebody writes into `"text"` arrives as `text`. The `Place` goes from the button into the form, and from there to the function. So the function still knows the film.

`context.update` also works here. It changes the message with the button that opened the form.

## Choose from a menu

Who brings what? A menu lets people choose, and `max_values` says how many things:

```python
class Snacks(components.Menu[components.Empty]):
    """Asks who brings what."""

    name = "snacks"
    placeholder = "Pick what you bring"
    choices = ("Popcorn", "Fruit", "Drinks", "Pizza")
    max_values = 4
    state_type = components.Empty

    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        """Tells everybody."""
        name = context.user.mention
        await context.respond(f"{name} brings {', '.join(values)}.")


app.add_component(Snacks())


@app.command()
async def snacks(context: interactions.Context) -> None:
    """Ask who brings what."""
    menu = Snacks.build(components.Empty())
    await context.respond("Who brings what?", components=[layouts.row(menu)])
```

A menu is always a class. The lines at the top describe it, and `pick` runs when somebody has chosen. `values` holds what they chose. This menu carries no data either, so its state is `components.Empty`. The top of the file needs `from collections.abc import Sequence`. In a message, a menu needs a row of its own, without buttons beside it.

`Snacks()` makes one object of the class, and `app.add_component` gives it to the bot. If you forget this line, the menu appears, but nobody answers when people use it. Decorators such as `@app.button` do it for you.

Buttons and forms can be classes too. The same guide shows both styles.

## The whole program

```python title="bot.py"
from collections.abc import Sequence
import dataclasses
import itertools
import os
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import models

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
    votes: set[int] = dataclasses.field(default_factory=set)
    comments: list[str] = dataclasses.field(default_factory=list)


class Place(models.Model, frozen=True, kw_only=True):
    """What a button knows: its film, and which list it stands in."""

    film: int
    genre: str | None = None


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
        description="\n".join(film.comments[-5:]) or None,
        color=RUST,
        fields=[
            layouts.Field(name="Kind", value=film.genre, inline=True),
            layouts.Field(name="Length", value=length, inline=True),
            layouts.Field(
                name="Votes", value=str(len(film.votes)), inline=True
            ),
        ],
        footer=layouts.Footer(text=f"Film {film.number}"),
    )
    button = write.build(Place(film=film.number))
    return layouts.Message(embeds=[card], components=[layouts.row(button)])


def draw_list(genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = [film for film in films.values() if genre in (None, film.genre)]
    found.sort(key=lambda film: len(film.votes), reverse=True)
    parts: list[models.Component] = [
        layouts.section(
            f"**{film.title}**\n{film.genre}, {film.minutes} minutes",
            f"Votes: {len(film.votes)}",
            beside=vote.build(Place(film=film.number, genre=genre)),
        )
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


@app.button("vote", "Vote", Place)
async def vote(context: interactions.Context, place: Place) -> None:
    """Counts a vote. The second click takes it back."""
    film = find(place.film)
    if context.user.id in film.votes:
        film.votes.remove(context.user.id)
    else:
        film.votes.add(context.user.id)
    await context.update(draw_list(place.genre))


@app.button("write", "Write a comment", Place)
async def write(context: interactions.Context, place: Place) -> None:
    """Opens the form."""
    await context.open_form(comment.build(place))


@app.form(
    "comment",
    "Your comment",
    Place,
    fields={
        "text": components.TextField(
            "What do you think?", long=True, max_length=200
        ),
        "seen": components.CheckField("I have seen it before"),
    },
)
async def comment(
    context: interactions.Context, place: Place, text: str, seen: bool
) -> None:
    """Puts the comment on the card."""
    film = find(place.film)
    name = context.user.display_name
    if seen:
        name += " (has seen it)"
    film.comments.append(f"{name}: {text}")
    await context.update(draw_film(film))


class Snacks(components.Menu[components.Empty]):
    """Asks who brings what."""

    name = "snacks"
    placeholder = "Pick what you bring"
    choices = ("Popcorn", "Fruit", "Drinks", "Pizza")
    max_values = 4
    state_type = components.Empty

    async def pick(
        self,
        context: interactions.Context,
        state: components.Empty,
        values: Sequence[str],
    ) -> None:
        """Tells everybody."""
        name = context.user.mention
        await context.respond(f"{name} brings {', '.join(values)}.")


app.add_component(Snacks())


@app.command()
async def snacks(context: interactions.Context) -> None:
    """Ask who brings what."""
    menu = Snacks.build(components.Empty())
    await context.respond("Who brings what?", components=[layouts.row(menu)])


app.run()
```

Start the bot, add two films, and vote in `/films`. Then open a film with `/film` and write a comment.

!!! note "After a restart"

    The buttons survive a restart, but this bot still forgets its films. An old button then says "This film is not on the list." When you add new films, they start at number 1 again, so an old button can even mean a new film. This ends on the page about [settings and storage](settings-and-storage.md).

## What goes wrong

### `a button cannot stand in components, only in layouts.row or layouts.section(beside=...)`

Put the button into a row: `components=[layouts.row(button)]`.

### `TypeError: Button.build() missing 1 required positional argument: 'state'`

This button carries data, and you did not give it any. Write `vote.build(Place(film=film.number))`.

### `A form must be the first answer, and there is one already.`

Your function answered before it opened the form, or it worked for more than two seconds. Open the form first.

### `Someone used the button or the form 'snacks', but this registry does not have it.`

The bot has no such button, menu or form. Did you forget `app.add_component(Snacks())`? Or did you give it another name? Then the ones in old messages still have the old name.

### `comment: it needs a parameter 'seen' for what Phobos passes in.`

A field of the form has no parameter with the same name. Add it, or take the field away.

### `The button 'vote' has a custom_id of 283 characters, but Discord allows 100.`

The button carries too much. Put only a number into it, and keep the rest in your program.

### `Snacks: it has no state_type.`

A class for a menu must say what it carries. Write `state_type = components.Empty` for nothing.

--8<-- "help.md"

## Next

The bot now knows what people want to see. The [next page](servers.md) brings them together: it makes a channel and a role, and it announces the film.
