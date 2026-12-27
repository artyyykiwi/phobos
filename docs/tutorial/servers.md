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
async def about(context: interactions.Context) -> None:
    """Show something about this server."""
    guild = await context.fetch_guild()
    roles = await guild.fetch_roles()
    await context.respond(f"{guild.name} has {len(roles)} roles.")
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
ROLE = "Film night"
CHANNEL = "film-night"


async def find_role(guild: models.Guild) -> models.Role | None:
    """Returns the role for the film night, if it is there."""
    for role in await guild.fetch_roles():
        if role.name == ROLE:
            return role
    return None


async def find_channel(guild: models.Guild) -> models.Channel | None:
    """Returns the channel for the film night, if it is there."""
    for channel in await guild.fetch_channels():
        if channel.name == CHANNEL:
            return channel
    return None
```

If there is none, the function returns `None`. The types say that too, so your editor warns you when you forget about it.

A bot asks Discord here each time. That is fine for a command that people use a few times a day. A busy bot can remember roles and channels with a [cache](../guides/cache.md).

## Make them

```python
is_moderator = hooks.Needs(permissions.Permissions.MANAGE_GUILD)


@app.command(checks=[is_moderator])
async def setup(context: interactions.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = await find_role(guild)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = await find_channel(guild)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(
        f"{role.mention} and {channel.mention} are ready.", private=True
    )
```

First it looks what is there, and it makes only what is missing. So you can use `/setup` twice, and nothing is there twice.

- `permissions=permissions.Permissions(0)` makes a role that allows nothing. Zero is no permission at all.
- `mentionable=True` lets people and bots ping this role.
- `role.mention` and `channel.mention` become names to click on.

Not everybody should do that. `checks=[is_moderator]` lets only people through who have the permission **Manage Server**. In Discord's code it is called `MANAGE_GUILD`. Everybody else gets a private answer.

`/watched` gets the same check, so that nobody can empty the list for fun. Change the line above it to `@app.command(checks=[is_moderator])`.

[Permissions and checks](../guides/permissions-and-checks.md) has more checks, and shows how to write your own.

The two new imports are `from phobos import hooks` and `from phobos import permissions`.

## Give the role

Who wants a ping when a film starts? `/notify` gives you the role, and a second `/notify` takes it back:

```python
@app.command()
async def notify(context: interactions.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    role = await find_role(await member.fetch_guild())
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if role.id in member.roles:
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)
```

`context.member` is the person as a member of this server, with their roles in it. `context.user` is the same person without a server. In a direct message there is no member, so the first lines look for that.

`member.roles` holds only the IDs of the roles, so the `if` asks for `role.id`.

## Announce the film

`/announce` takes the film with the most votes and says when it starts. The whole command is [below](#the-whole-program). The interesting part is the message:

```python
start = datetime.datetime.now(datetime.UTC)
start += datetime.timedelta(hours=3)
text = f"{role.mention} We watch a film on <t:{int(start.timestamp())}:F>."
mentions = layouts.Mentions(roles=[role.id])
await channel.send(layouts.Message(content=text, mentions=mentions))
```

- `<t:...:F>` is a time. The number counts the seconds since 1970. Everybody sees it in their own time zone and language, so nobody has to calculate. The command asks for hours for the same reason: "in 3 hours" is the same moment everywhere. The file needs `import datetime` at the top.
- `layouts.Mentions(roles=[role.id])` allows this message to ping one role. Without it, Phobos sends the text, but nobody gets a ping.

`channel.send` writes into the channel of the film night, wherever somebody used the command. The command still needs an answer of its own, so it ends with a private one.

## Write to a person

```python
@app.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: interactions.Context,
    friend: Annotated[models.Member, commands.member("Who should come")],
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

The option `commands.member` lets people choose somebody from the server, and `friend` is that member. `friend.send` writes a direct message.

This can fail, and it is nobody's mistake: people can turn off direct messages from others in a server. Then Discord refuses, and Phobos raises [`errors.ForbiddenError`][phobos.errors.ForbiddenError]. Here `except` catches it and says so.

`hooks.Cooldown(3, seconds=600)` allows three invitations in ten minutes for each person. Without it, somebody could use your bot to annoy people.

## Which objects can act

An object can act because it knows the client of your bot. Everything that Phobos gives you knows it: what comes from a command, from an event, or from another object.

An object that you made yourself does not. `models.Role(...)` makes no role in Discord. It is only a note in your program, and `await role.delete()` fails with it. To make a real one, use `guild.create_role(...)`.

Objects also never change. If you need a copy with another value, for example in a test, take [`models.replace`][phobos.models.replace]. The copy still knows its client:

```python
renamed = models.replace(role, name="Cinema")
```

`msgspec.structs.replace` makes a copy too, but that one has forgotten the client. [Models](../guides/models.md) tells the whole story.

## The whole program

```python title="bot.py"
from collections.abc import Sequence
import dataclasses
import datetime
import itertools
import os
from typing import Annotated

from phobos import bot
from phobos import commands
from phobos import components
from phobos import errors
from phobos import events
from phobos import hooks
from phobos import interactions
from phobos import layouts
from phobos import models
from phobos import permissions

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")
RUST = 0xC1543A
MOST = 10
ROLE = "Film night"
CHANNEL = "film-night"

is_moderator = hooks.Needs(permissions.Permissions.MANAGE_GUILD)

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


async def find_role(guild: models.Guild) -> models.Role | None:
    """Returns the role for the film night, if it is there."""
    for role in await guild.fetch_roles():
        if role.name == ROLE:
            return role
    return None


async def find_channel(guild: models.Guild) -> models.Channel | None:
    """Returns the channel for the film night, if it is there."""
    for channel in await guild.fetch_channels():
        if channel.name == CHANNEL:
            return channel
    return None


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


@app.command(checks=[is_moderator])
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


@app.command(checks=[is_moderator])
async def setup(context: interactions.Context) -> None:
    """Make the role and the channel for the film night."""
    guild = await context.fetch_guild()
    role = await find_role(guild)
    if role is None:
        role = await guild.create_role(
            name=ROLE,
            permissions=permissions.Permissions(0),
            mentionable=True,
        )
    channel = await find_channel(guild)
    if channel is None:
        channel = await guild.create_channel(
            name=CHANNEL, topic="Which film, when, and who brings snacks"
        )
    await context.respond(
        f"{role.mention} and {channel.mention} are ready.", private=True
    )


@app.command()
async def notify(context: interactions.Context) -> None:
    """Get a ping for each film night, or stop it."""
    member = context.member
    if member is None:
        raise errors.CheckFailedError("This only works in a server.")
    role = await find_role(await member.fetch_guild())
    if role is None:
        raise errors.CheckFailedError("Somebody has to use /setup first.")
    if role.id in member.roles:
        await member.remove_role(role)
        await context.respond("You get no pings any more.", private=True)
    else:
        await member.add_role(role)
        await context.respond("You get a ping from now on.", private=True)


@app.command(checks=[is_moderator])
async def announce(
    context: interactions.Context,
    hours: Annotated[
        int,
        commands.integer("In how many hours", min_value=1, max_value=168),
    ],
) -> None:
    """Announce the film with the most votes."""
    if not films:
        raise errors.CheckFailedError("There is no film yet.")
    guild = await context.fetch_guild()
    role = await find_role(guild)
    channel = await find_channel(guild)
    if role is None or channel is None:
        raise errors.CheckFailedError("Use /setup first.")
    film = max(films.values(), key=lambda film: len(film.votes))
    start = datetime.datetime.now(datetime.UTC)
    start += datetime.timedelta(hours=hours)
    text = (
        f"{role.mention} We watch **{film.title}** on "
        f"<t:{int(start.timestamp())}:F>."
    )
    mentions = layouts.Mentions(roles=[role.id])
    await channel.send(layouts.Message(content=text, mentions=mentions))
    await context.respond(f"It is in {channel.mention}.", private=True)


@app.command(checks=[hooks.Cooldown(3, seconds=600)])
async def invite(
    context: interactions.Context,
    friend: Annotated[models.Member, commands.member("Who should come")],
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

### `403, code 50013. Missing Permissions. Give the bot the permission that this needs.`

Look at the start of the line. It says what the bot wanted to do.

- `POST /guilds/.../roles` means that it wanted to make a role. It needs **Manage Roles**, as [above](#what-the-bot-may-do).
- `PUT /guilds/.../members/.../roles/...` means that it wanted to give a role. If the bot has the permission, look at the order of the roles in the settings. A bot can only give roles that stand below its own highest role. A role that the bot made stands low enough, but you or somebody else may have moved it.

### `403, code 50007. Cannot send messages to this user.`

This person takes no messages from the bot. No permission helps here. Catch the error, as `/invite` does.

### `This Role has no client, so Role.delete() cannot work.`

You made this object yourself, so it only exists in your program. [Which objects can act](#which-objects-can-act) explains it.

### `AttributeError: 'InteractionContext' object has no attribute 'guild'`

A command knows only the ID of its server. Write `guild = await context.fetch_guild()`.

### The person reads `You need these permissions: Manage Guild.`

The check works, and this person does not have the permission. In the settings of a server, it is called **Manage Server**.

### The role is in the message, but nobody gets a ping

Does the message have `mentions=layouts.Mentions(roles=[role.id])`? And is the role mentionable? You find that in the settings of the role in Discord.

--8<-- "help.md"

## Next

So far somebody has to use a command before anything happens. The [next page](events.md) lets the bot see for itself what is going on.
