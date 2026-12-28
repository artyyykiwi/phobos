# Servers, roles and members

People have voted. Now the bot brings them together: it makes a channel and a role for the film night, it announces the film, and it can invite a friend.

You need the file `bot.py` from the end of [Buttons and forms](buttons-and-forms.md). The finished file is [at the end of this page](#the-whole-program).

## What the bot may do

So far your bot has only the permission to send messages. For this page it needs two more, **Manage Roles** and **Manage Channels**:

1. In Discord, open the settings of your server, and there **Roles**.
2. Choose the role that has the name of your bot. Discord made it when the bot came in.
3. Under **Permissions**, turn on **Manage Roles** and **Manage Channels**, and save.

Do you want to bring the bot into another server later? Then add the same permissions in the [Developer Portal](https://discord.com/developers/applications), on the page **Installation** under **Default Install Settings**. The install link asks for them from then on.

Give a bot only what it needs. With **Administrator** it may do everything, and so could a mistake in your program, or somebody who has stolen the token.

## The server is an object

In Discord's code, a server is called a guild. A command gets it like this:

```python
@app.command()
async def about(context: bot.Context) -> None:
    """Show something about this server."""
    guild = await context.fetch_guild()
    await context.respond(f"{guild.name} has {len(guild.roles)} roles.")
```

A command arrives with very little: who used it, and the ID of the server. [`context.fetch_guild`][phobos.interactions.Context.fetch_guild] asks Discord for the rest. In a direct message there is no server, so the command stops there, and the person reads "This only works in a server."

The object can do things. This is how most of Discord works in Phobos:

```python
await member.add_role(role)
await member.send("The film starts in ten minutes.")
await channel.edit(topic="Tonight: Robot Soup")
await message.reply("Good idea.")
await message.delete()

async for old in channel.history(most=20):
    print(old.author.display_name)
```

You have an object, you write a dot, and your editor shows what it can do. Everything that talks to Discord needs `await`. `channel.history` brings many messages one after the other, so it stands in an `async for`.

## Find a role and a channel

The bot needs a role and a channel, and it finds them by their names:

```python
night_role = models.find(guild.roles, name="Film night")
night_channel = models.find(await guild.fetch_channels(), name="film-night")
```

[`models.find`][phobos.models.find] goes through a list and returns the first thing that fits, or `None` if there is nothing. The types say that too, so your editor warns you when you forget about it. The roles come with the server. For the channels, the bot has to ask, so there is an `await`.

The bot asks Discord each time here. That is fine for a command that people use a few times a day. A busy bot can remember roles and channels with a [cache](../guides/cache.md).

## Make them

```python
ROLE = "Film night"
CHANNEL = "film-night"
MODERATOR = permissions.Permissions.MANAGE_GUILD


@app.command(needs=MODERATOR)
async def setup(context: bot.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(f"{role} and {channel} are ready.", private=True)
```

First it looks what is there, and it makes only what is missing. So you can use `/setup` twice, and nothing is there twice.

- `permissions=permissions.Permissions(0)` makes a role that allows nothing. Zero is no permission at all.
- `mentionable=True` lets people and bots ping this role.
- In a text, `{role}` and `{channel}` become names to click on.

Not everybody should do that. `needs=MODERATOR` lets only people through who have the permission **Manage Server**. In Discord's code it is called `MANAGE_GUILD`. Discord does not show the command to anybody else. If they still get to it, the bot refuses, and they get a private answer. The file needs `from phobos import permissions` at the top.

`/watched` gets the same, so that nobody can empty the list for fun. Change the line above it to `@app.command(needs=MODERATOR)`.

[Permissions and checks](../guides/permissions-and-checks.md) shows more ways to say who may do what. Read it before you write a command that bans or mutes somebody. Such a command needs one more line, [`await context.check_rank(who)`][phobos.interactions.Context.check_rank]. Without it, a moderator can use the bot against the people above them.

## Give the role

Who wants a ping when a film starts? `/notify` gives you the role, and a second `/notify` takes it back:

```python
@app.command()
async def notify(context: bot.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if member.has_role(role):
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)
```

`context.member` is the person as a member of this server, with their roles in it. `context.user` is the same person without a server. In a direct message there is no member, so the first lines look for that.

## Announce the film

`/announce` takes the film with the most votes and says when it starts. The whole command is [below](#the-whole-program). The interesting part is the message:

```python
wait = datetime.timedelta(hours=3)
start = markdown.time(wait, "full")
await channel.send(
    f"{role} We watch a film on {start}.",
    mentions=layouts.Mentions(roles=[role.id]),
)
```

- [`markdown.time`][phobos.markdown.time] writes a time that everybody sees in their own time zone and language, so nobody has to calculate.
- `layouts.Mentions(roles=[role.id])` allows this message to ping one role. Without it, Phobos sends the text, but nobody gets a ping.

In the command, `wait` is an option with the type `datetime.timedelta`. People write `3h`, `90m` or `2d`, and that is the same moment for everybody. The file needs `import datetime` and `from phobos import markdown` at the top.

`channel.send` writes into the channel of the film night, wherever somebody used the command. The command still needs an answer of its own, so it ends with a private one.

## Write to a person

```python
@app.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: bot.Context, friend: Annotated[models.Member, "Who should come"]
) -> None:
    """Ask somebody to come to the film night."""
    text = f"{context.user.display_name} wants to watch a film with you."
    try:
        await friend.send(text)
    except errors.ForbiddenError:
        await context.respond(
            f"{friend.display_name} takes no messages.", private=True
        )
    else:
        await context.respond(
            f"I have asked {friend.display_name}.", private=True
        )
```

With the type `models.Member`, people choose somebody from the server, and `friend` is that member. `friend.send` writes a direct message.

This can fail, and it is nobody's mistake: people can turn off direct messages from others in a server. Then Discord refuses, and Phobos raises [`errors.ForbiddenError`][phobos.errors.ForbiddenError]. Here `except` catches it and says so.

`checks` is a list of rules that run before the command. `hooks.Cooldown(3, seconds=600)` allows three invitations in ten minutes for each person. Without it, somebody could use your bot to annoy people. The file needs `from phobos import hooks` for it.

## Which objects can act

An object can act because it knows the client of your bot. Everything that Phobos gives you knows it: what comes from a command, from an event, or from another object.

An object that you made yourself does not. `models.Role(...)` makes no role in Discord. It is only a note in your program, and `await role.delete()` fails with it. To make a real one, use `guild.create_role(...)`.

Objects also never change. If you need a copy with another value, for example in a test, take [`models.replace`][phobos.models.replace]. The copy still knows its client:

```python
renamed = models.replace(role, name="Cinema")
```

[Models](../guides/models.md) tells the whole story.

## The whole program

```python title="bot.py"
import dataclasses
import datetime
import itertools
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import layouts
from phobos import markdown
from phobos import models
from phobos import permissions

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")
RUST = 0xC1543A
MOST = 10
ROLE = "Film night"
CHANNEL = "film-night"
MODERATOR = permissions.Permissions.MANAGE_GUILD

app = bot.Bot()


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


def draw_list(genre: str | None) -> layouts.Message:
    """Returns the list, or only the films of one kind."""
    found = [film for film in films.values() if genre in (None, film.genre)]
    if not found:
        return layouts.layout("There is no film yet. Use `/add`.")
    found.sort(key=lambda film: len(film.votes), reverse=True)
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


@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")


@app.command()
async def ping(context: bot.Context) -> None:
    """Check that the bot is awake."""
    await context.respond("Pong!")


@app.command()
async def add(
    context: bot.Context,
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
    context: bot.Context,
    genre: Annotated[
        str | None, commands.string("Only this kind", choices=GENRES)
    ] = None,
) -> None:
    """See what everybody wants to watch."""
    await context.respond(draw_list(genre))


@app.command("film")
async def show_film(
    context: bot.Context, film: Annotated[int, "Which one"]
) -> None:
    """Look at one film."""
    await context.respond(draw_film(find(film)))


@app.command(needs=MODERATOR)
async def watched(
    context: bot.Context, film: Annotated[int, "Which one"]
) -> None:
    """Take a film off the list."""
    title = find(film).title
    del films[film]
    await context.respond(f"**{title}** is off the list.")


@show_film.suggests("film")
@watched.suggests("film")
async def find_titles(context: bot.Context, text: str) -> dict[str, int]:
    """Finds films by a part of their title."""
    return {
        film.title: film.number
        for film in films.values()
        if text.casefold() in film.title.casefold()
    }


@app.command()
async def download(context: bot.Context) -> None:
    """Get the whole list as a file."""
    lines = [
        f"{film.title}, {film.genre}, {film.minutes} minutes"
        for film in films.values()
    ]
    if not lines:
        raise errors.CheckFailedError("There is no film yet.")
    file = layouts.File("films.txt", "\n".join(lines).encode())
    await context.respond("Here is the list.", files=[file], private=True)


@app.button("vote", "Vote", Place)
async def vote(context: bot.Context, place: Place) -> None:
    """Counts a vote. The second click takes it back."""
    film = find(place.film)
    if context.user.id in film.votes:
        film.votes.remove(context.user.id)
    else:
        film.votes.add(context.user.id)
    await context.update(draw_list(place.genre))


@app.button("write", "Write a comment", Place)
async def write(context: bot.Context, place: Place) -> None:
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
    context: bot.Context, place: Place, text: str, seen: bool
) -> None:
    """Puts the comment on the card."""
    film = find(place.film)
    name = context.user.display_name
    if seen:
        name += " (has seen it)"
    film.comments.append(f"{name}: {text}")
    await context.update(draw_film(film))


@app.menu(
    "snacks",
    "Pick what you bring",
    choices=["Popcorn", "Fruit", "Drinks", "Pizza"],
    max_values=4,
)
async def bring(context: bot.Context, picked: list[str]) -> None:
    """Tells everybody who brings what."""
    await context.respond(f"{context.user} brings {', '.join(picked)}.")


@app.command()
async def snacks(context: bot.Context) -> None:
    """Ask who brings what."""
    await context.respond("Who brings what?", components=[bring.build()])


@app.command(needs=MODERATOR)
async def setup(context: bot.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(f"{role} and {channel} are ready.", private=True)


@app.command()
async def notify(context: bot.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if member.has_role(role):
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)


@app.command(needs=MODERATOR)
async def announce(
    context: bot.Context,
    wait: Annotated[datetime.timedelta, "Time until the start, such as 3h"],
) -> None:
    """Announce the film with the most votes."""
    if not films:
        raise errors.CheckFailedError("There is no film yet.")
    guild = await context.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if role is None or channel is None:
        raise errors.CheckFailedError("Use /setup first.")
    film = max(films.values(), key=lambda film: len(film.votes))
    start = markdown.time(wait, "full")
    await channel.send(
        f"{role} We watch **{film.title}** on {start}.",
        mentions=layouts.Mentions(roles=[role.id]),
    )
    await context.respond(f"It is in {channel}.", private=True)


@app.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: bot.Context, friend: Annotated[models.Member, "Who should come"]
) -> None:
    """Ask somebody to come to the film night."""
    text = f"{context.user.display_name} wants to watch a film with you."
    try:
        await friend.send(text)
    except errors.ForbiddenError:
        await context.respond(
            f"{friend.display_name} takes no messages.", private=True
        )
    else:
        await context.respond(
            f"I have asked {friend.display_name}.", private=True
        )


app.run()
```

Use `/setup` first. Then get the role with `/notify`, add a film, and announce it.

## What goes wrong

### The person reads `I am not allowed to do this. I need a permission or a higher role.`

Discord has refused what the bot wanted to do. The terminal has the details, in a line with `403, code 50013. Missing Permissions.` Look at the start of this line.

- `POST /guilds/.../roles` means that it wanted to make a role. It needs **Manage Roles**, as [above](#what-the-bot-may-do).
- `PUT /guilds/.../members/.../roles/...` means that it wanted to give a role. If the bot has the permission, look at the order of the roles in the settings. A bot can only give roles that stand below its own highest role. A role that the bot made stands low enough, but you or somebody else may have moved it.

### `403, code 50007. Cannot send messages to this user.`

This person takes no messages from the bot. No permission helps here. Catch the error, as `/invite` does.

### `This Role has no client, so Role.delete() cannot work.`

You made this object yourself, so it only exists in your program. [Which objects can act](#which-objects-can-act) explains it.

### `AttributeError: 'InteractionContext' object has no attribute 'guild'`

A command knows only the ID of its server. Write `guild = await context.fetch_guild()`.

### The person reads `You need these permissions: Manage Server.`

The rule works, and this person does not have the permission. It has the same name in the settings of the server.

### Discord does not show `/setup` to me

Only people with the permission **Manage Server** see it. If the server is not yours, ask the owner for it.

### The role is in the message, but nobody gets a ping

Does the message have `mentions=layouts.Mentions(roles=[role.id])`? And is the role mentionable? You find that in the settings of the role in Discord.

--8<-- "help.md"

## Next

So far somebody has to use a command before anything happens. The [next page](events.md) lets the bot see for itself what is going on.
