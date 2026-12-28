# Moderation

This guide builds a small plugin for the people who look after a server. They can warn somebody, let them be quiet for a while, kick them and ban them. They can also delete messages and close a channel. A second plugin writes down which messages were changed or deleted.

Moderation is where a mistake hurts most. So this page also says what each command must refuse, and how you test that.

## What the bot needs

Give the bot these permissions, when you invite it or later with a role: Timeout Members, Kick Members, Ban Members, Manage Messages, Manage Roles, View Channels, Send Messages and Read Message History. It does not need Administrator. [Security](security.md#take-only-what-you-need) says why that matters.

Then move the role of the bot up in the list of roles. The bot can only act on people whose highest role is below its own.

The files on this page go into the folder `features`, and `bot.py` loads them. [The smallest plugin](plugins.md#the-smallest-plugin) shows how to do that.

## Warn, timeout, kick and ban

```python title="features/moderation.py"
import datetime
from typing import Annotated

from phobos import commands
from phobos import errors
from phobos import hooks
from phobos import markdown
from phobos import models
from phobos import permissions
from phobos import plugins

P = permissions.Permissions
NOTHING = datetime.timedelta(0)
DAY = datetime.timedelta(days=1)

plugin = plugins.Plugin("moderation")


@plugin.command(needs=P.MODERATE_MEMBERS, ephemeral=True)
async def warn(
    context: plugins.Context, who: models.Member, reason: str
) -> None:
    """Warn a member."""
    await context.check_rank(who)
    try:
        await who.send(f"A moderator warns you: {reason}")
    except errors.ForbiddenError:
        await context.respond("They take no messages from me.")
        return
    await context.respond(f"I have warned {who.mention}.")


@plugin.command(
    needs=P.MODERATE_MEMBERS,
    checks=[hooks.BotNeeds(P.MODERATE_MEMBERS)],
    ephemeral=True,
)
async def timeout(
    context: plugins.Context,
    who: models.Member,
    duration: Annotated[
        datetime.timedelta,
        commands.duration("Such as 10m, 2h or 1d", max_value=28 * DAY),
    ],
    reason: str,
) -> None:
    """Let a member be quiet for a while."""
    await context.check_rank(who)
    await who.timeout(duration, reason=f"{context.user.username}: {reason}")
    end = markdown.time(duration)
    await context.respond(f"{who.mention} is quiet until {end}.")


@plugin.command(
    needs=P.KICK_MEMBERS,
    checks=[hooks.BotNeeds(P.KICK_MEMBERS)],
    ephemeral=True,
)
async def kick(
    context: plugins.Context, who: models.Member, reason: str
) -> None:
    """Remove a member. They can come back with an invite."""
    await context.check_rank(who)
    await who.kick(reason=f"{context.user.username}: {reason}")
    await context.respond(f"{who.mention} is gone.")


@plugin.command(
    needs=P.BAN_MEMBERS, checks=[hooks.BotNeeds(P.BAN_MEMBERS)], ephemeral=True
)
async def ban(
    context: plugins.Context,
    who: models.Member,
    reason: str,
    delete: Annotated[
        datetime.timedelta,
        commands.duration(
            "Delete the messages of 1h or 7d", max_value=7 * DAY
        ),
    ] = NOTHING,
) -> None:
    """Ban a member. They cannot come back."""
    await context.check_rank(who)
    await who.ban(
        reason=f"{context.user.username}: {reason}",
        delete_message_seconds=delete,
    )
    await context.respond(f"{who.mention} is banned.")
```

Four things protect the server:

| Code | It refuses |
| --- | --- |
| `needs=P.KICK_MEMBERS` | everybody without this permission. Discord also hides the command from them |
| `hooks.BotNeeds(P.KICK_MEMBERS)` | everybody, while the bot itself lacks it. The person reads which one is missing |
| `context.check_rank(who)` | a moderator who wants to kick somebody with the same rank or a higher one. [Discord does not look at that](permissions-and-checks.md#who-stands-above-whom), because the bot does the work |
| `max_value=` | a time that Discord does not allow. A timeout ends after 28 days at the latest |

Put `check_rank` first. Whatever stands above it happens also when the person is refused.

Three more things are good to know:

- **The audit log of the server names the bot**, and not the moderator. That is why their name stands in the `reason`.
- **`ephemeral=True` keeps the answers private.** Nobody else sees who was warned, and why.
- **A ban deletes no messages** if you do not say so. `delete` is for people who have filled the server with spam.

`timeout(None)` ends a timeout early. To let somebody come back after a ban, call `guild.unban(user_id)`.

Nothing here remembers a warning. To count them, write each one into [a database](../tutorial/settings-and-storage.md).

## Delete many messages

Add this to the same file:

```python
@plugin.command(
    needs=P.MANAGE_MESSAGES,
    checks=[hooks.BotNeeds(P.MANAGE_MESSAGES | P.READ_MESSAGE_HISTORY)],
    ephemeral=True,
)
async def purge(
    context: plugins.Context,
    most: Annotated[
        int, commands.integer("How many", min_value=1, max_value=100)
    ],
    who: Annotated[models.User | None, "Only from this person"] = None,
) -> None:
    """Delete the newest messages here."""

    def fits(message: models.Message) -> bool:
        return who is None or message.author == who

    channel = await context.fetch_channel()
    gone = await channel.purge(most, check=fits, reason=context.user.username)
    await context.respond(f"{len(gone)} messages are gone.")
```

`most` says how many messages it looks at. With `who`, it can delete fewer. Pinned messages stay, and so does everything that is older than two weeks. Discord does not delete such old messages in one go.

`who` is a `models.User` here, because the person may have left the server already.

## Close a channel

```python
@plugin.command(
    needs=P.MANAGE_CHANNELS,
    checks=[hooks.BotNeeds(P.MANAGE_ROLES | P.VIEW_CHANNEL)],
)
async def lock(context: plugins.Context) -> None:
    """Let nobody write in this channel."""
    guild = await context.fetch_guild()
    channel = await context.fetch_channel()
    await channel.change_permissions(guild, deny=P.SEND_MESSAGES)
    await context.respond("This channel is closed for now.")


@plugin.command(
    needs=P.MANAGE_CHANNELS,
    checks=[hooks.BotNeeds(P.MANAGE_ROLES | P.VIEW_CHANNEL)],
)
async def unlock(context: plugins.Context) -> None:
    """Let people write in this channel again."""
    guild = await context.fetch_guild()
    channel = await context.fetch_channel()
    await channel.change_permissions(guild, clear=P.SEND_MESSAGES)
    await context.respond("This channel is open again.")
```

The server itself stands for everybody in it. `deny` takes the permission away, and `clear` goes back to what the roles say. Do not write `allow` to open the channel, because then people could write there who could not do so before.

All other settings of the channel stay as they are. So a role that has its own permission to write in this channel can still do it. For most servers, that is right: the moderators can go on.

It does not work in a thread, because a thread has no permissions of its own. There, `change_permissions` raises a `ValueError`.

## Write down what was deleted

Discord says that a message is gone, but not what was in it. The bot has to remember it, and for that it needs the text of the messages. Turn on **Message Content Intent** in the [Developer Portal](https://discord.com/developers/applications), on the page **Bot**, and change `bot.py`:

```python title="bot.py"
from phobos import bot
from phobos import cache
from phobos import intents

app = bot.Bot(
    intents=intents.UNPRIVILEGED | intents.Intents.MESSAGE_CONTENT,
    cache=cache.Cache(messages=1000),
)

app.run(lambda: app.plugins.load_folder("features"))
```

This is a plugin of its own, so that you can leave it out:

```python title="features/message_log.py"
from phobos import cache
from phobos import events
from phobos import layouts
from phobos import markdown
from phobos import models
from phobos import plugins
from phobos import restful
from phobos import shared

# The ID of each server, and of the channel there that only moderators see.
LOGS = {1100000000000000000: 1200000000000000000}

plugin = plugins.Plugin("message-log")


def describe(title: str, old: models.Message) -> layouts.Embed:
    return layouts.Embed(
        title,
        markdown.code_block(old.content[:3000]),
        fields=[
            layouts.Field("From", old.author.mention),
            layouts.Field("Channel", f"<#{old.channel_id}>"),
        ],
    )


@plugin.listen()
async def note_deleted(
    event: events.MessageDelete,
    memory: shared.Shared[cache.Cache],
    rest: shared.Shared[restful.RESTClient],
) -> None:
    log_id = LOGS.get(event.guild_id or 0)
    old = memory.before(event)
    if log_id is None or old is None or old.author.bot:
        return
    await rest.send_message(log_id, describe("Deleted", old))


@plugin.listen()
async def note_changed(
    event: events.MessageUpdate,
    memory: shared.Shared[cache.Cache],
    rest: shared.Shared[restful.RESTClient],
) -> None:
    log_id = LOGS.get(event.guild_id or 0)
    old = memory.before(event)
    if log_id is None or old is None or old.author.bot:
        return
    if old.content != event.content:
        await rest.send_message(log_id, describe("Changed", old))
```

[`memory.before(event)`](cache.md#messages-and-what-was-there-before) is the message as it was. It is `None` if the bot has not seen the message, for example because it is older than the last start.

- **Every server has its own log.** Without `LOGS`, messages from one server would end up in the log of another one. Direct messages have no server, so they are in no log.
- **An embed pings nobody**, and `code_block` shows a text as it is. So nobody can hide a link in the log.
- **`MessageUpdate` also comes for a new preview or a pin.** That is why the last function compares the texts.
- **`/purge` is not in this log.** Many messages at once are one other event, `events.MessageDeleteBulk`. There, `memory.before(event)` returns all messages that it knew.

!!! warning "People delete messages for a reason"

    Somebody may have posted their address by accident. Tell people in your rules that there is a log. Delete old entries. The log has the messages of all channels that the bot can see, also of hidden ones, so let only people read it who may read all of them.

## Test it

Test first what must not happen. These tests need no token and no Discord. [Testing](testing.md) shows how to start them:

```python title="test_moderation.py"
from phobos import models
from phobos import permissions
from phobos import testing

from features import moderation

P = permissions.Permissions
HIGH = models.Role(id=models.Snowflake(7), name="Moderators", position=2)
BEN = models.Member(user=models.User(id=models.Snowflake(5), username="ben"))


async def test_a_stranger_kicks_nobody() -> None:
    stranger = testing.FakeContext()

    answers = await testing.run(
        moderation.kick, stranger, who=BEN, reason="Spam"
    )

    assert answers[0].content == "You need these permissions: Kick Members."
    assert stranger.rest.calls == []


async def test_nobody_kicks_people_with_the_same_rank() -> None:
    moderator = testing.FakeContext(allowed=P.KICK_MEMBERS, roles=[HIGH])
    other = models.replace(BEN, roles=(HIGH.id,))

    answers = await testing.run(
        moderation.kick, moderator, who=other, reason="Spam"
    )

    assert "stands below you" in answers[0].content
    assert "remove_guild_member" not in str(moderator.rest.calls)


async def test_the_audit_log_has_the_name_of_the_moderator() -> None:
    moderator = testing.FakeContext(allowed=P.KICK_MEMBERS, roles=[HIGH])

    answers = await testing.run(
        moderation.kick, moderator, who=BEN, reason="Spam"
    )

    assert answers[0].content == "<@5> is gone."
    assert answers[0].is_private
    assert moderator.rest.calls[-1] == testing.Call(
        name="remove_guild_member",
        arguments=(moderator.guild_id, 5),
        options={"reason": "ada: Spam"},
    )
```

`roles=[HIGH]` gives the moderator a role. Without one, they stand as low as everybody else, and `check_rank` refuses them.

The log is a normal function, so a test can call it. The cache gets the message first, and then its end:

```python title="test_message_log.py"
from phobos import cache
from phobos import events
from phobos import restful
from phobos import testing

from features import message_log


async def test_a_message_of_another_server_stays_there() -> None:
    context = testing.FakeContext(guild_id=8)
    rest = context.rest.make_client(restful.RESTClient)
    memory = cache.Cache(messages=10)
    said = testing.message("My address is ...", context)
    gone = events.MessageDelete(
        id=said.id, channel_id=said.channel_id, guild_id=said.guild_id
    )
    memory.feed(said)
    memory.feed(gone)

    await message_log.note_deleted(gone, memory, rest)

    assert context.rest.calls == []
```

Write the same test with a server that is in `LOGS`, and look at `context.rest.calls`. There must be one call with the name `send` then.

## What goes wrong

### `I need these permissions: Kick Members.`

The bot lacks the permission in this channel. Give it to the role of the bot, and look at the exceptions of the channel.

### `I am not allowed to do this. I need a permission or a higher role.`

The bot has the permission, but the other person stands above it. Move the role of the bot up. Nobody can kick, ban or time out the owner of the server, and nobody can give a timeout to an administrator.

### The log stays empty

- Is the ID of your server in `LOGS`?
- Did somebody write the message before the bot has started? Then the bot does not know it.
- Is the author a bot? They are left out.

### `note_deleted wants 'memory', but the bot has no cache. Write bot.Bot(cache=cache.Cache(...)).`

To keep messages, write `cache=cache.Cache(messages=1000)`, as in the [`bot.py` above](#write-down-what-was-deleted).

### `NotCachedError: This cache does not keep that.`

The bot has a cache, but it keeps no messages. Add `messages=1000`.

--8<-- "help.md"

## Next

- [Permissions and checks](permissions-and-checks.md): more rules, such as a cooldown
- [Cache](cache.md): what else the bot can remember
- [Security](security.md): a list to go through before your bot goes to other servers
