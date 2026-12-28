# REST calls

Everything that a bot does in Discord is a REST call: a message, a new role, a ban. Your program asks one question, and Discord gives one answer. [Objects that act](models.md) make most of these calls for you. This guide is for the rest: when you have only an ID, when you need something rare, or when you do not want a whole bot.

## Act with an ID

`app.rest` is the client for these calls. This sends a message into a channel that you know only by its ID:

```python
await app.rest.send_message(channel_id, "Hello!")
```

It also takes [embeds, files and buttons](layouts.md) by their names, or a whole `layouts.Message`. With `reply_to=`, it answers the message with this ID. `send` is a shorter name for the same call.

This sends a message to a person:

```python
direct = await app.rest.open_direct_message(user_id)
await direct.send("Hello!")
```

[How to find an ID](../how-it-works/ids-and-permissions.md#try-it-with-your-own-id) stands on another page. Is it in a file or in a setting? Then it is a text, and you need `int(...)` around it.

An object and an ID lead to the same call. Take the object if you have it, and the ID if you do not:

| With the object | With the ID |
| --- | --- |
| `await channel.send("Hi")` | `await rest.send(channel_id, "Hi")` |
| `await guild.create_role(name="Crew")` | `await rest.create_guild_role(guild_id, name="Crew")` |
| `await message.react("\N{ROCKET}")` | `await rest.react(channel_id, message_id, "\N{ROCKET}")` |
| `await member.add_role(role)` | `await rest.add_guild_member_role(guild_id, user_id, role_id)` |

An ID saves a call. You do not have to fetch a channel first, only to send something into it.

## Without a bot

[`restful.RESTClient`][phobos.restful.RESTClient] also works alone. This program posts one message and ends:

```python title="good_morning.py"
import asyncio
import os

from phobos import restful

CHANNEL_ID = 2


async def main() -> None:
    """Posts one message."""
    token = os.environ["DISCORD_TOKEN"]
    async with restful.RESTClient(token) as rest:
        await rest.send_message(CHANNEL_ID, "Good morning!")


asyncio.run(main())
```

It never connects to the gateway, so the bot does not go online for it. This is good for a script that runs once a day, or for a website that wants to say something in Discord. If it only posts into one channel, you do not even need a bot. Take [a webhook](webhooks.md).

`async with` opens the connection and closes it at the end. In a bot, `app` does that for you. So `app.rest` works from the moment when the bot starts: in commands, events, timers and in the function that you give to `app.run`.

## Find the right call

There are more than 200 calls, one for everything that Discord offers to a bot. [The reference][phobos.restful.RESTClient] has them in groups. You can guess most names:

- A call has the name from [Discord's own documentation](https://docs.discord.com/developers/reference). "Create Guild Role" is `create_guild_role`. Guild is Discord's word for a server.
- The things that every bot does have short names: `send`, `edit_message`, `delete_message`, `react`, `start_thread`, `history`.
- A name without a verb is a long list, such as `guild_members`, `guild_bans` or `reactions`.

A long list comes in portions, and Phobos gets the next one when you need it. So it wants `async for`:

```python
async for banned in rest.guild_bans(guild_id, most=100):
    print(banned.user.display_name, banned.reason)
```

`most=` says when to stop. `list_guild_members` and `get_guild_bans` do the same by hand: one call, one portion.

## Leave out, or None

When you change something, a value that you leave out stays as it is. `None` removes it:

```python
await rest.modify_channel(channel_id, name="news")
await rest.modify_channel(channel_id, topic=None)
```

What if your code finds out only while it runs? For this there is a third value, `msgspec.UNSET`. It means "I did not say anything". The type for such a variable is [`restful.Maybe`][phobos.restful.Maybe]:

```python
import msgspec


async def rename(member_id: int, *, new: str, is_rude: bool) -> None:
    """Gives a name, and leaves the text away if it is rude."""
    nick: restful.Maybe[str | None] = msgspec.UNSET
    if not is_rude:
        nick = new
    await rest.modify_guild_member(guild_id, member_id, nick=nick)
```

Many calls also have `reason=`. This text stands in the audit log of the server, beside the name of your bot.

## When Discord says no

A call that fails raises an error. Each kind has a class, so you can catch the one that you expect:

```python
async def welcome(user_id: int) -> None:
    """Writes to a person, if they accept messages."""
    direct = await rest.open_direct_message(user_id)
    try:
        await direct.send("Welcome!")
    except errors.ForbiddenError:
        print("They do not want messages from bots.")
```

Catch only what you can handle. All the other errors should reach the log, or you will never hear of them.

| Error | What it means |
| --- | --- |
| [`ForbiddenError`][phobos.errors.ForbiddenError] | The bot may not do this. |
| [`NotFoundError`][phobos.errors.NotFoundError] | It does not exist, or not any more. |
| [`HTTPError`][phobos.errors.HTTPError] | Anything else that Discord refuses. The two above are special kinds of it. |
| [`UnreachableError`][phobos.errors.UnreachableError] | There was no answer. Nobody knows if Discord did the work. |

An `HTTPError` has a `status`, a `text` and Discord's own `code`. The code is the most exact one: 10008 is a message that does not exist, and 50013 is a missing permission.

## What Phobos does for you

You need no `sleep` between your calls. Discord allows only a certain number of them, and Phobos counts. If there are too many, the next one waits until it is allowed. It also tries again when the network breaks, but only if nothing can happen twice. [REST calls and their limits](../how-it-works/rest.md) shows all of it, step by step.

To see every call of your bot in the terminal, use [`logs="DEBUG"`](errors-and-logging.md#say-more-or-less). A line looks like this:

```text
2026-12-27 12:31:05 DEBUG   phobos.restful   POST /channels/2/messages: 200 after 84 ms
```

Do you run two programs with the same token? Discord counts their calls together, but each program counts only its own. So both get refused more often, and wait longer.

## A call that Phobos does not know

Discord may have something new that has no method here yet. [`RESTClient.request`][phobos.restful.RESTClient.request] sends any call. It returns bytes, and `models.decode` makes an object of them:

```python
raw = await rest.request("GET", f"/channels/{channel_id}")
found = models.decode(raw, models.Channel, client=rest)
print(found.name)
```

!!! warning "Here, nobody protects you from pings"

    `request` sends exactly what you give it. If you send a message this way, `@everyone` in its text can ping the whole server. All other calls [stop that](layouts.md#whom-a-message-pings).

## What goes wrong

### `The client is not open. Use it inside async with.`

You use the client before the bot has started or after it has ended, or `async with` is missing.

### `ValueError: An ID must be a number, but this is a text. Write int(...).`

One of the IDs is a text. Write `int(os.environ["CHANNEL_ID"])`.

### `RuntimeWarning: coroutine 'SendingMethods.send_message' was never awaited`

Nothing was sent, because the `await` in front of the call is missing.

### `401. Unauthorized. The token is wrong or too old.`

Check `DISCORD_TOKEN`. After this error, the client makes no more calls, and each one fails at once. A program that keeps asking with a wrong token would soon be blocked. Start it again with the right one.

### `403, code 50001. Missing Access`

The bot cannot see this channel. Look at the permissions of the channel, and at the role of the bot.

### `403, code 50007. Cannot send messages to this user`

This person takes no messages from your bot. Maybe they have turned them off, or you share no server. You cannot change that, so catch the `ForbiddenError`.

### `404, code 10003. Unknown Channel`

The ID is wrong, or the channel was deleted. Have you copied the ID of a message or of the server?

### `the connection to Discord failed`

Phobos has tried up to four times. Is the computer online? Does a firewall or a proxy stand in the way? For something new, such as a channel or a role, look first if it exists before you try again.

--8<-- "help.md"

## Next

- [Webhooks](webhooks.md): post into a channel without a bot
- [Act for a person](people.md): calls with the token of somebody who logged in
- [Errors and logging](errors-and-logging.md): what to do with an error that nobody catches
- [REST calls and their limits](../how-it-works/rest.md): limits, second tries and the bytes of a call
