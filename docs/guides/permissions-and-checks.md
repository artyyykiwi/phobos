# Permissions and checks

A check runs before a command and can say no. For example, only moderators may use it, or nobody may use it twice in a minute. Checks work for [commands](commands.md), and also for [buttons, menus and forms](components.md).

## Ask for a permission

[`hooks.Needs`][phobos.hooks.Needs] refuses everyone who does not have a permission:

=== "Function"

    ```python title="bot.py"
    import os

    from phobos import bot
    from phobos import hooks
    from phobos import interactions
    from phobos import models
    from phobos import permissions

    app = bot.Bot(os.environ["DISCORD_TOKEN"])
    P = permissions.Permissions


    @app.command(checks=[hooks.Needs(P.KICK_MEMBERS)])
    async def kick(context: interactions.Context, who: models.Member) -> None:
        """Remove a member from the server."""
        await who.kick(reason=f"{context.user.username} wanted it")
        await context.respond(f"{who.display_name} is gone.")


    app.run()
    ```

=== "Class"

    ```python title="bot.py"
    import os
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import hooks
    from phobos import interactions
    from phobos import permissions

    app = bot.Bot(os.environ["DISCORD_TOKEN"])
    P = permissions.Permissions


    class Kick(commands.Command):
        name = "kick"
        description = "Remove a member from the server"
        checks = (hooks.Needs(P.KICK_MEMBERS),)
        who = commands.member("Who has to go")

        @override
        async def run(self, context: interactions.Context) -> None:
            await self.who.kick(reason=f"{context.user.username} wanted it")
            await context.respond(f"{self.who.display_name} is gone.")


    app.add(Kick())

    app.run()
    ```

Everyone else reads this, and `kick` does not run:

```text
You need these permissions: Kick Members.
```

