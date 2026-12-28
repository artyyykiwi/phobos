# Models

A server, a role, a person, a message: for everything in Discord, Phobos has an object. In code, such an object is called a model. You can read it, and most of them can also do something.

## Objects that act

This bot has a command `/found`. It makes a role and a channel for a new team:

```python title="bot.py"
from phobos import bot
from phobos import permissions

app = bot.Bot()


@app.command(needs=permissions.Permissions.MANAGE_GUILD)
async def found(context: bot.Context, name: str) -> None:
    """Found a new team."""
    guild = await context.fetch_guild()
    role = await guild.create_role(name=name, reason="A new team")
    channel = await guild.create_channel(name=name)
    await channel.send(f"This is the home of {role}.")
    await context.respond(f"Go to {channel}!")


app.run()
```

Guild is Discord's word for a server. `context.fetch_guild()` gets the server where the command was used. The server makes a role and a channel, and the channel sends a message. Each step is a method of the object that you already have. In a text, a role or a channel becomes a name to click on.

[`needs=`](permissions-and-checks.md) keeps the command for people who may manage the server. The bot itself needs Manage Roles and Manage Channels.

In the same way, you change and remove things:

```python
await member.add_role(role)
await member.timeout(datetime.timedelta(minutes=10), reason="Spam")
await member.send("Please be nice.")

await message.pin()
await message.react("\N{ROCKET}")
await message.delete()

await role.edit(name="Crew")
await channel.edit(topic="All about Mars")
await channel.delete()
```

Every one of these methods asks Discord something over the internet. So it needs `await`, and it can fail, for example because the bot has no permission. Its page in the reference names the permission. The text in `reason=` goes into the audit log of the server, where its admins can read who did what and why.

A name with `fetch` only asks and changes nothing. What has no brackets, such as `role.name` or `user.mention`, is already there and costs no time.

What can an object do? Write its name and a dot in your editor, and look at the list. The reference has the same list, for example for [`Guild`][phobos.models.Guild], [`Member`][phobos.models.Member], [`Channel`][phobos.models.Channel], [`Message`][phobos.models.Message] and [`Role`][phobos.models.Role].

## Where the objects come from

| You are in | You have |
| --- | --- |
| a command or a click | `context.user` and `context.member`. The server comes with `await context.fetch_guild()`. |
| an event | the event itself. A `MessageCreate` is a message, so `await event.reply("Hi")` works. |
| anywhere else | an ID. `await app.rest.get_channel(channel_id)` gets the object. |
| a bot with a [cache](cache.md) | what the cache remembers, without a question to Discord |

An event brings only what Discord sends with it. Often this is an ID, such as `event.guild_id`, and not the whole server. That is why there is `fetch_guild`: it asks for the rest. In a direct message there is no server. Then `context.fetch_guild()` stops the command, and the person reads "This only works in a server."

If you have only an ID, you do not always need the object. [REST calls](rest.md) shows how to act with the ID alone.

### Find something by its name

Discord finds things only by their ID. For everything else, there is [`models.find`][phobos.models.find]. It looks through a list, and returns the first one that fits, or `None`:

```python
guild = await context.fetch_guild()
crew = models.find(guild.roles, name="Crew")
if crew is None:
    crew = await guild.create_role(name="Crew")
```

You can name several fields, and all of them have to fit: `models.find(channels, name="news", parent_id=None)`. A wrong name of a field is an error, and not only an empty result. So is a value that can never fit, such as a text for an ID. Two things can have the same name, so prefer IDs where you have them.

### Who knows the client

An object can act because it remembers the client that brought it, and usually the server that it belongs to. All objects from a bot know their client, whether they come from a command, an event, a REST call or the cache.

Four kinds of objects do not know it:

