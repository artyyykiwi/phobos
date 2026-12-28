# Permissions and checks

A check runs before a command and can say no. For example, only moderators may use it, or nobody may use it twice in a minute. Checks work for [commands](commands.md), and also for [buttons, menus and forms](components.md).

## Ask for a permission

Write `needs`, and only people with this permission can use the command:

=== "Function"

    ```python title="bot.py"
    from phobos import bot
    from phobos import models
    from phobos import permissions

    app = bot.Bot()
    P = permissions.Permissions


    @app.command(needs=P.KICK_MEMBERS)
    async def kick(context: bot.Context, who: models.Member) -> None:
        """Remove a member from the server."""
        await context.check_rank(who)
        await who.kick(reason=f"{context.user.username} wanted it")
        await context.respond(f"{who.display_name} is gone.")


    app.run()
    ```

=== "Class"

    ```python title="bot.py"
    from typing import override

    from phobos import bot
    from phobos import commands
    from phobos import permissions

    app = bot.Bot()
    P = permissions.Permissions


    class Kick(commands.Command):
        name = "kick"
        description = "Remove a member from the server"
        needs = P.KICK_MEMBERS
        who = commands.member("Who has to go")

        @override
        async def run(self, context: bot.Context) -> None:
            await context.check_rank(self.who)
            await self.who.kick(reason=f"{context.user.username} wanted it")
            await context.respond(f"{self.who.display_name} is gone.")


    app.add(Kick())

    app.run()
    ```

Discord hides the command from everybody else, and Phobos checks each use again:

| Who | Sees `/kick` | Can use it |
| --- | --- | --- |
| people with Kick Members, and administrators | yes | yes |
| all others | no | no |
| all others, after the owner has shown it to them under **Server Settings**, **Integrations** | yes | no |
| everybody, in a direct message | no | no |

Whoever gets to the command anyway reads this, and `kick` does not run:

```text
You need these permissions: Kick Members.
```