- If people need several permissions, join them with `|`: `hooks.Needs(P.KICK_MEMBERS | P.BAN_MEMBERS)`.
- An administrator may do everything, so Phobos lets them through.
- In a direct message nobody has permissions, so it refuses everyone there.
- It is about the channel where the person uses the command. Discord adds up the roles and the exceptions of the channel. [IDs and permissions](../how-it-works/ids-and-permissions.md#who-may-do-what) shows how.
- If the command does something in another channel, look at that one too. [Security](security.md#other-channels) shows it.

The reference has [all permissions][phobos.permissions.Permissions]. A few have another name in Discord's app: `MANAGE_GUILD` is Manage Server there, and `MODERATE_MEMBERS` is Timeout Members.

!!! warning "Your bot lends its power to people"

    Discord looks only at the roles of the bot, and not at those of the person behind the command. A moderator could use `/kick` on another moderator whose role is above their own. If that matters in your server, look at the other person too:

    ```python
    @app.command(checks=[hooks.Needs(P.BAN_MEMBERS)])
    async def ban(context: interactions.Context, who: models.Member) -> None:
        """Ban a member."""
        allowed = await who.fetch_permissions()
        if allowed.allows(P.BAN_MEMBERS):
            raise errors.CheckFailedError("This person is a moderator too.")
        await who.ban()
        await context.respond(f"{who.display_name} is banned.")
    ```

    [Security](security.md#who-is-asking) shows how to compare the roles of the two.

## A check of your own

A check is an `async def` that gets the context. To refuse someone, it raises [`errors.CheckFailedError`][phobos.errors.CheckFailedError] with a sentence for them. If it raises nothing, the person may go on:

```python
OWNER_ID = 1100000000000000000  # Your own user ID.


async def owner_only(context: interactions.Context) -> None:
    if context.user.id != OWNER_ID:
        raise errors.CheckFailedError("Only my owner may do that.")


@app.command(checks=[owner_only])
async def secrets(context: interactions.Context) -> None:
    """Show what only the owner may see."""
    await context.respond("Here they are.", private=True)
```

Do not write `return False`. Phobos does not look at what a check returns, so everybody would get through.

If a check needs a setting, write a function that makes the check:

```python
def needs_role(role_id: int) -> hooks.Check:
    async def check(context: interactions.Context) -> None:
        if context.member is None or role_id not in context.member.roles:
            raise errors.CheckFailedError("You do not have the right role.")

    return check


PILOT_ID = 1100000000000000000  # The ID of a role of yours.


@app.command(checks=[needs_role(PILOT_ID)])
async def launch(context: interactions.Context) -> None:
    """Start the rocket."""
    await context.respond("Three, two, one!")
```

One more check is ready for you: [`hooks.guild_only`][phobos.hooks.guild_only] refuses direct messages. Guild is the word for a server in Discord's code. Write it without brackets: `checks=[hooks.guild_only]`.

## Not too often

[`hooks.Cooldown`][phobos.hooks.Cooldown] lets people wait. This command works twice in ten minutes for each person:

```python
@app.command(checks=[hooks.Cooldown(2, seconds=600)])
async def fortune(context: interactions.Context) -> None:
    """Open a fortune cookie."""
    await context.respond("Today is a good day.")
```

The third time, the person reads `Try again in 583 seconds.`

With `by`, you choose who counts together:

| You write | It counts for |
| --- | --- |
| nothing, or `by=hooks.by_user` | each person, in all servers together |
| `by=hooks.by_server` | each server |
| `by=hooks.by_channel` | each channel |
| `by=hooks.everyone` | all people together |

You can also write a function of your own. It is a normal `def`. Everybody for whom it returns the same thing counts together:

```python
def by_member(context: interactions.Context) -> Hashable:
    return context.guild_id, context.user.id


@app.command(checks=[hooks.Cooldown(1, seconds=30, by=by_member)])
async def search(context: interactions.Context, text: str) -> None:
    """Search for something."""
    await context.respond(f"I found nothing about {text}.")
```

Three things to know:

- **Put it last.** Then a person whom another check refuses does not use up a try.
- **One object counts together.** If you put the same `Cooldown` object into two commands, a use of one counts for the other too. If you write `hooks.Cooldown(...)` twice, each one counts alone.
- **It lives in memory.** After a restart, everybody can start again. For "once a day", write the time into a database.

## Not twice at the same time

[`hooks.Limit`][phobos.hooks.Limit] is for slow commands. While one runs, the same person cannot start it again, and reads `This is still running. Please wait.`:

```python
@app.command(hooks=[hooks.Limit(1)])
async def backup(context: interactions.Context) -> None:
    """Save everything."""
    await asyncio.sleep(20)  # Your slow work.
    await context.respond("Everything is safe.")
```

It has the same `by` as a cooldown. `hooks.Limit(1, by=hooks.everyone)` allows one run in the whole bot.

`Limit` stands in `hooks` and not in `checks`, because it also has to know when the command ends. That is what hooks are for.

## Do something before and after

A hook is code around a command. Everything before `yield` runs before the command, and everything after it runs when the command is done:

```python
from collections.abc import AsyncGenerator


@hooks.hook
async def measure(context: interactions.Context) -> AsyncGenerator[None]:
    start = time.monotonic()
    try:
        yield
    finally:
        print(f"It took {time.monotonic() - start:.1f} seconds.")


@app.command(hooks=[measure])
async def think(context: interactions.Context) -> None:
    """Think about it."""
    await context.respond("I have an idea.")
```

With `try` and `finally`, the second part also runs after an error. A hook can see the error with `except`, but the error goes on afterwards. To answer people after an error, use [`handles_errors`](errors-and-logging.md#handle-an-error-yourself).

A hook can refuse someone too: raise `errors.CheckFailedError` before the `yield`. But hooks do not run while somebody still types and sees [suggestions](commands.md#suggest-while-someone-types). So if a rule says who may use a command, write it as a check. Checks also run before suggestions.

## For many commands at once

You do not have to write the same check above every command. These places all take `checks` and `hooks`:

| Place | It counts for |
| --- | --- |
| `bot.Bot(token, checks=[...])` | everything in the bot |
| `plugins.Plugin("name", checks=[...])` | everything in one [plugin](plugins.md) |
| `commands.Group("name", "...", checks=[...])` | all commands of a group |
| `@app.command(checks=[...])`, or `checks = (...)` in a class | one command |
| `@app.button(..., checks=[...])`, `@app.form(..., checks=[...])` | one button or form |

```python
admin = commands.Group(
    "admin", "Look after the server", checks=[hooks.Needs(P.MANAGE_GUILD)]
)


@admin.command()
async def rename(context: interactions.Context, name: str) -> None:
    """Give the server another name."""
    guild = await context.fetch_guild()
    await guild.edit(name=name)
    await context.respond("Done.")


app.add(admin)
```

A group or a plugin can be a class as well. Then `checks = (...)` and `hooks = (...)` in the class work as in a command. Only a class of `bot.Bot` has to pass them on, with `super().__init__(token, checks=[...])`. If they stand in the class, the bot does not start and says so.

This happens at each use, from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/around-command.svg"
</figure>

If one check refuses, the others do not run any more.

A check that guards a command does not guard the buttons in its answer. Other people can click on them. So a button that does something important needs its own check.

Checks and hooks are not for events. A function with `@app.listen()` has no context, and it has to look by itself.

## Look at permissions in your code

Sometimes a command works for everyone, but moderators can do more. Ask for the permissions, and look with `allows`:

```python
@app.command()
async def notes(context: interactions.Context) -> None:
    """Show the notes of this server."""
    allowed = await context.fetch_permissions()
    if allowed.allows(P.MANAGE_MESSAGES):
        await context.respond("All notes, also the hidden ones.")
    else:
        await context.respond("The notes for everybody.")
```

Always use `allows`, and not `&` or `in`. It also knows that administrators may do everything.

What you want to know decides whom you ask:

| Question | Code |
| --- | --- |
| What may this person do here? | `await context.fetch_permissions()` |
| What may a member do in the whole server? | `await member.fetch_permissions()` |
| What may a member do in another channel? | `await member.fetch_channel_permissions(channel_id)` |
| The same, if you have only the ID of the person | `await app.rest.fetch_permissions(channel_id, user_id)` |

### What the bot may do

The bot needs permissions too. If one is missing, Discord refuses the call, and your code gets an [`errors.ForbiddenError`][phobos.errors.ForbiddenError]. You can catch it:

```python
@app.command(checks=[hooks.Needs(P.MANAGE_NICKNAMES)])
async def nick(
    context: interactions.Context, who: models.Member, name: str
) -> None:
    """Give a member another name."""
    try:
        await who.edit(nick=name)
    except errors.ForbiddenError:
        await context.respond("I may not do that.", private=True)
        return
    await context.respond(f"Hello, {name}!")
```

If you want to know it before you try, look at what Discord sends with a slash command:

```python
@app.command()
async def cleanup(context: interactions.Context) -> None:
    """Delete old messages."""
    if isinstance(context, interactions.InteractionContext):
        mine = context.event.app_permissions
        if not mine.allows(P.MANAGE_MESSAGES):
            await context.respond("I need the permission Manage Messages.")
            return
    await context.respond("It is clean.")
```

Everywhere else, ask for it with the ID of the bot: `await app.rest.fetch_permissions(channel_id, app.me.id)`.

A permission is not always enough. The highest role of the bot also has to be above that of the member. [Here](../how-it-works/ids-and-permissions.md#when-the-order-of-the-roles-counts) is how that works.

## Hide a command in Discord

A check answers after somebody has used the command. Discord can also hide a command from people who may not use it. [Commands](commands.md#who-may-use-it) shows how. Use the check as well, because the owner of a server can change what Discord hides.

## Test it

A `FakeContext` is a person with the permissions that you give it:

```python
async def test_only_moderators_can_search_the_admin_room() -> None:
    moderator = testing.FakeContext(allowed=P.MANAGE_NICKNAMES)
    ada = moderator.rest.connect(member)

    refused = await testing.run(nick, who=ada, name="Bee")
    allowed = await testing.run(nick, moderator, who=ada, name="Bee")

    assert refused[0].content == (
        "You need these permissions: Manage Nicknames."
    )
    assert allowed[0].content == "Hello, Bee!"
```

To test a cooldown, use one `FakeContext` for several calls. Each new one is another person.

## What goes wrong

### Everybody can use the command, although the check says no

The check returns `False`. It has to raise `errors.CheckFailedError("...")` instead.

### `You need these permissions: ...`, but the person has them

- Does the person have the permission in this channel? An exception of the channel can take it away.
- Is it a direct message? There, the text is `This only works in a server.`

### `kick: owner_only cannot be a check. A check is an async def that takes the context, or an object such as Cooldown(2, seconds=60). A hook belongs into hooks.`

The thing in `checks` is no check. Most of the time, the `async` in front of `def` is missing.

### `kick: checks must be a list. Put [ ] around it.`

Write `checks=[owner_only]`, also for one check. In a class, `checks = (owner_only,)` works too. Do not forget the comma there.

### `kick: owner_only cannot be a check, because it asks for 'database', but Phobos passes in only context.`

A check gets only the context. [Shared values](shared-values.md) work in commands, but not in checks and hooks. Make the check with a function that already has the database, as `needs_role` above does it with the role.

### `kick: Limit cannot be a check.`

`Limit` belongs into `hooks`, and `Cooldown` into `checks`.

### `kick: measure cannot be a hook. A hook has @hooks.hook above it, or it is an object such as Limit(1). A check belongs into checks.`

Write `@hooks.hook` above the function.

### `measure cannot be a hook. Write it with async def, and with one yield in the middle.`

A hook needs a `yield`. That is the place where the command runs.

### `Needs(...) wants at least one permission, such as permissions.Permissions.BAN_MEMBERS.`

You have written `hooks.Needs(...)` with an empty value. If you have calculated it, look at the result.

--8<-- "help.md"

## Next

- [IDs and permissions](../how-it-works/ids-and-permissions.md) explains how roles and channels add up.
- [Errors and logging](errors-and-logging.md) shows what people see after an error.
- [Security](security.md) has a list to go through before your bot goes to other servers.
