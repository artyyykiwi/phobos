# Listen to events

A command waits until somebody uses it. With events, the bot sees what happens in the server and acts on its own. On this page it welcomes new members, and everybody who reacts with popcorn gets the role for the film night.

You need the file `bot.py` from the end of [Servers, roles and members](servers.md). The finished file is [at the end of this page](#the-whole-program).

## You know one already

Your bot has listened to an event since the first page:

```python
@app.listen()
async def greet(event: events.MessageCreate) -> None:
    """Answers a person who mentions the bot."""
    if not event.author.bot and app.me in event.mentions:
        await event.respond("Pong!")
```

`@app.listen()` says that the function wants events. The type after `event:` says which one. The name of the function is free.

So for something else, only the type changes. A few that people often need:

| It happens | The type |
| --- | --- |
| somebody writes a message | `events.MessageCreate` |
| somebody reacts to a message | `events.MessageReactionAdd` |
| somebody joins the server | `events.GuildMemberAdd` |
| somebody leaves the server | `events.GuildMemberRemove` |
| somebody joins or leaves a voice channel | `events.VoiceStateUpdate` |

The guide about [events](../guides/events.md) explains more of them, and the [reference](../reference/events/index.md) has all.

## Tell Discord what you want to hear

Discord does not send everything to every bot. Your bot says at the start which groups of events it wants. Such a group is called an intent. A new [`bot.Bot`][phobos.bot.Bot] asks for all that are free for everybody, and they have the name `intents.UNPRIVILEGED`.

Three groups are not free, because they tell much about people: who the members are, who is online, and what everybody writes. Discord calls them privileged. For these you need two steps. New members belong to the first one.

First, turn it on in the portal:

1. Open the [Developer Portal](https://discord.com/developers/applications) and choose your app.
2. Open the page **Bot**.
3. Under **Privileged Gateway Intents**, turn on **Server Members Intent**, and save.

Second, ask for it in the program:

```python
app = bot.Bot(intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS)
```

The line `|` means "and also". The file needs `from phobos import intents` at the top.

Do you need the third group, to read messages? Often not. Your bot always gets the text of messages that mention it, of direct messages, and of its own. For everything else, commands are the better way. [Intents](../guides/intents.md) has the details.

## Welcome a new member

The bot writes into the channel of the film night. It finds the channel as on the last page:

```python
CHANNEL = "film-night"


@app.listen()
async def welcome(event: events.GuildMemberAdd) -> None:
    """Greets a new member in the channel for the film night."""
    guild = await event.fetch_guild()
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if channel is not None:
        await channel.send(
            f"Welcome, {event.mention}! `/films` shows what we watch next."
        )
```

A `GuildMemberAdd` is a whole member, so `event.mention` is there, and you could also write `event.send(...)` or `event.add_role(...)`. Discord sends only the ID of the server with it, and `event.fetch_guild()` asks for the rest.

If nobody has used `/setup`, there is no channel, and the bot says nothing. In a command you would tell the person. In an event there is nobody to tell.

## React to a reaction

The text of `/announce` now ends with "React with popcorn if you come." The bot puts the first popcorn there, so that people only have to click on it. In short, it works like this, and [the program below](#the-whole-program) has the whole command:

```python
message = await channel.send("React with popcorn if you come.")
await message.react("\N{POPCORN}")
```

`channel.send` returns the message that it has sent, and `message.react` adds the reaction. `"\N{POPCORN}"` is Python's way to write an emoji by its name. You can also put the emoji itself between the quotes.

For this, the bot needs two more permissions. Turn on **Add Reactions** and **Read Message History**, in [the same place](servers.md#what-the-bot-may-do) as before.

Now the other direction. Somebody clicks on the popcorn, and the bot gives them the role:

```python
ROLE = "Film night"
POPCORN = "\N{POPCORN}"


@app.listen()
async def count_in(event: events.MessageReactionAdd) -> None:
    """Gives the role to everybody who reacts with popcorn."""
    member = event.member
    if member is None or member.user is None or member.user.bot:
        return
    if event.emoji != POPCORN:
        return
    channel = await event.fetch_channel()
    if channel.name != CHANNEL:
        return
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is not None:
        await member.add_role(role)
```

The event comes for every reaction in the whole server, so most of the function says what it does not want:

1. In a direct message there is no member. And `member.user.bot` skips bots, also your own, because it has put the first popcorn there.
2. Another emoji does not count.
3. Another channel does not count.

The cheap questions come first. The first two only look at what is there already. Only the last one asks Discord something.

What is left is somebody who wants to come. `member.add_role` gives them the role. If they have it already, nothing happens. And if somebody takes the popcorn away again, they keep the role until they use `/notify`. If you do not want that, listen to `events.MessageReactionRemove` too.

## Things to know about events

- The bot hears events only while it runs. If somebody joins while it is off, it never learns of that.
- A function that fails does not stop the bot, and it does not disturb the other functions. The log shows the error.
- An event has no person who waits for an answer, so there is no time limit of three seconds.
- Several functions can listen to the same event. All of them are called.

[The gateway](../how-it-works/gateway.md) shows how events come to your computer.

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
from phobos import intents
from phobos import layouts
from phobos import markdown
from phobos import models
from phobos import permissions

GENRES = ("Comedy", "Adventure", "Horror", "Animation", "Other")
RUST = 0xC1543A
MOST = 10
ROLE = "Film night"
CHANNEL = "film-night"
POPCORN = "\N{POPCORN}"
MODERATOR = permissions.Permissions.MANAGE_GUILD

app = bot.Bot(intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS)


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
    message = await channel.send(
        f"{role} We watch **{film.title}** on {start}. "
        "React with popcorn if you come.",
        mentions=layouts.Mentions(roles=[role.id]),
    )
    await message.react(POPCORN)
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


@app.listen()
async def welcome(event: events.GuildMemberAdd) -> None:
    """Greets a new member in the channel for the film night."""
    guild = await event.fetch_guild()
    channel = models.find(await guild.fetch_channels(), name=CHANNEL)
    if channel is not None:
        await channel.send(
            f"Welcome, {event.mention}! `/films` shows what we watch next."
        )


@app.listen()
async def count_in(event: events.MessageReactionAdd) -> None:
    """Gives the role to everybody who reacts with popcorn."""
    member = event.member
    if member is None or member.user is None or member.user.bot:
        return
    if event.emoji != POPCORN:
        return
    channel = await event.fetch_channel()
    if channel.name != CHANNEL:
        return
    guild = await member.fetch_guild()
    role = models.find(guild.roles, name=ROLE)
    if role is not None:
        await member.add_role(role)


app.run()
```

Announce a film and click on the popcorn. For the welcome, ask a friend to join your server.

## What goes wrong

### `welcome would never hear GuildMemberAdd.`

The program does not ask for the intent. The whole text says what to write: `intents=intents.UNPRIVILEGED | intents.Intents.GUILD_MEMBERS`.

### `Discord closed the gateway with 4014.`

The program asks for an intent, but it is not turned on in the portal. Look again at **Privileged Gateway Intents**. Is it the right app, and did you save?

### `welcome: the type of the first parameter must be one event class.`

Phobos does not know which event you want. Write the type: `event: events.GuildMemberAdd`.

### `AttributeError: module 'phobos.events' has no attribute 'GuildMemberAdded'`

There is no event with this name. Python often says at the end of the line which one you meant.

### The bot does not react to my message

The text of most messages is empty for a bot without the right intent. The guide about intents tells [which messages you can read, and how to get the rest](../guides/intents.md#read-the-text-of-messages).

### Nothing happens after the popcorn

- Is the channel really called `film-night`?
- Is there a role `Film night`? Use `/setup` again.
- Does the log show `403, code 50013`? Then the bot [may not give the role](servers.md#what-goes-wrong).

--8<-- "help.md"

## Next

The file has about 350 lines now. The [next page](plugins.md) cuts it into pieces that you can change one by one, without a restart.
