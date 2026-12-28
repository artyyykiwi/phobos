# Security

People let your bot into their server and trust it with power over their roles, channels and messages. Phobos closes the common holes by itself. The rest is up to you, and most of it takes only one line. This guide shows both.

| Phobos does this | You do this |
| --- | --- |
| It stops pings that you did not allow. | Allow only the ones that you need. |
| It keeps tokens out of the log and out of texts. | Keep them out of your code and your pictures. |
| It checks permissions again at each use. | Say who may use what. |
| It shows people one short sentence and no details. | Do not put secrets into your own errors. |
| It checks what comes back from forms and menus. | Do not trust the content. |

## The token

Whoever has the token *is* your bot. They can read, delete and ban in every server where the bot may do that.

- **Take it from outside.** `bot.Bot()` reads it from the environment variable `DISCORD_TOKEN`, so it never has to be in your code. [Settings](settings.md#the-token-stays-out-of-the-file) shows how that works together with a file.
- **Keep files with secrets out of Git.** If you have a file `.env`, write `.env` into the file `.gitignore` before the first commit. Git never forgets, so deleting it later does not help.
- **Look at your pictures.** Many tokens get out through a screenshot, a video, or a message to somebody who wants to help.

Has it happened? Open your app in the [Developer Portal](https://discord.com/developers/applications), go to **Bot**, and press **Reset Token**. The old one stops working at once. Do this first, and look for the reason after that.

The address of [a webhook](webhooks.md) is such a secret too. So are the client secret and the cookie key of [a website with a login](login.md), and the [tokens of people](people.md#keep-the-token). The public key of your app is not one, and the ID of your app is not one either.

Tokens that come from Discord, such as `event.token` of an interaction, are a [`models.Secret`][phobos.models.Secret]. It shows only `Secret('***')`, so you can print the whole object:

```python
secret = models.Secret("fake-token")
print(f"The token is {secret}")  # The token is Secret('***')
```

Only `secret.reveal()` returns the real text. `models.encode` writes the real one as well, because otherwise nobody could load it again. So take care with files that you make in this way.

## Text that comes back

Somebody writes `/say @everyone`, and your bot repeats it. Suddenly 5,000 people get a ping, and it was your bot. This is the most common hole in bots, and in Phobos it is closed: a message pings the people in its text, but no role and not `@everyone`. That is so everywhere: in answers, edits, direct messages and webhooks.

You open it only where you want to, and only for one role:

```python
await channel.send(
    f"{role} The race begins!", mentions=layouts.Mentions(roles=[role.id])
)
```

If a text comes from a stranger, you can turn off all pings with `layouts.Mentions(users=False)`. A stranger can also hide a link behind harmless words. `markdown.escape(text)` shows the text [as it is](layouts.md#names-times-and-markdown). The only call without protection is [`rest.request`](rest.md#a-call-that-phobos-does-not-know), because it sends exactly what you write.

## Who is asking?

### Commands

Your bot may ban people. That does not mean that everybody who can use your command may do it. So say what somebody needs:

```python
P = permissions.Permissions


@app.command(needs=P.BAN_MEMBERS)
async def ban(
    context: bot.Context, person: models.Member, reason: str
) -> None:
    """Ban somebody."""
    await context.check_rank(person)
    await person.ban(reason=f"{context.user.username}: {reason}")
    await context.respond("They are gone.", private=True)
```

Discord hides the command from everybody else. That alone is no protection, because the owner of a server can show it to them again. So Phobos looks at the permissions each time, right before the command runs. [Permissions and checks](permissions-and-checks.md) shows more ways.

If you write a check of your own, let it `raise`, or `return False`. A check that returns `None` [lets people in](permissions-and-checks.md#a-check-of-your-own).

There is one more trap. In Discord, a moderator cannot ban somebody who stands above them in the list of roles. For a bot, Discord looks only at the role of the bot, and that one is often high. That is why the line with [`context.check_rank`][phobos.interactions.Context.check_rank] is there. It refuses a person who does not stand above the other one. [Who stands above whom](permissions-and-checks.md#who-stands-above-whom) shows more.

### Other channels

`needs` looks at the channel where somebody uses the command. If the command does something in another channel, that is not enough. Somebody may be a moderator in one channel and only a reader in the other. So look at the target too. In a channel that somebody has picked, `permissions` is what they may do there:

```python
@app.command(needs=P.MANAGE_MESSAGES)
async def announce(
    context: bot.Context, where: models.Channel, text: str
) -> None:
    """Write something into another channel."""
    allowed = where.permissions or P(0)
    if not allowed.allows(P.MANAGE_MESSAGES):
        raise errors.CheckFailedError("You may not do that in this channel.")
    await where.send(text)
    await context.respond("Done.", private=True)
```

If you have only an ID, ask Discord: `await app.rest.fetch_permissions(channel_id, context.user.id)`.

One part of this is closed by itself. In a [chat command](chat-commands.md), people can write the ID of any channel, also of one in another server where your bot is. Phobos asks Discord first. If the channel is not in this server, or if the person cannot see it, the command does not run.

### Buttons

Everybody who sees a button can click it, also when the message answers somebody else. The `needs` of the command does not protect the buttons in its answer. A button that belongs to one person needs `only_for=` when you build it. A button for moderators needs a `needs=` of its own. [Who may click](components.md#who-may-click) has the code.

The data in a button is not encrypted. So put an ID into it, but not a password and nothing that is private.

## Private answers

With `private=True`, only the person who asked can read an answer. If all answers of a command are private, write `ephemeral=True` in its decorator. Then the word "thinking" is private too, and nobody sees that somebody has used it:

```python
@app.command(ephemeral=True)
async def balance(context: bot.Context) -> None:
    """See how many coins you have."""
    await context.respond("You have 12 coins.")
```

## What people enter

Phobos checks that a number is a number, and that a choice was one of the choices. What stands in a text, nobody has checked:

- **A database.** Never build a query with an f-string. Every database has a safe way, and in SQLite it is a `?`.
- **A file.** `../../bot.toml` is a name for a file too. Do not open a path that somebody else has written. Give files names of your own, such as the ID of the person.
- **An upload.** The ending of a file says nothing about what is in it, and Discord checks only the name. The `most` in `file.read(most=...)` says [how much you take](commands.md#take-a-file). Save it under `file.id`, and never under `file.filename`.
- **An address.** If your bot opens a web page that somebody names, they can also name a page inside your own network.
- **Code.** Never give a text from somebody to `eval` or `exec`. There is no safe way.

This is how a question to SQLite looks. The person can write what they want, and it stays a text:

```python
database = sqlite3.connect(":memory:")
database.execute("CREATE TABLE notes (name TEXT, text TEXT)")


def find_note(name: str) -> str | None:
    """Returns the note with this name."""
    row = database.execute(
        "SELECT text FROM notes WHERE name = ?", (name,)
    ).fetchone()
    return str(row[0]) if row else None
```

## Take only what you need

If somebody does find a hole, they can do only what your bot can do.

- **Permissions.** Choose them one by one when you make the invite. Administrator is easy, but then one mistake is enough to lose a whole server.
- **Intents.** Without the intent for the content of messages, your bot cannot read along at all. Slash commands do not need it. [Intents](intents.md#ask-for-less) shows which ones you can leave out.
- **Data.** What you do not save, nobody can steal. An ID is often enough.

## Too much at once

One person can use a command a hundred times in a minute. If it costs you money or a lot of time, say how often is enough:

```python
often = hooks.Cooldown(2, seconds=60)


@app.command(checks=[often], hooks=[hooks.Limit(1)])
async def paint(context: bot.Context, what: str) -> None:
    """Paint a picture."""
    await asyncio.sleep(1)  # The slow work.
    await context.respond(f"Here is {what}.")
```

[`hooks.Cooldown`][phobos.hooks.Cooldown] allows two uses in a minute for each person. [`hooks.Limit`][phobos.hooks.Limit] lets each person run it only once at the same time. You do not have to care about [Discord's own limits](../how-it-works/rest.md#the-limit-for-the-whole-bot). Phobos does that.

## A program on the internet

A normal bot connects to Discord by itself, so nobody can call it from outside. You have to open no port. With [commands over HTTP](http-endpoint.md) it is the other way round, and everybody can send something to your address. Phobos then checks the signature of every request before anybody looks into it. Do not take a way around that, also not for a test.

A [website with a login](login.md) is open to everybody too. [When it goes online](login.md#when-it-goes-online) says what it needs.

## What goes wrong

### Somebody has seen my token

Reset it, as [above](#the-token). Then look into the audit log of your servers for things that the bot did and you did not.

A [website with a login](login.md) has three more secrets:

- **The client secret.** Press **Reset Secret** on the page **OAuth2** of your app, and give the new one to your website.
- **The key for the cookies.** [Make a new one, and remove the old one at once](login.md#change-the-key). Everybody has to log in again.
- **The tokens of people.** End them with [`revoke_token`](people.md#when-somebody-wants-to-leave), once for each person, and delete them.

### My bot has pinged a whole server

Look in your code for `everyone=True`, and for `rest.request`. Nothing else in Phobos pings `@everyone`.

### There is something private in the log

Phobos writes no tokens, no messages, and nothing that people enter. But if your code fails, the text of its error stands there. Write the ID of a person into your errors, not what they have written.

Some tools watch every web request of your program and write down its whole address. The address of a webhook has the token in it, and so has the one that answers a command. Phobos cannot hide it from them. Sentry does this with its extension for aiohttp, for example. Turn that off:

<!-- unchecked: The tests of Phobos do not install Sentry. -->

```python
import sentry_sdk
from sentry_sdk.integrations import aiohttp

sentry_sdk.init(
    dsn="...",
    disabled_integrations=[aiohttp.AioHttpIntegration()],
)
```

--8<-- "help.md"

## Next

- [Permissions and checks](permissions-and-checks.md): who may use a command
- [Errors and logging](errors-and-logging.md): what people read when something fails
- [IDs and permissions](../how-it-works/ids-and-permissions.md): how Discord adds up what somebody may do