- one that you made yourself, such as `models.Role(...)`
- one that you read from a file or a database
- one from a [`gateway.GatewayClient`](gateway-alone.md) that you did not give a `rest=`
- one that you got with [the token of a person](people.md#make-calls) or through a [webhook](webhooks.md#change-it-later)

They are fine for reading. If you want them to act, [`models.connect`][phobos.models.connect] makes a copy that can:

```python
saved = models.Role(id=models.Snowflake(role_id), name="Pilots")
role = models.connect(saved, app.rest, guild_id=guild_id)
await role.delete()
```

[How a model knows its client](../how-it-works/phobos-inside.md#how-a-model-knows-its-client) tells what happens inside.

## Objects do not change

You cannot write `role.name = "Crew"`. Every object shows one moment, and stays like that. A method that changes something gives you a new object:

```python
role = await guild.create_role(name="Pilots")
renamed = await role.edit(name="Crew")

print(role.name)  # Pilots
print(renamed.name)  # Crew
```

So nobody can change an object while your code works with it. But an object can get old, too. If you have kept one for a while, ask again with `fetch`:

```python
channel = await channel.fetch()
```

Sometimes you want a changed copy only for yourself, for example in a test. Use [`models.replace`][phobos.models.replace]. The copy can still act. The function `msgspec.structs.replace` also makes a copy, but that one has forgotten its client.

```python
renamed = models.replace(role, name="Crew")
```

### Leave out, or None

When you edit something, there is a difference between leaving a value out and writing `None`:

```python
await channel.edit(name="news")  # The topic stays as it is.
await channel.edit(topic=None)  # The topic is gone.
```

## Who may see and write

In a channel, a role or a person can have other permissions than in the rest of the server. Such an exception allows something or denies it. `clear=` takes it back:

```python
silence = permissions.Permissions.SEND_MESSAGES
await channel.change_permissions(guild, deny=silence)  # Locked.
await channel.change_permissions(guild, clear=silence)  # As before.
await channel.change_permissions(member, allow=silence)
```

The server itself stands for everyone here. All other permissions stay as they are. `channel.set_permissions` replaces the whole exception, so what you do not name there is gone.

A new channel can have its exceptions from the start. This command opens a channel that only one person and the team can see:

```python
@app.command(guild_only=True, ephemeral=True)
async def ticket(context: bot.Context) -> None:
    """Talk to the team alone."""
    guild = await context.fetch_guild()
    team = models.find(guild.roles, name="Team")
    if team is None:
        await context.respond("This server has no role with the name Team.")
        return
    see = permissions.Permissions.VIEW_CHANNEL
    channel = await guild.create_channel(
        name=f"ticket-{context.user.username}",
        permission_overwrites=[
            models.PermissionOverwrite.for_role(guild, deny=see),
            models.PermissionOverwrite.for_role(team, allow=see),
            models.PermissionOverwrite.for_member(context.user, allow=see),
            models.PermissionOverwrite.for_member(app.me, allow=see),
        ],
    )
    await channel.send(f"Hello {context.user}! What can we do for you?")
    await context.respond(f"Go to {channel}.")
```

Do not forget the bot itself, `app.me`. Otherwise it locks itself out, and cannot write into its own channel. It needs the permission Manage Channels for this, and Manage Roles for `change_permissions`. Admins of the server see every channel, whatever you write here.

## Read what is there

Discord leaves many things out, and Phobos does not hide that. A person without a second name has `global_name=None`. Your editor knows which fields can be `None`, and warns you.

Often there is a shortcut that takes care of it:

- `user.display_name` is the name that people see. `member.display_name` also knows the name in this server.
- `user.avatar_url` always gives a picture, also for people without one of their own. For another size, there is `models.with_size(user.avatar_url, 256)`.
- `f"Hello {user}"` becomes a name to click on in a message. It works for people, roles and channels, and is short for `user.mention`. For a server, it is the name.
- `event.jump_url` leads to the message of an event. Other messages do not know their server, so there you name it: `message.find_jump_url(guild_id)`.

Is the `content` of messages always empty? Discord sends it only to bots with the [intent](intents.md) for it.

Kinds of things have names: `channel.type == models.ChannelType.GUILD_VOICE`. If Discord invents a new kind tomorrow, your bot keeps running. The new kind is then called `UNKNOWN_250`, for example. So always have an `else` for what you do not know.

## IDs

Everything in Discord has an ID, and Phobos gives you a [`models.Snowflake`][phobos.models.Snowflake]. It is a normal `int` that also knows when it was made. So everything with an ID has `created_at`:

```python
print(user.id)
print(user.created_at)  # So old is the account.
```

Methods take the object or its ID, whatever you have: `member.add_role(role)` and `member.add_role(role_id)` do the same. Only when you fill a field of a model yourself, write `models.Snowflake(role_id)`.

Two objects are equal if they are the same kind of thing with the same ID. The rest can be different:

```python
if role in await guild.fetch_roles():
    print("This role still exists.")
```

Three things are equal to something of another kind too:

- A [`Member`][phobos.models.Member] is equal to every member and `User` with the same ID, so `who == context.user` asks if this is the same person. The roles, the name and even the server can be different. To see what has changed, compare the parts: `old.roles != new.roles`. And what counts for one server only, such as a number of warnings, belongs under `(guild_id, user.id)` in a `dict`, not under the member.
- A role is equal to its ID, so `role in member.roles` works.
- An emoji of Unicode is equal to its text: `event.emoji == "👍"`. One that somebody uploaded is equal only to an emoji with the same ID.

## Long lists

A server can have thousands of members and a channel millions of messages. Discord hands them out in portions, and Phobos asks for the next portion when you need it. So these methods want `async for`:

```python
async for old in channel.history(most=200):
    if old.author.bot:
        print(old.id.created_at)
```

`most=` is the largest number that you want. Without it, you get everything, and that can take long. `history` starts with the newest message and goes back. With `before=`, it starts at an older one. With `after=`, it goes the other way, from there to the newest.

`guild.fetch_members()` reads all members of a server. For this, Discord wants the [intent](intents.md) for members.

To clean up a channel, you need no loop:

```python
@app.command(needs=permissions.Permissions.MANAGE_MESSAGES, ephemeral=True)
async def clean(context: bot.Context, who: models.User) -> None:
    """Delete what somebody has written lately."""
    where = await context.fetch_channel()
    gone = await where.purge(100, check=lambda message: message.author == who)
    await context.respond(f"{len(gone)} messages are gone.")
```

`purge` looks at the newest 100 messages, and deletes those for which `check` is true. Without `check`, it deletes all of them. Nobody can bring them back. Pinned messages always stay, and so does everything that is older than two weeks. `check` is a normal function, without `async`.

## Files

A file in a message is an [`Attachment`][phobos.models.Attachment]. `read` loads it into the memory, and `save` writes it to the disk:

```python
for file in message.attachments:
    if file.size < 1_000_000:
        data = await file.read()
        print(len(data), "bytes")
        await file.save(f"uploads/{file.id}")
```

The folder has to exist. Never use `file.filename` as the name on your disk. Somebody else has chosen it, and it can lead to another folder.

More than 25 MiB raise a `PayloadTooLargeError`. For larger files, say it: `file.read(most=100_000_000)`.

An emoji has `read` too. So your bot can copy one into another server:

```python
async def copy_emoji(emoji: models.Emoji, guild: models.Guild) -> None:
    picture = await emoji.read()
    await guild.create_emoji(name=emoji.name or "copy", image=picture)
```

For this, the bot needs the permission Create Expressions.

## Put an object into a file

[`models.encode`][phobos.models.encode] turns an object into JSON, and [`models.decode`][phobos.models.decode] makes an object of it again:

```python
raw = models.encode(role)
again = models.decode(raw, models.Role, client=rest, guild_id=guild_id)
```

Without `client=`, you can only read `again`. For most programs, the ID alone is the better thing to save, because the rest gets old.

You can make models of your own with [`models.Model`][phobos.models.Model]. The state of [a button](components.md#a-button-that-remembers) is one.

## What goes wrong

### `This Role has no client, so Role.delete() cannot work.`

You made this object yourself or read it from a file, or `msgspec.structs.replace` copied it. Use `models.connect` or `models.replace`.

### `This Role does not know its server, so Role.delete() cannot work.`

A role has no field for its server. Say it: `models.connect(role, rest, guild_id=guild_id)`.

### `This Message does not know its server, so Message.fetch_guild() cannot work.`

Discord does not say in the answer to a REST call where a message stands. An event does say it. In a command, use `context.fetch_guild()`.

### `AttributeError: immutable type: 'Role'`

You tried to change an object. To change it in Discord, call `await role.edit(...)`. To have another copy, use `models.replace`.

### `403, code 50013. Missing Permissions`

The bot may not do this. For roles and members, there is a second rule: the highest role of the bot must stand above them in the list of roles. [Permissions and checks](permissions-and-checks.md) has more.

### `404, code 10011. Unknown Role`

The object is old, and somebody has deleted the real one. If this is fine for you, catch [`errors.NotFoundError`][phobos.errors.NotFoundError].

--8<-- "help.md"

## Next

- [REST calls](rest.md): act with an ID alone, and calls that no object has
- [Cache](cache.md): remember servers and members, and ask less often
- [IDs and permissions](../how-it-works/ids-and-permissions.md): what is inside an ID