- If people need several permissions, join them with `|`: `needs=P.KICK_MEMBERS | P.BAN_MEMBERS`.
- It is about the channel where the person uses the command. Discord adds up the roles and the exceptions of the channel. [IDs and permissions](../how-it-works/ids-and-permissions.md#who-may-do-what) shows how.
- If the command does something in another channel, look at that one too. [Security](security.md#other-channels) shows it.
- Buttons, menus and forms have `needs` as well. Everybody still sees them, so there it is only a check.
- In a [plugin](plugins.md), `needs` means something else: the names of other plugins.

The reference has [all permissions][phobos.permissions.Permissions]. A few have another name in Discord's app: `MANAGE_GUILD` is Manage Server there, and `MODERATE_MEMBERS` is Timeout Members.

## Who stands above whom

Discord looks only at the roles of the bot, and not at those of the person behind the command. A moderator could use `/kick` on another moderator whose role is above their own. That is why [`check_rank`][phobos.interactions.Context.check_rank] is in the command. Somebody with the same rank or a lower one reads this, and nothing after it runs:

```text
You can only do this to somebody who stands below you.
```

It takes a role too, for a command that gives or changes roles. The owner of the server stands above everybody, and nobody stands above themselves.

In other code, ask the server: `guild.outranks(first, second)` is true or false, `guild.find_roles(member)` returns the roles of a member, the highest first, and `guild.find_permissions(member)` returns what they may do in the server.

## Ready checks

A permission is not always what you want to look at. All other checks stand in the list `checks`:

| You write | It refuses |
| --- | --- |
| [`hooks.HasRole(PILOT_ID, CAPTAIN_ID)`][phobos.hooks.HasRole] | people who have none of these roles |
| [`hooks.OnlyFor(YOUR_ID)`][phobos.hooks.OnlyFor] | everybody except these people |
| [`hooks.BotNeeds(...)`][phobos.hooks.BotNeeds] | everybody, while [the bot itself](#what-the-bot-may-do) lacks one of these permissions |
| [`hooks.Cooldown(...)`][phobos.hooks.Cooldown] | people who come [too often](#not-too-often) |
| [`hooks.guild_only`][phobos.hooks.guild_only] | direct messages, for a button or a form. Write it without brackets. A command has the setting `guild_only=True` |
| [`hooks.Needs(...)`][phobos.hooks.Needs] | the same people as `needs=`, but Discord does not hide the command |

```python
PILOT_ID = 1100000000000000000  # The ID of a role of yours.


@app.command(checks=[hooks.HasRole(PILOT_ID)])
async def launch(context: bot.Context) -> None:
    """Start the rocket."""
    await context.respond("Three, two, one!")
```

## A check of your own

A check is an `async def` that gets the context. To refuse someone, it raises [`errors.CheckFailedError`][phobos.errors.CheckFailedError] with a sentence for them:

```python
async def not_too_new(context: bot.Context) -> None:
    now = datetime.datetime.now(datetime.UTC)
    if now - context.user.created_at < datetime.timedelta(days=30):
        raise errors.CheckFailedError("Your account is too new for this.")


@app.command(checks=[not_too_new])
async def join(context: bot.Context) -> None:
    """Join the lottery."""
    await context.respond("You are in.")
```

It can also `return False`. Then the person reads only "You may not use this.":

```python
async def is_pilot(context: bot.Context) -> bool:
    return context.member is not None and context.member.has_role(PILOT_ID)
```

!!! warning "`None` lets people in"

    A check without `return` gives `None`, and that means yes. So `return context.member and context.member.has_role(PILOT_ID)` is a trap: in a direct message, `context.member` is `None`, and everybody gets in. Write `is not None`, as above. With `-> bool`, a [type checker](typing.md) finds this mistake. If you `raise`, it cannot happen.

If a check needs a setting, write a function that makes the check:

```python
def older_than(days: int) -> hooks.Check:
    async def check(context: bot.Context) -> None:
        now = datetime.datetime.now(datetime.UTC)
        if now - context.user.created_at < datetime.timedelta(days=days):
            raise errors.CheckFailedError("Your account is too new for this.")

    return check


@app.command(checks=[older_than(7)])
async def comment(context: bot.Context, text: str) -> None:
    """Say what you think."""
    await context.respond("Thank you.")
```

## Not too often

[`hooks.Cooldown`][phobos.hooks.Cooldown] lets people wait. This command works twice in ten minutes for each person:

```python
@app.command(checks=[hooks.Cooldown(2, seconds=600)])
async def fortune(context: bot.Context) -> None:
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
def by_member(context: bot.Context) -> Hashable:
    return context.guild_id, context.user.id


@app.command(checks=[hooks.Cooldown(1, seconds=30, by=by_member)])
async def search(context: bot.Context, text: str) -> None:
    """Search for something."""
    await context.respond("I found nothing.")
```

Three things to know:

- **Put it last.** Then a person whom another check refuses does not use up a try. `needs` always comes before all checks.
- **One object counts together.** If you put the same `Cooldown` object into two commands, a use of one counts for the other too. If you write `hooks.Cooldown(...)` twice, each one counts alone.
- **It lives in memory.** After a restart, everybody can start again. For "once a day", write the time into a database.

## Not twice at the same time

[`hooks.Limit`][phobos.hooks.Limit] is for slow commands. While one runs, the same person cannot start it again, and reads `This is still running. Please wait.`:

```python
@app.command(hooks=[hooks.Limit(1)])
async def backup(context: bot.Context) -> None:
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
async def measure(context: bot.Context) -> AsyncGenerator[None]:
    start = time.monotonic()
    try:
        yield
    finally:
        print(f"It took {time.monotonic() - start:.1f} seconds.")


@app.command(hooks=[measure])
async def think(context: bot.Context) -> None:
    """Think about it."""
    await context.respond("I have an idea.")
```

With `try` and `finally`, the second part also runs after an error. A hook can see the error with `except`, but the error goes on afterwards. To answer people after an error, use [`handles_errors`](errors-and-logging.md#handle-an-error-yourself).

A hook can refuse someone too: raise `errors.CheckFailedError` before the `yield`. But hooks do not run while somebody still types and sees [suggestions](commands.md#suggest-while-someone-types). So if a rule says who may use a command, write it as a check. Checks also run before suggestions.

## For many commands at once

You do not have to write the same rule above every command. A group takes it once:

```python
mod = app.group("mod", "For moderators", needs=P.MODERATE_MEMBERS)


@mod.command()
async def mute(
    context: bot.Context,
    who: models.Member,
    time: Annotated[
        datetime.timedelta,
        commands.duration(
            "Such as 10m", max_value=datetime.timedelta(days=28)
        ),
    ],
) -> None:
    """Let a member be quiet for a while."""
    await context.check_rank(who)
    await who.timeout(time)
    await context.respond(f"{who.display_name} is quiet for {time}.")
```

Discord hides a group only as a whole. So if one command in it has a `needs` of its own, people see this command, and the check refuses them.

| Place | It counts for |
| --- | --- |
| `bot.Bot(checks=[...])` | everything in the bot |
| `plugins.Plugin("name", checks=[...])` | everything in one [plugin](plugins.md) |
| `app.group("name", "...", needs=..., checks=[...])` | all commands of a group |
| `@app.command(needs=..., checks=[...])` | one command |
| `@app.button(..., needs=..., checks=[...])`, also `@app.menu` and `@app.form` | one button, menu or form |

All of them take `hooks` too. In a class of a command, a button, a group or a plugin, write `checks = (...)` into the class. Only a class of `bot.Bot` has to pass them on, with `super().__init__(checks=[...])`. If they stand in the class, the bot does not start and says so.

This happens at each use, from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/around-command.svg"
</figure>

If one check refuses, the others do not run any more.

A check that guards a command does not guard the buttons in its answer. Other people can click on them. So give the button to one person with [`only_for`](components.md#who-may-click), or give it a `needs` of its own.

Checks and hooks are not for events. A function with `@app.listen()` has no context, and it has to look by itself.

## Look at permissions in your code

Sometimes a command works for everyone, but moderators can do more. Ask for the permissions, and look with `allows`:

```python
@app.command()
async def notes(context: bot.Context) -> None:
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

The bot needs permissions too. If one is missing, Discord refuses the call, and your code gets an [`errors.ForbiddenError`][phobos.errors.ForbiddenError]. If you do nothing about it, the log has the whole error, and the person reads this:

```text
I am not allowed to do this. I need a permission or a higher role.
```

If people should know it before anything happens, use [`hooks.BotNeeds`][phobos.hooks.BotNeeds]. Then the command does not begin, and the person reads what is missing, such as `I need these permissions: Manage Nicknames.`:

```python
@app.command(
    needs=P.MANAGE_NICKNAMES, checks=[hooks.BotNeeds(P.MANAGE_NICKNAMES)]
)
async def nick(context: bot.Context, who: models.Member, name: str) -> None:
    """Give a member another name."""
    await context.check_rank(who)
    await who.edit(nick=name)
    await context.respond(f"Hello, {name}!")
```

To look at it in your code, write `await context.fetch_own_permissions()`. For another channel, ask with the ID of the bot: `await app.rest.fetch_permissions(channel_id, app.me.id)`.

A permission is not always enough. The highest role of the bot also has to be above that of the member. [Here](../how-it-works/ids-and-permissions.md#when-the-order-of-the-roles-counts) is how that works.

## Close a channel

A channel can have exceptions for a role, a person or everybody. [`change_permissions`][phobos.models.Channel.change_permissions] changes one, and the server stands for everybody:

```python
@app.command(needs=P.MANAGE_ROLES)
async def lock(context: bot.Context) -> None:
    """Let nobody write here."""
    guild = await context.fetch_guild()
    channel = await context.fetch_channel()
    await channel.change_permissions(guild, deny=P.SEND_MESSAGES)
    await context.respond("This channel is closed.")
```

With `clear=P.SEND_MESSAGES`, it is open again, and the roles decide as before. Everything that you do not name stays as it was. So a private channel stays private. `set_permissions` replaces the whole exception, and that can open a private channel to everybody.

## Test it

A `FakeContext` is a person with the permissions and roles that you give it. With `bot_allowed`, you say what the bot may do:

```python
async def test_only_moderators_give_names() -> None:
    boss = models.Role(id=models.Snowflake(7), position=3)
    ada = testing.FakeContext(allowed=P.MANAGE_NICKNAMES, roles=[boss])
    weak = testing.FakeContext(
        allowed=P.MANAGE_NICKNAMES, bot_allowed=permissions.Permissions(0)
    )

    done = await testing.run(nick, ada, who=member, name="Bee")
    refused = await testing.run(nick, who=member, name="Bee")
    lacking = await testing.run(nick, weak, who=member, name="Bee")

    assert done[0].content == "Hello, Bee!"
    assert refused[0].content == (
        "You need these permissions: Manage Nicknames."
    )
    assert lacking[0].content == "I need these permissions: Manage Nicknames."
```

To test a cooldown, use one `FakeContext` for several calls. Each new one is another person.

## What goes wrong

### Everybody can use the command, although the check says no

The check returns `None` on one way through it. [The box above](#a-check-of-your-own) shows how this happens.

### `The check is_pilot returned a false value, so it refused somebody.`

This is no error, and the log says it only once for each check. To tell people why, let the check raise `errors.CheckFailedError(...)`.

### `The check is_pilot refused somebody, because it did not wait for its answer. ...`

The check calls another `async def` and returns it without `await`. So nobody knows the answer, and everybody is refused. Write `return await has_license(context)`. If the text says that the check did not call something, brackets are missing.

### `You need the role: ...`, but the person is an administrator

`hooks.HasRole` looks only at the roles. For "administrators too", take `needs` with a permission.

### `You need these permissions: ...`, but the person has them

- Does the person have the permission in this channel? An exception of the channel can take it away.
- Is it a direct message? There, the text is `This only works in a server.`

### `kick: owner_only cannot be a check. A check is an async def that takes the context, or an object such as Cooldown(2, seconds=60). A hook belongs into hooks.`

The thing in `checks` is no check. Most of the time, the `async` in front of `def` is missing. `Limit` belongs into `hooks`.

### `Kick: Phobos does not read 'cooldown', so it guards nothing. ...`

A check in a class works only in the list `checks`. A permission works only in `needs`. If the attribute is for your own code, begin its name with an underscore. A method of the class that reads it, as in `self.cooldown`, is enough too.

### `kick: checks must be a list. Put [ ] around it.`

Write `checks=[owner_only]`, also for one check. In a class, `checks = (owner_only,)` works too. Do not forget the comma there.

### `kick: owner_only cannot be a check, because it asks for 'database', but Phobos passes in only context.`

A check gets only the context. [Shared values](shared-values.md) work in commands, but not in checks and hooks. Make the check with a function that already has the database, as `older_than` above does it with the days.

### `kick: measure cannot be a hook. A hook has @hooks.hook above it, or it is an object such as Limit(1). A check belongs into checks.`

Write `@hooks.hook` above the function. It also needs a `yield`, because that is the place where the command runs.

### `kick: needs must be a permission, such as needs=permissions.Permissions.BAN_MEMBERS. Join several with |.`

Several permissions are no list. Write `needs=P.KICK_MEMBERS | P.BAN_MEMBERS`. It is the same for `hooks.BotNeeds`.

### `HasRole(...) wants one ID or more, as numbers and without a list`

Write `hooks.HasRole(PILOT_ID, CAPTAIN_ID)`, without `[ ]`. An ID is a number and has no quotes. It is the same for `hooks.OnlyFor`.

--8<-- "help.md"

## Next

- [Moderation](moderation.md) builds a plugin that can warn, kick and ban people.
- [IDs and permissions](../how-it-works/ids-and-permissions.md) explains how roles and channels add up.
- [Errors and logging](errors-and-logging.md) shows what people see after an error.
- [Security](security.md) has a list to go through before your bot goes to other servers.
