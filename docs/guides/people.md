# Act for a person

After [the login](login.md), your program knows who somebody is. With their permission, it can do more: look at their servers, put them into yours, or tell Discord something about them, so that they get a role. This guide shows how, and what to do with the token that makes it possible.

In all examples here, `discord` is the [`oauth.OAuthClient`][phobos.oauth.OAuthClient] of your website, and `login` is its [`oauth.WebLogin`][phobos.oauth.WebLogin]. The examples leave out their imports. Each part of Phobos needs a line such as `from phobos import permissions`, and `Mapping` comes from `collections.abc`. `Scope` is short for `models.OAuth2Scope`, and `P` for `permissions.Permissions`.

## Ask for it

What a program may do is written down in *scopes*. The person sees them as a list on Discord's page, and allows all or nothing. Without a word from you, Phobos asks only for `IDENTIFY`.

| Scope | With it, you can | Then you call |
| --- | --- | --- |
| `IDENTIFY` | know who it is | `get_current_user` |
| `EMAIL` | know their email address too | `get_current_user` |
| `GUILDS` | see their servers | `get_current_user_guilds` |
| `GUILDS_MEMBERS_READ` | see their roles in one server | `get_current_user_guild_member` |
| `GUILDS_JOIN` | put them into your server | [`add_guild_member`](#put-somebody-into-your-server), with your bot |
| `CONNECTIONS` | see their other accounts, such as Twitch or Steam | `get_current_user_connections` |
| `ROLE_CONNECTIONS_WRITE` | give them a role for something outside of Discord | [`update_current_user_application_role_connection`](#linked-roles) |
| `WEBHOOK_INCOMING` | post in a channel that they choose | [`WebhookClient.send`](#a-webhook-that-somebody-gives-you) |

[`models.OAuth2Scope`][phobos.models.OAuth2Scope] has all of them, and says which ones Discord gives only to a few partners.

Give the scopes to the client, and every login asks for them:

```python
Scope = models.OAuth2Scope

discord = oauth.OAuthClient(
    os.environ["DISCORD_CLIENT_ID"],
    os.environ["DISCORD_CLIENT_SECRET"],
    redirect_uri="http://localhost:8080/callback",
    scopes=[Scope.IDENTIFY, Scope.GUILDS],
)
```

Ask for as little as you can. People read that list, and a long one looks like a trick. If only one page of your website needs more, ask for it there, with `login.start(..., scopes=[...])`. Who has allowed the first list already sees Discord's page once more. This list takes the place of the one of the client, and it is for one login. So write down everything that this login needs, with `IDENTIFY`.

## Make calls

`done.person` from `login.finish` is a [`restful.PersonClient`][phobos.restful.PersonClient]. Its calls work like those of a bot, but it has only the few that a person's token may make:

```python
P = permissions.Permissions


async def find_servers(person: restful.PersonClient) -> list[models.Guild]:
    """Returns the servers in which this person may change the settings."""
    return [
        guild
        for guild in await person.get_current_user_guilds()
        if guild.owner
        or (guild.permissions and guild.permissions.allows(P.MANAGE_GUILD))
    ]
```

This is how the dashboard of a bot knows which servers to show. Your bot is not in all of them yet. `async for guild in rest.current_user_guilds()` goes through those that have it. Here, `rest` is the [`restful.RESTClient`][phobos.restful.RESTClient] of your bot, or `app.rest`.

You get `done.person` only at `/callback`. On every later page, your website knows only the ID from the session. So a dashboard has to [keep the token](#keep-the-token), and makes its calls with that.

Look again when somebody opens the settings of a server or saves a change. The ID of the server comes from the visitor, and they may have lost their power in the meantime. Your bot can look, without the token of the person:

```python
async def may_change(guild_id: int, user_id: int) -> bool:
    """Asks Discord if somebody may change the settings right now."""
    try:
        allowed = await rest.get_guild_member_permissions(guild_id, user_id)
    except errors.NotFoundError:
        return False  # They are not in the server.
    return allowed.allows(P.MANAGE_GUILD)
```

Take `user_id` [from the session](login.md#a-page-only-for-some-people).

What you get from these calls can be read, but it cannot act. `guild.create_role()` fails, because a person's token cannot make roles. Your bot can: give it the ID, as in `app.rest.create_guild_role(guild.id, ...)`.

`person.request` makes [a call that Phobos does not know](rest.md#a-call-that-phobos-does-not-know).

### Only for members of your server

Is your website only for the members of one server, or only for a certain role? Ask for the scope `GUILDS_MEMBERS_READ`, and look at `/callback`, before you make the session:

```python
async def may_enter(person: restful.PersonClient) -> bool:
    """Looks if somebody is in the server and has the role."""
    try:
        member = await person.get_current_user_guild_member(guild_id)
    except errors.NotFoundError:
        return False  # They are not in the server.
    return role_id in member.roles
```

Call it with `done.person`. The session goes on when somebody loses the role later. If your bot is in the server, it can look again at any time, without the scope and without a token: `await rest.get_guild_member(guild_id, user_id)`.

### Limits

Discord counts the calls of each person for themselves. For the list of servers, the limit is low, about one call in a second. So keep such a list for a minute, and do not ask again for each page.

A call that cannot start within ten seconds raises an error, because somebody sits in front of the browser. If a limit is in the way, that is a [`RateLimitedError`][phobos.errors.RateLimitedError], and its `seconds` says when to try again.

### When a call fails

| Error | What it means |
| --- | --- |
| [`MissingScopeError`][phobos.errors.MissingScopeError] | The person has not allowed this. Ask for the scope with a new login. |
| [`LoginNeededError`][phobos.errors.LoginNeededError] | The token is dead, and nobody can renew it. The person has to log in again. |
| [`UnauthorizedError`][phobos.errors.UnauthorizedError] | The token does not work any more. With [a store](#keep-the-token), you get a `LoginNeededError` here. Or `person.request` made a call that only a bot can make. The text says which. |
| [`RateLimitedError`][phobos.errors.RateLimitedError] | It would take too long. |

## Keep the token

If you need the token only right after the login, forget it. What you do not have, nobody can steal. Many websites need nothing but `done.user`.

But maybe your program should do something later, when the person is not there: look once a day if they still have their role, for example. Then you need the token again, and there are two things to know:

- **It lasts for a week.** After that, a second token, the *refresh token*, gets a new pair.
- **The refresh token works once.** As soon as Discord has sent the new pair, the old one is dead. If you lose the new one, the person has to log in again.

Phobos takes care of both, if you tell it where the token is. Write a class with two methods, `load` and `save`:

```python title="tokens.py"
"""Keeps the tokens of people in a SQLite database."""

import sqlite3

from phobos import models


class StoredToken:
    """The place for the token of one person."""

    def __init__(self, database: sqlite3.Connection, user_id: int) -> None:
        """Remembers whose token it is."""
        self._database = database
        self._user_id = user_id

    async def load(self) -> models.AccessToken | None:
        """Returns the token, or None if there is none."""
        row = self._database.execute(
            "SELECT token FROM tokens WHERE user_id = ?", (self._user_id,)
        ).fetchone()
        return models.decode(row[0], models.AccessToken) if row else None

    async def save(self, token: models.AccessToken) -> None:
        """Writes the new token over the old one."""
        with self._database:
            self._database.execute(
                "UPDATE tokens SET token = ? WHERE user_id = ?",
                (models.encode(token), self._user_id),
            )


def open_database(path: str) -> sqlite3.Connection:
    """Opens the file, and makes the table the first time."""
    database = sqlite3.connect(path)
    database.execute(
        "CREATE TABLE IF NOT EXISTS tokens"
        " (user_id INTEGER PRIMARY KEY, token BLOB NOT NULL)"
    )
    return database


def add(
    database: sqlite3.Connection, user_id: int, token: models.AccessToken
) -> None:
    """Writes down the first token, right after the login."""
    with database:
        database.execute(
            "INSERT OR REPLACE INTO tokens VALUES (?, ?)",
            (user_id, models.encode(token)),
        )
```

After `login.finish`, call `tokens.add(database, done.user.id, done.token)`. If your website asks for different scopes in two places, read [Two kinds of login](#two-kinds-of-login) first.

From then on, `discord.person` takes such an object in the place of a token:

```python
import tokens

database = tokens.open_database("tokens.db")


async def count_servers(user_id: int) -> int:
    """Works also weeks after the login."""
    person = discord.person(tokens.StoredToken(database, user_id))
    return len(await person.get_current_user_guilds())
```

That is all. The client renews the token a minute before its end, or when Discord refuses it, and it calls `save` before it goes on. If ten calls need a new token at once, only one of them asks Discord.

Any class with these two methods will do. Phobos looks at them when you call `discord.person`, and says at once if something is wrong with them. [`oauth.TokenStore`][phobos.oauth.TokenStore] describes them.

!!! danger "Tokens are secrets"

    `models.encode` writes the real tokens. Whoever can read this file can act for all these people. Treat it like a list of passwords: keep it off GitHub, out of the log and out of backups that others can read. If your database can encrypt a column, use that.

### Two kinds of login

A token can do only what its own login has asked for. So if one page asks for more than the others, as for [linked roles](#linked-roles), do not write a small token over a large one:

```python
async def keep(done: oauth.LoginResult) -> None:
    """Writes down the token, if it can do all that the old one can."""
    old = await tokens.StoredToken(database, done.user.id).load()
    if old is None or {*old.scopes} <= {*done.token.scopes}:
        tokens.add(database, done.user.id, done.token)
```

But then a dead token must leave the database. When a call raises a [`LoginNeededError`][phobos.errors.LoginNeededError], delete the row of this person before you send them to `/login`. Otherwise the new token is never written down, the next call fails again, and the browser goes round in a circle.

### Write a good store

- **`save` changes a row, and never makes one.** Somebody may have deleted their account while the call was on its way. With an `INSERT` in `save`, it would come back.
- **Open the database inside the methods**, if your web framework gives each request a connection of its own. `save` can still run when the visitor has closed the page and that connection is gone.
- **`load` runs before each call**, so that a new login counts at once. A query for one row is fast enough for that.
- **Save the whole token**, as above. That is the easiest way. If you keep the fields in columns of their own, make the token again with `models.Secret(text)` for both tokens, and do not lose the time zone of `expires_at`. Many databases do.
- **`save` can get the same token twice**, when several requests need it at once. So write it again, and do not complain.
- **If `save` fails**, you get your own error, and the client keeps the new token in its memory as long as it is open. The next call tries to save it again.

### Several programs

If your website runs in several processes, two of them may want to renew the same token at the same moment. Discord gives the new pair to the first one. The second one gets a refusal, looks into the store for three seconds, and finds what the first one has saved. So `load` must always read the database, and not a copy in memory.

## Put somebody into your server

With the scope `GUILDS_JOIN`, somebody can enter your server without an invite. The bot does that, and it takes the token of the person with it:

```python
async def let_in(person: restful.PersonClient, user: models.User) -> None:
    """Puts somebody into the server, with a role."""
    await rest.add_guild_member(
        guild_id,
        user.id,
        access_token=await person.get_access_token(),
        roles=[role_id],
    )
```

`rest` is the [`restful.RESTClient`][phobos.restful.RESTClient] of your bot, or `app.rest`. The bot must belong to the same app as the login, it must be in the server, and it needs the permission to create invites. For `roles=`, it needs the permission Manage Roles, and its own role must be higher.

If the person is in the server already, the answer is `None`, and nothing changes. Then they do not get the role either. Give it with `rest.add_guild_member_role`.

Do this only when people expect it, and tell them before the login. Discord's rules for developers want their clear permission first.

## Linked roles

A server can have a role that nobody gives by hand. Discord gives it to everybody of whom your app says the right thing, for example that they have reached level 20 in your game. In Discord, this is called a linked role.

### 1. Say what there is to know

Once, for example in a little program of its own, your bot tells Discord which values your app has. There can be up to five:

```python
Kind = models.ApplicationRoleConnectionMetadataType

records = [
    models.ApplicationRoleConnectionMetadata(
        type=Kind.INTEGER_GREATER_THAN_OR_EQUAL,
        key="level",
        name="Level",
        description="At least this level",
    ),
    models.ApplicationRoleConnectionMetadata(
        type=Kind.BOOLEAN_EQUAL,
        key="supporter",
        name="Supporter",
        description="Supports the game",
    ),
]


async def announce(application_id: int) -> None:
    """Tells Discord what a server can ask for."""
    await rest.update_application_role_connection_metadata_records(
        application_id, records=records
    )
```

Call it once, with the client ID of your app. `rest` is the client of your bot, and [Without a bot](rest.md#without-a-bot) shows a small program that has one.

### 2. Tell Discord where people prove it

In the [Developer Portal](https://discord.com/developers/applications), on the page **General Information** of your app, write the address of your login into **Linked Roles Verification URL**, such as `https://example.com/linked-role`. When somebody wants the role, Discord sends them there.

### 3. Say something about a person

The page `/linked-role` starts a login with one more scope. When the person comes back, look up what you know about them and send it:

```python
def start_link(
    login: oauth.WebLogin, cookie_header: str | None
) -> oauth.LoginStart:
    """Starts the login of somebody who wants the role."""
    return login.start(
        cookie_header,
        return_to="/linked",
        scopes=[*discord.scopes, Scope.ROLE_CONNECTIONS_WRITE],
    )


async def tell(person: restful.PersonClient, name: str, level: int) -> None:
    """Tells Discord about somebody, for the role."""
    await person.update_current_user_application_role_connection(
        discord.client_id,
        platform_name="Space Race",
        platform_username=name,
        metadata={"level": level, "supporter": True},
    )
```

Both logins come back to the same `/callback`. There, `Scope.ROLE_CONNECTIONS_WRITE in done.token.scopes` tells you that this one was for the role, and then you call `tell(done.person, ...)`.

The new token takes the place of the old one, if you keep it. That is why the example also asks for everything that the client asks for. The other way round, an ordinary login gives a token without the right for linked roles. Do not [write that one](#two-kinds-of-login) over the better one.

Discord wants numbers, times and yes or no as text. Phobos writes them that way for you.

### 4. Make the role

Your bot must be in the server, or Discord does not show your app there. In the settings of a role, the owner of the server opens **Links**, chooses your app and says what somebody needs. Members find the role in the menu of the server under **Linked Roles**.

When something changes, for example when somebody reaches the next level, call `tell` again. For that you need [the token](#keep-the-token).

Has somebody deleted their account in your game? Then `await person.delete_current_user_application_role_connection(discord.client_id)` makes Discord forget what you have said about them. Do that before you [end their token](#when-somebody-wants-to-leave).

## An invite link for your bot

This has nothing to do with a login, but it is the same page of Discord. [`oauth.authorize_url`][phobos.oauth.authorize_url] writes the link, and it needs only the ID of your app:

```python
def write_invite(client_id: int) -> str:
    """Writes the link that adds the bot to a server."""
    P = permissions.Permissions
    return oauth.authorize_url(
        client_id,
        scopes=[models.OAuth2Scope.BOT],
        permissions=P.SEND_MESSAGES | P.EMBED_LINKS,
    )
```

With `guild_id=`, a server is chosen already. `disable_guild_select=True` stops people from choosing another one.

People stay on Discord's page after that. In a dashboard, they should come back to your website. So make a login out of it, and Discord also says which server it was:

```python
def start_adding(
    login: oauth.WebLogin, cookie_header: str | None, guild_id: int
) -> oauth.LoginStart:
    """Adds the bot to a server, and leads back to the dashboard."""
    return login.start(
        cookie_header,
        return_to=f"/servers/{guild_id}",
        scopes=[*discord.scopes, Scope.BOT],
        permissions=P.SEND_MESSAGES | P.EMBED_LINKS,
        guild_id=guild_id,
    )
```

At `/callback`, `done.token.guild` is the server that got the bot. Somebody can still choose another one than you have proposed, so look there and not into your own link.

Without `scopes`, the link does what you have set in the Developer Portal under **Installation**.

## A webhook that somebody gives you

With `WEBHOOK_INCOMING`, Discord also asks the person for a channel. Each such login makes one more webhook, and a channel can have only 15. So do not give this scope to the client. Ask for it only on the page where somebody chooses the channel. You get a [webhook](webhooks.md) for it, and your program can post there without a bot:

```python
async def say_hello(done: oauth.LoginResult) -> None:
    """Posts into the channel that the person has chosen."""
    webhook = done.token.webhook
    if webhook is None or webhook.url is None:
        return
    async with restful.WebhookClient(webhook.url) as client:
        await client.send("This channel gets the news from now on.")
```

Save `webhook.url.reveal()` right away, because Discord sends it only once. Without `reveal()`, you would save the text `Secret('***')`. The address is a secret like a token.

## When somebody wants to leave

There are two kinds of goodbye:

- **Log out.** The website forgets who sits in front of this browser. [`make_logout_cookies`](login.md#log-out) does that, and the token stays good.
- **Remove everything.** The person does not want your app any more. End the token, and delete what you have saved:

```python
async def forget(user_id: int) -> None:
    """Ends everything that somebody has allowed."""
    token = await tokens.StoredToken(database, user_id).load()
    if token is not None:
        await discord.revoke_token(token)
    with database:
        database.execute("DELETE FROM tokens WHERE user_id = ?", (user_id,))
```

`revoke_token` ends all tokens that your app has for this person, also those from their other devices. The session on your website goes on, so [log the person out](login.md#log-out) too.

People can do the same in the settings of Discord, under **Authorized Apps**. You notice it at the next call, by a `LoginNeededError`. If you want to know at once, Discord can call your web server: [`events.ApplicationDeauthorized`][phobos.events.ApplicationDeauthorized] is one of the [events over HTTP](http-endpoint.md#events-over-http). It can come late, when the person has just logged in again. So look before you delete:

```python
async def clean_up(event: events.ApplicationDeauthorized) -> None:
    """Deletes the token of somebody who has removed the app."""
    person = discord.person(tokens.StoredToken(database, event.user.id))
    try:
        await person.get_current_authorization_information()
    except errors.LoginNeededError:
        await forget(event.user.id)
```

## Without a website

[`oauth.WebLogin`][phobos.oauth.WebLogin] keeps a login in cookies. If your program has a better place, or no browser cookies at all, there are two smaller methods. `start_login` gives you an attempt with an address. Keep the attempt, send the person to the address, and give both to `finish_login` when they come back:

```python
attempts: dict[str, oauth.LoginAttempt] = {}


def begin(session_id: str) -> str:
    """Starts a login, and returns the address of Discord's page."""
    attempt = discord.start_login()
    attempts[session_id] = attempt
    return attempt.url


async def end(session_id: str, query: Mapping[str, str]) -> models.User:
    """Ends the login, and returns who it is."""
    attempt = attempts.pop(session_id, None)
    token = await discord.finish_login(attempt, query)
    return await discord.person(token).get_current_user()
```

`session_id` stands for the session of *this one* visitor on your server. Never look for the attempt with the `state` from the address. A stranger could start a login, send the last link to somebody else, and get the account of that person connected to their own.

If the session must be text, `models.encode(attempt).decode()` writes an attempt, and `models.decode(text.encode(), oauth.LoginAttempt)` reads it. It has secrets in it, so it must not end up in a cookie that people can read. The normal `session` of Flask, Quart and Starlette is such a cookie. There, use `WebLogin`, or keep the attempt in a database.

### Programs on other people's computers

A program that you give to others cannot keep a secret, because everybody can look inside. Turn on **Public Client** on the page **OAuth2** of your app, and leave out the client secret:

```python
discord = oauth.OAuthClient(
    1234,
    is_public=True,
    redirect_uri="http://127.0.0.1:8080/callback",
)
```

The login itself is `start_login` and `finish_login`, as above. Open the address with `webbrowser.open`. A small web server in your program has to wait at the redirect.

Does the program send its token to a server of yours, so that the server knows who it is? Then the server must look for which app the token was made. Otherwise the owner of another website could send you a token that somebody gave to *them*, and be that person on yours:

```python
async def find_owner(access_token: str) -> models.User | None:
    """Returns whose token it is, if it was made for this app."""
    try:
        person = discord.person(access_token)
        found = await person.get_current_authorization_information()
    except (ValueError, errors.UnauthorizedError):
        return None  # Everybody can send a wrong token.
    if found.application is None or found.application.id != discord.client_id:
        return None
    return found.user
```

### Activities

An activity gets its code from Discord inside the app, and not through a redirect. Your server exchanges it without a `redirect_uri`:

```python
async def exchange(code: str) -> models.AccessToken | None:
    """Gets the token for a code from an activity, if the code is good."""
    try:
        return await discord.exchange_code(code)
    except errors.OAuthError as error:
        if error.error == "invalid_grant":
            return None  # Everybody can send a wrong code.
        raise
```

Give the activity only `token.access_token.reveal()`. It needs that for `authenticate` in [Discord's SDK](https://docs.discord.com/developers/activities/building-an-activity). The refresh token must stay on your server, so never send the whole token.

## What goes wrong

### `Discord refuses the scope role_connections.write together with code_challenge.`

You wrote the link by hand with `authorize_url`. Discord does not allow the two together. `login.start` and `start_login` know that, and leave out the challenge by themselves.

### `MissingScopeError`, although the scope is in the list

The token is older than the list. A new scope counts only after a new login. Or a login for something else has written its token over the better one, as [linked roles](#linked-roles) can do. If it does not even work then, look if it is a scope that Discord gives only to partners.

### `access_token of an AccessToken needs models.Secret(text)`

You make the token from columns of a database. Write `models.Secret(row["access_token"])`, and the same for the refresh token. A plain text would stand in every log that shows the token.

### `load returned a dict, and Phobos needs a models.AccessToken`

Your database gives you what it has stored, such as JSON. Read it with `models.decode(raw, models.AccessToken)`. `raw` is `bytes`, so text needs `.encode()` first.

### `expires_at of the stored token has no time zone`

Your database has thrown it away. In `load`, write `expires_at.replace(tzinfo=datetime.UTC)`, or save the token as one text.

### People have to log in again every week

The new token does not arrive in your database. Give `discord.person` a store and not only the token, and look if `save` really writes something: an `UPDATE` without a row does nothing, and it does not complain either.

--8<-- "help.md"

## Next

- [How the login works](../how-it-works/login.md): what the browser, your website and Discord say to each other
- [REST calls](rest.md): what your bot can do with the IDs that you find here
- [Commands over HTTP](http-endpoint.md): more that a website can do without the gateway
