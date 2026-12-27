"""The list of films. The pages show it from line 3 on."""

from collections.abc import Sequence
from typing import Annotated

from phobos import commands
from phobos import components
from phobos import errors
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import shared

import storage

RUST = 0xC1543A
MOST = 10

plugin = plugins.Plugin("films")
is_moderator = hooks.Needs(permissions.Permissions.MANAGE_GUILD)


class Place(models.Model, frozen=True, kw_only=True):
    """What a button knows: its film, and which list it stands in."""

    film: int
    genre: str | None = None


def draw_film(film: storage.Film) -> layouts.Message:
    """Returns the card of one film."""
    length = f"{film.minutes} minutes"
    votes = str(len(film.votes))
    card = layouts.Embed(
        title=film.title,
        description="\n".join(film.comments[-5:]) or None,
        color=RUST,
        fields=[
            layouts.Field(name="Kind", value=film.genre, inline=True),
            layouts.Field(name="Length", value=length, inline=True),
            layouts.Field(name="Votes", value=votes, inline=True),
        ],
        footer=layouts.Footer(text=f"Film {film.number}"),
    )
    button = write.build(Place(film=film.number))
    return layouts.Message(embeds=[card], components=[layouts.row(button)])


def draw_list(films: storage.Films, genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    parts: list[models.Component] = [
        layouts.section(
            f"**{film.title}**\n{film.genre}, {film.minutes} minutes",
            f"Votes: {len(film.votes)}",
            beside=vote.build(Place(film=film.number, genre=genre)),
        )
        for film in films.search(genre=genre)[:MOST]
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


@plugin.command()
async def add(
    context: interactions.Context,
    films: shared.Shared[storage.Films],
    title: Annotated[str, commands.string("What it is called", max_length=80)],
    minutes: Annotated[
        int, commands.integer("How long it is", min_value=1, max_value=600)
    ],
    genre: Annotated[
        str, commands.string("What kind of film", choices=storage.GENRES)
    ] = "Other",
) -> None:
    """Add a film to the list."""
    await context.respond(draw_film(films.add(title, genre, minutes)))


@plugin.command("films")
async def list_films(
    context: interactions.Context,
    films: shared.Shared[storage.Films],
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=storage.GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    await context.respond(draw_list(films, genre))


@plugin.command("film")
async def show_film(
    context: interactions.Context,
    films: shared.Shared[storage.Films],
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Look at one film."""
    await context.respond(draw_film(films.find(film)))


@plugin.command(checks=[is_moderator])
async def watched(
    context: interactions.Context,
    films: shared.Shared[storage.Films],
    film: Annotated[int, commands.integer("Which one", autocomplete=True)],
) -> None:
    """Take a film off the list."""
    title = films.find(film).title
    films.remove(film)
    await context.respond(f"**{title}** is off the list.")


@show_film.suggests
@watched.suggests
async def find_titles(
    option: str, text: str, films: shared.Shared[storage.Films]
) -> dict[str, int]:
    """Finds films by a part of their title."""
    return {film.title: film.number for film in films.search(text)}


@plugin.command()
async def download(
    context: interactions.Context, films: shared.Shared[storage.Films]
) -> None:
    """Get the whole list as a file."""
    lines = [
        f"{film.title}, {film.genre}, {film.minutes} minutes"
        for film in films.search()
    ]
    if not lines:
        raise errors.CheckFailedError("There is no film yet.")
    data = "\n".join(lines).encode()
    file = layouts.File(name="films.txt", data=data)
    message = layouts.Message(content="Here is the list.", files=[file])
    await context.respond(message, private=True)


@plugin.button("vote", "Vote", Place)
async def vote(
    context: interactions.Context,
    place: Place,
    films: shared.Shared[storage.Films],
) -> None:
    """Counts a vote. The second click takes it back."""
    films.vote(place.film, context.user.id)
    await context.update(draw_list(films, place.genre))


@plugin.button("write", "Write a comment", Place)
async def write(context: interactions.Context, place: Place) -> None:
    """Opens the form."""
    await context.open_form(comment.build(place))


@plugin.form(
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
    context: interactions.Context,
    place: Place,
    text: str,
    seen: bool,
    films: shared.Shared[storage.Films],
) -> None:
    """Puts the comment on the card."""
    name = context.user.display_name
    if seen:
        name += " (has seen it)"
    films.comment(place.film, f"{name}: {text}")
    await context.update(draw_film(films.find(place.film)))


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


plugin.add_component(Snacks())


@plugin.command()
async def snacks(context: interactions.Context) -> None:
    """Ask who brings what."""
    menu = Snacks.build(components.Empty())
    await context.respond("Who brings what?", components=[layouts.row(menu)])
