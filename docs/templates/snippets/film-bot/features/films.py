"""The list of films. The pages show it from line 3 on."""

from typing import Annotated

from phobos import commands
from phobos import components
from phobos import errors
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import plugins
from phobos import shared

import storage

RUST = 0xC1543A
MOST = 10
MODERATOR = permissions.Permissions.MANAGE_GUILD

plugin = plugins.Plugin("films")


class Place(models.Model, frozen=True, kw_only=True):
    """What a button knows: its film, and which list it stands in."""

    film: int
    genre: str | None = None


def draw_film(film: storage.Film) -> layouts.Message:
    """Returns the card of one film, with a button."""
    card = layouts.Embed(
        film.title,
        "\n".join(film.comments[-5:]) or None,
        color=RUST,
        fields=[
            layouts.Field("Kind", film.genre, inline=True),
            layouts.Field("Length", f"{film.minutes} minutes", inline=True),
            layouts.Field("Votes", str(len(film.votes)), inline=True),
        ],
        footer=f"Film {film.number}",
    )
    button = write.build(Place(film=film.number))
    return layouts.Message(embeds=[card], components=[button])


def draw_list(films: storage.Films, genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = films.search(genre=genre)
    if not found:
        return layouts.layout("There is no film yet. Use `/add`.")
    rows = [
        layouts.section(
            f"**{film.title}**\n{film.genre}, {film.minutes} minutes",
            f"Votes: {len(film.votes)}",
            beside=vote.build(Place(film=film.number, genre=genre)),
        )
        for film in found[:MOST]
    ]
    return layouts.layout(
        layouts.box(
            f"## {genre or 'All films'}",
            layouts.separator(),
            *rows,
            color=RUST,
        )
    )


@plugin.command()
async def add(
    context: plugins.Context,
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
    context: plugins.Context,
    films: shared.Shared[storage.Films],
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=storage.GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    await context.respond(draw_list(films, genre))


@plugin.command("film")
async def show_film(
    context: plugins.Context,
    films: shared.Shared[storage.Films],
    film: Annotated[int, "Which one"],
) -> None:
    """Look at one film."""
    await context.respond(draw_film(films.find(film)))


@plugin.command(needs=MODERATOR)
async def watched(
    context: plugins.Context,
    films: shared.Shared[storage.Films],
    film: Annotated[int, "Which one"],
) -> None:
    """Take a film off the list."""
    title = films.find(film).title
    films.remove(film)
    await context.respond(f"**{title}** is off the list.")


@show_film.suggests("film")
@watched.suggests("film")
async def find_titles(
    context: plugins.Context, text: str, films: shared.Shared[storage.Films]
) -> dict[str, int]:
    """Finds films by a part of their title."""
    return {film.title: film.number for film in films.search(text)}


@plugin.command()
async def download(
    context: plugins.Context, films: shared.Shared[storage.Films]
) -> None:
    """Get the whole list as a file."""
    lines = [
        f"{film.title}, {film.genre}, {film.minutes} minutes"
        for film in films.search()
    ]
    if not lines:
        raise errors.CheckFailedError("There is no film yet.")
    file = layouts.File("films.txt", "\n".join(lines).encode())
    await context.respond("Here is the list.", files=[file], private=True)


@plugin.button("vote", "Vote", Place)
async def vote(
    context: plugins.Context,
    place: Place,
    films: shared.Shared[storage.Films],
) -> None:
    """Counts a vote. The second click takes it back."""
    films.vote(place.film, context.user.id)
    await context.update(draw_list(films, place.genre))


@plugin.button("write", "Write a comment", Place)
async def write(context: plugins.Context, place: Place) -> None:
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
    context: plugins.Context,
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


@plugin.menu(
    "snacks",
    "Pick what you bring",
    choices=["Popcorn", "Fruit", "Drinks", "Pizza"],
    max_values=4,
)
async def bring(context: plugins.Context, picked: list[str]) -> None:
    """Tells everybody who brings what."""
    await context.respond(f"{context.user} brings {', '.join(picked)}.")


@plugin.command()
async def snacks(context: plugins.Context) -> None:
    """Ask who brings what."""
    await context.respond("Who brings what?", components=[bring.build()])
