# Log in with Discord

You know the button on many websites: **Log in with Discord**, or **Sign in with Discord**. Nobody needs a new password for it. Discord asks the person if that is fine, and then your website knows who they are. This guide builds such a website, with a session that lasts for a week and a way to log out.

It needs no bot, no token of a bot and no gateway. If you have a bot too, both can belong to the same app, for example when your bot has a dashboard.

--8<-- "state.md"

| You want to | Read |
| --- | --- |
| know who visits your website | this page |
| see their servers, put them into yours, or give them a linked role | this page, and then [Act for a person](people.md) |
| know what happens behind the button | [How the login works](../how-it-works/login.md) |
| only make a link that invites your bot | [An invite link](people.md#an-invite-link-for-your-bot) |

## Prepare your app

1. Open your app in the [Developer Portal](https://discord.com/developers/applications), or make a new one.
2. Go to the page **OAuth2**. OAuth2 is the name of the rules for such a login.
3. Copy the **Client ID**. It is no secret.
4. Press **Reset Secret** and copy the **Client Secret**.
5. Under **Redirects**, add this address, and save: `http://localhost:8080/callback`

The redirect is the address to which Discord sends people after they have said yes. Discord accepts only an address from this list, and every letter must be the same, also a `/` at the end.

Your website needs a third value: a key for its cookies. That is just a long text that nobody can guess. Go into the folder of your project, with [Phobos in it](../index.md#install), and make one. If you have no project yet, do the first two steps of [Your first bot](../tutorial/first-bot.md#1-install-uv) before. With pip, leave out `uv run`:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Give all three to your terminal, one after the other. In the first command, `1234` stands for your client ID. The second and the third command wait for you: paste the value, and press Enter.

=== "Linux and macOS"

    ```bash
    export DISCORD_CLIENT_ID=1234
    ```

    ```bash
    read -rs DISCORD_CLIENT_SECRET && export DISCORD_CLIENT_SECRET
    ```

    ```bash
    read -rs COOKIE_KEY && export COOKIE_KEY
    ```

    The terminal does not show what you paste.

=== "Windows"

    ```powershell
    $env:DISCORD_CLIENT_ID = "1234"
    ```

    ```powershell
    $env:DISCORD_CLIENT_SECRET = Read-Host "Client secret"
    ```

    ```powershell
    $env:COOKIE_KEY = Read-Host "Key"
    ```

A new terminal does not know these values any more. With uv, you can also write them into a file `.env`, one in each line, such as `DISCORD_CLIENT_ID=1234`. Then start the website with `uv run --env-file .env website.py`. [Keep that file to yourself](../tutorial/settings-and-storage.md#the-token-stays-secret).

!!! danger "Two secrets"

    With the client secret, somebody can pretend to be your app. With the key, they can log in to your website as anybody, also as you. Keep both out of your code and out of GitHub. And do not take the client secret as the key: Phobos refuses that, because it is too short.

## The whole website

The web server here is [aiohttp](https://docs.aiohttp.org/). You have it already, because Phobos uses it too. [Other web frameworks](#other-web-frameworks) come below, and only a few lines are different there.

```python title="website.py"
"""A website where people log in with Discord."""

from collections.abc import AsyncGenerator, Iterable
import html
import logging
import os

from aiohttp import web

from phobos import errors
from phobos import models
from phobos import oauth

discord = oauth.OAuthClient(
    os.environ["DISCORD_CLIENT_ID"],
    os.environ["DISCORD_CLIENT_SECRET"],
    redirect_uri="http://localhost:8080/callback",
)
login = oauth.WebLogin(discord, key=os.environ["COOKIE_KEY"])

names: dict[models.Snowflake, str] = {}
"""Who has logged in. A real website writes this into a database."""


def redirect(
    address: str, cookies: Iterable[oauth.Cookie] = ()
) -> web.Response:
    """Sends the browser to another page, with some cookies."""
    headers = {"Location": address, "Cache-Control": "no-store"}
    response = web.Response(status=303, headers=headers)
    for cookie in cookies:
        response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
    return response


async def start(request: web.Request) -> web.Response:
    """Sends a visitor to Discord's page."""
    begun = login.start(
        request.headers.get("Cookie"), return_to=request.query.get("next")
    )
    return redirect(begun.url, begun.cookies)


async def come_back(request: web.Request) -> web.Response:
    """Runs when Discord sends the visitor back."""
    sent = request.headers.get("Cookie")
    try:
        done = await login.finish(sent, request.query)
    except errors.LoginError as error:
        page = f'<p>{html.escape(str(error))}</p><a href="/">Back</a>'
        return web.Response(status=400, text=page, content_type="text/html")
    names[done.user.id] = done.user.display_name
    session = login.make_session_cookie(done.user.id)
    return redirect(done.return_to, [*done.cookies, session])


async def log_out(request: web.Request) -> web.Response:
    """Forgets who the visitor is."""
    sent = request.headers.get("Cookie")
    return redirect("/", login.make_logout_cookies(sent))


async def home(request: web.Request) -> web.Response:
    """Shows who the visitor is."""
    session = login.read_session(request.headers.get("Cookie"))
    if session is None:
        page = '<a href="/login">Log in with Discord</a>'
    else:
        name = html.escape(names.get(session.user_id, "you"))
        page = (
            f"<p>Hello {name}!</p>"
            '<form method="post" action="/logout">'
            "<button>Log out</button></form>"
        )
    return web.Response(text=page, content_type="text/html")


async def open_client(_: web.Application) -> AsyncGenerator[None]:
    """Runs around the website, and holds the connection to Discord."""
    async with discord:
        yield


website = web.Application()
website.cleanup_ctx.append(open_client)
website.router.add_get("/", home)
website.router.add_get("/login", start)
website.router.add_get("/callback", come_back)
website.router.add_post("/logout", log_out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(website, host="localhost", port=8080)
```

Start it with `uv run website.py`, or with `python website.py` if you use pip. Then open <http://localhost:8080>. Press the link. The first time, Discord shows its page, and you press **Authorize**. After that, your website says hello.

## What happens here

[`oauth.OAuthClient`][phobos.oauth.OAuthClient] knows your app and talks to Discord. It holds a connection, so `open_client` opens it once, for as long as the website runs.

[`oauth.WebLogin`][phobos.oauth.WebLogin] does the login. It does not know your web framework. You give it a header and an address, and it gives you cookies and an address back. It has five methods:

| Method | What it does |
| --- | --- |
| [`start`][phobos.oauth.WebLogin.start] | makes the link to Discord's page, and a cookie that remembers this login |
| [`finish`][phobos.oauth.WebLogin.finish] | checks who comes back, and asks Discord who it is |
| [`make_session_cookie`][phobos.oauth.WebLogin.make_session_cookie] | makes the cookie that keeps somebody logged in |
| [`read_session`][phobos.oauth.WebLogin.read_session] | says who sends a request, or `None` |
| [`make_logout_cookies`][phobos.oauth.WebLogin.make_logout_cookies] | makes the cookies that end the session |

Only `finish` talks to Discord. So `read_session` is fast, and you can call it for each request.

Phobos reads the header `Cookie` itself. So give it the plain text of the header, and not `request.cookies`. Some frameworks clean up the names in there, and a stranger could use that. If you mix them up, an error tells you. With HTTP/2, a browser may send several such headers. If your web server passes them on like that, give Phobos the whole list, as in the examples for [FastAPI and Quart](#other-web-frameworks).

### Who came back

`finish` returns a [`LoginResult`][phobos.oauth.LoginResult]:

- `done.user` is the person, as a [`models.User`][phobos.models.User]. Use `done.user.id` to know somebody again, because the name can change.
- `done.user.email` is their email address, if you [ask for it](people.md#ask-for-it) with `EMAIL`. Not everybody has one, so it can be `None`. Trust it only if `done.user.verified` is true. Then Discord has checked that it is theirs.
- `done.return_to` is the page they wanted to see.
- `done.cookies` clean up after the login. Set them.
- `done.person` can make more calls for this person, and `done.token` is the key for that. [Act for a person](people.md) shows both. If you only want to know who it is, you need neither.

If it did not work, you get one of these. The text of each is made for the visitor, so you can show it:

| Error | What it means |
| --- | --- |
| [`LoginCancelledError`][phobos.errors.LoginCancelledError] | The person pressed **Cancel**. Do not send them back to Discord by yourself, or they never get out. |
| [`LoginUnavailableError`][phobos.errors.LoginUnavailableError] | Discord does not answer, or your client secret is wrong. The log says which. A good status is 503. |
| [`LoginError`][phobos.errors.LoginError] | Everything else: it took too long, the page was loaded twice, or somebody tried a trick. The other two belong to it as well, so one `except` is enough. |

Show the text, with a link to go on. Do not redirect from there, also not if the visitor still has a session. If the next page sends them to `/login` again, the browser goes round in a circle.

### Back to the right page

Somebody opens `/settings` and is not logged in. Send them to `/login?next=/settings`, and `return_to=` brings them back there after the login.

A stranger can write such a link too, with their own address behind `next=`. So Phobos takes only a path on your own website, up to about 270 characters, and `/` for everything else. A letter such as `é` counts as two characters here, and one such as `日` as three. If you send people to an address from outside in another place, [`oauth.is_safe_path`][phobos.oauth.is_safe_path] does the same check for you.

### A page only for some people

Put this above `website = web.Application()`, and add `website.router.add_get("/admin", admin)` to the other addresses. The number in `ADMINS` is only an example. Write [your own ID](../how-it-works/ids-and-permissions.md#try-it-with-your-own-id) there:

```python
ADMINS = {80351110224678912}


async def admin(request: web.Request) -> web.Response:
    """Shows a page that only a few people may see."""
    session = login.read_session(request.headers.get("Cookie"))
    if session is None:
        return redirect("/login?next=/admin")
    if session.user_id not in ADMINS:
        return web.Response(status=403, text="This page is not for you.")
    return web.Response(text="Welcome back.")
```

Always take the ID from the session. An ID from the address or from a form is only what a visitor says.

## The session

The session cookie holds two things, the ID of the person and the time of the login. It is signed with your key, so the browser can read it but not change it. That is why you need no database for it, and why it still works after a restart and with several servers. After a restart, the example says "Hello you!", because it keeps only the names in memory.

It lasts for seven days. `session_lifetime=` changes that, with `import datetime` at the top of the file:

```python
login = oauth.WebLogin(
    discord,
    key=os.environ["COOKIE_KEY"],
    session_lifetime=datetime.timedelta(hours=12),
)
```

There is one thing that such a cookie cannot do. When somebody logs out, their browser forgets it, but a stolen copy goes on working until its time is over. If that matters for your website, save a time for each person, and refuse all sessions that started before it:

```python
not_before: dict[models.Snowflake, datetime.datetime] = {}
"""Keep this in a database. After a restart, old copies work again."""


def find_user(request: web.Request) -> models.Snowflake | None:
    """Returns who sends the request, or None."""
    session = login.read_session(request.headers.get("Cookie"))
    if session is None:
        return None
    limit = not_before.get(session.user_id)
    if limit is not None and session.started_at <= limit:
        return None
    return session.user_id


def end_all_sessions(user_id: models.Snowflake) -> None:
    """Logs somebody out on all their devices."""
    not_before[user_id] = datetime.datetime.now(datetime.UTC)
```

On every page, call `find_user(request)` in the place of `login.read_session(...)`. It returns the ID, or `None`. And call `end_all_sessions` in `log_out`, or behind a button of its own, because it ends the sessions on all devices.

### Log out

Logging out must be a `POST`, as in the example, and not a normal link. Otherwise any page with a link to `/logout` could log your visitors out.

After that, your app is still in the list **Authorized Apps** in the person's settings, so the next login needs no question. That is how it should be. If somebody wants to remove everything, [end what they allowed](people.md#when-somebody-wants-to-leave).

### Forms on your website

The session cookie does not travel with a `POST` form that another website sends to yours. That stops the most common trick. But it does travel with links, and with forms that use `GET`. So everything that changes something must be a `POST`.

Other websites below the same domain are the exception: a page on `blog.example.com` can send a form to `shop.example.com`. If strangers can write pages there, your forms need a secret value of their own. Most web frameworks have that, under the name CSRF.

## Other web frameworks

The parts of Phobos stay the same. What changes is how you read the header and write the answer. In these examples, `discord` and `login` are made as above. The page `/` is missing, so without one of your own, a good login ends with `404`.

The website must run at the port of your redirect, and each framework takes another one by itself. So start it at the right one. For FastAPI and Quart, this does it, after `uv add uvicorn`:

```bash
uv run uvicorn website:website --port 8080
```

Then open <http://localhost:8080>, also if the terminal shows `127.0.0.1`. For a browser, these are two websites.

=== "FastAPI"

    <!-- unchecked: The tests of Phobos do not install FastAPI. -->

    ```python
    from collections.abc import AsyncGenerator, Iterable
    import contextlib

    import fastapi
    from fastapi import responses

    from phobos import errors
    from phobos import oauth


    @contextlib.asynccontextmanager
    async def lifespan(_: fastapi.FastAPI) -> AsyncGenerator[None]:
        async with discord:
            yield


    website = fastapi.FastAPI(lifespan=lifespan)


    def redirect(
        address: str, cookies: Iterable[oauth.Cookie] = ()
    ) -> fastapi.Response:
        response = responses.RedirectResponse(
            address, status_code=303, headers={"Cache-Control": "no-store"}
        )
        for cookie in cookies:
            response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
        return response


    @website.get("/login")
    async def start(request: fastapi.Request) -> fastapi.Response:
        begun = login.start(
            request.headers.getlist("cookie"),
            return_to=request.query_params.get("next"),
        )
        return redirect(begun.url, begun.cookies)


    @website.get("/callback")
    async def come_back(request: fastapi.Request) -> fastapi.Response:
        sent = request.headers.getlist("cookie")
        try:
            done = await login.finish(sent, request.query_params)
        except errors.LoginError as error:
            return responses.PlainTextResponse(str(error), status_code=400)
        session = login.make_session_cookie(done.user.id)
        return redirect(done.return_to, [*done.cookies, session])


    @website.post("/logout")
    async def log_out(request: fastapi.Request) -> fastapi.Response:
        sent = request.headers.getlist("cookie")
        return redirect("/", login.make_logout_cookies(sent))
    ```

    Starlette works the same way.

=== "Quart"

    <!-- unchecked: The tests of Phobos do not install Quart. -->

    ```python
    from collections.abc import AsyncGenerator, Iterable

    import quart

    from phobos import errors
    from phobos import oauth

    website = quart.Quart(__name__)


    @website.while_serving
    async def open_client() -> AsyncGenerator[None]:
        async with discord:
            yield


    def redirect(
        address: str, cookies: Iterable[oauth.Cookie] = ()
    ) -> quart.Response:
        headers = {"Location": address, "Cache-Control": "no-store"}
        response = quart.Response("", status=303, headers=headers)
        for cookie in cookies:
            response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
        return response


    @website.get("/login")
    async def start() -> quart.Response:
        begun = login.start(
            quart.request.headers.getlist("cookie"),
            return_to=quart.request.args.get("next"),
        )
        return redirect(begun.url, begun.cookies)


    @website.get("/callback")
    async def come_back() -> quart.Response:
        sent = quart.request.headers.getlist("cookie")
        try:
            done = await login.finish(sent, quart.request.args)
        except errors.LoginError as error:
            return quart.Response(
                str(error), status=400, content_type="text/plain"
            )
        session = login.make_session_cookie(done.user.id)
        return redirect(done.return_to, [*done.cookies, session])


    @website.post("/logout")
    async def log_out() -> quart.Response:
        sent = quart.request.headers.getlist("cookie")
        return redirect("/", login.make_logout_cookies(sent))
    ```

=== "Flask"

    <!-- unchecked: The tests of Phobos do not install Flask. -->

    ```python
    from collections.abc import Iterable
    import os

    import flask

    from phobos import errors
    from phobos import oauth

    website = flask.Flask(__name__)


    def make_login() -> tuple[oauth.OAuthClient, oauth.WebLogin]:
        """Makes both, new for each request."""
        discord = oauth.OAuthClient(
            os.environ["DISCORD_CLIENT_ID"],
            os.environ["DISCORD_CLIENT_SECRET"],
            redirect_uri="http://localhost:8080/callback",
        )
        return discord, oauth.WebLogin(discord, key=os.environ["COOKIE_KEY"])


    def redirect(
        address: str, cookies: Iterable[oauth.Cookie] = ()
    ) -> flask.Response:
        headers = {"Location": address, "Cache-Control": "no-store"}
        response = flask.Response("", status=303, headers=headers)
        for cookie in cookies:
            response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
        return response


    @website.get("/login")
    def start() -> flask.Response:
        _, login = make_login()
        begun = login.start(
            flask.request.headers.get("Cookie"),
            return_to=flask.request.args.get("next"),
        )
        return redirect(begun.url, begun.cookies)


    @website.get("/callback")
    async def come_back() -> flask.Response:
        sent = flask.request.headers.get("Cookie")
        discord, login = make_login()
        try:
            async with discord:
                done = await login.finish(sent, flask.request.args)
        except errors.LoginError as error:
            return flask.Response(
                str(error), status=400, content_type="text/plain"
            )
        session = login.make_session_cookie(done.user.id)
        return redirect(done.return_to, [*done.cookies, session])


    @website.post("/logout")
    def log_out() -> flask.Response:
        _, login = make_login()
        sent = flask.request.headers.get("Cookie")
        return redirect("/", login.make_logout_cookies(sent))
    ```

    The function `come_back` is `async`, and Flask needs an extra for that: `uv add "flask[async]"`. Start the website on the port of your redirect: `uv run flask --app website run --port 8080`.

    As with Django, each request opens a client of its own. The text in that tab says what this means.

=== "Django"

    <!-- unchecked: The tests of Phobos do not install Django. -->

    ```python
    from collections.abc import Iterable

    from django import http
    from django.conf import settings
    from django.views.decorators import http as methods

    from phobos import errors
    from phobos import oauth


    def make_login() -> tuple[oauth.OAuthClient, oauth.WebLogin]:
        """Makes both, new for each request."""
        discord = oauth.OAuthClient(
            settings.DISCORD_CLIENT_ID,
            settings.DISCORD_CLIENT_SECRET,
            redirect_uri="http://127.0.0.1:8000/callback",
        )
        return discord, oauth.WebLogin(discord, key=settings.COOKIE_KEY)


    def redirect(
        address: str, cookies: Iterable[oauth.Cookie] = ()
    ) -> http.HttpResponse:
        response = http.HttpResponseRedirect(address, status=303)
        response["Cache-Control"] = "no-store"
        for cookie in cookies:
            response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
        return response


    def start(request: http.HttpRequest) -> http.HttpResponse:
        _, login = make_login()
        begun = login.start(
            request.headers.get("Cookie"), return_to=request.GET.get("next")
        )
        return redirect(begun.url, begun.cookies)


    async def come_back(request: http.HttpRequest) -> http.HttpResponse:
        sent = request.headers.get("Cookie")
        discord, login = make_login()
        try:
            async with discord:
                done = await login.finish(sent, request.GET)
        except errors.LoginError as error:
            return http.HttpResponse(
                str(error), status=400, content_type="text/plain"
            )
        session = login.make_session_cookie(done.user.id)
        return redirect(done.return_to, [*done.cookies, session])


    @methods.require_POST
    def log_out(request: http.HttpRequest) -> http.HttpResponse:
        _, login = make_login()
        sent = request.headers.get("Cookie")
        return redirect("/", login.make_logout_cookies(sent))
    ```

    Django has no place that runs once around the whole website, so each request opens a client of its own. That works with ASGI and with WSGI.

    Such a client forgets everything after the request. It does not remember that Discord has refused your client secret, so a [limit for each visitor](#when-it-goes-online) matters even more here. And if a [token store](people.md#write-a-good-store) cannot save a new token, nobody tries it again, and the person has to log in once more.

    Django starts at `http://127.0.0.1:8000`. So add `http://127.0.0.1:8000/callback` under **Redirects** too, and do not open the website as `localhost`, because for a browser that is another one. The three values belong into `settings.py`, such as `COOKIE_KEY = os.environ["COOKIE_KEY"]`.

    The form for `/logout` needs `{% csrf_token %}`, as every form in Django.

    Django has sessions of its own. If you use them, call `finish` and then log the person in there. You do not need `make_session_cookie` then.

## Connect an account that exists already

Your website has accounts with a password, and people should be able to add their Discord account. That is a little different from a login, because now two accounts meet. Take care that they belong to the same person:

- Start it with a `POST` that is protected against [forms from other websites](#forms-on-your-website). Most frameworks have that, under the name CSRF. aiohttp does not. There, the cookie of your own session needs `samesite="Lax"`, and `connect` must refuse people who are not logged in, as below.
- Write `prompt="consent"`. Then Discord always shows its page with the name of the account, and nobody connects the wrong one by accident.
- Give it a way back of its own, such as `/connect/callback`. An ordinary login can start without a question, from any link. So at `/callback` you cannot know if somebody really wanted to connect two accounts, and `done.return_to` is no proof either, because a visitor can write it behind `next=`.
- When the person comes back, look who is logged in on your website at that moment, and connect `done.user.id` with that account.
- Never connect accounts because they have the same email address.
- Connect a Discord account with only one account of your website. If another one has it already, say so and change nothing. Then `/callback` can look for the account of `done.user.id`, and log the person in there.

A way back belongs to a client, so this needs a second one. Add its address to the **Redirects** of your app too, and open both clients in `open_client`, with `async with discord, connecting:`. The function `connect` needs an address for a `POST`, and `connected` belongs to `/connect/callback`:

```python
connecting = oauth.OAuthClient(
    os.environ["DISCORD_CLIENT_ID"],
    os.environ["DISCORD_CLIENT_SECRET"],
    redirect_uri="http://localhost:8080/connect/callback",
)
connection = oauth.WebLogin(connecting, key=os.environ["COOKIE_KEY"])

accounts: dict[models.Snowflake, str] = {}
"""The account of each Discord account. This belongs into a database."""


async def connect(request: web.Request) -> web.Response:
    """Sends somebody who is logged in to Discord's page. A POST."""
    if request["account"] is None:  # The session of your website knows it.
        return web.Response(status=403, text="Log in to your account first.")
    begun = connection.start(
        request.headers.get("Cookie"),
        return_to="/settings",
        prompt="consent",
    )
    return redirect(begun.url, begun.cookies)


async def connected(request: web.Request) -> web.Response:
    """Runs at /connect/callback, when they come back."""
    account = request["account"]
    if account is None:
        return web.Response(status=403, text="Log in to your account first.")
    try:
        done = await connection.finish(
            request.headers.get("Cookie"), request.query
        )
    except errors.LoginError as error:
        return web.Response(status=400, text=str(error))
    if accounts.setdefault(done.user.id, account) != account:
        text = "This Discord account belongs to another account already."
        return web.Response(status=409, text=text)
    return redirect(done.return_to, done.cookies)
```

## When it goes online

- **The address.** Add the real redirect in the Developer Portal, such as `https://example.com/callback`, and give the same one to `redirect_uri=`. A real website needs `https`. Phobos refuses `http` for everything except your own computer.
- **The names of the cookies.** With `https`, they begin with `__Host-`. For the browser, that means: only this website may set them. You do not have to do anything for it.
- **Something in front of your program.** A cache must never keep the answers of `/login` and `/callback`, or two visitors get the same login. `Cache-Control: no-store` in the example says so. Some services have a rule that keeps everything anyway. Leave these two addresses out of it.
- **A limit for each visitor.** Everybody can open `/login` and `/callback` as often as they like, and each wrong code is a call to Discord. So let the server in front of your program allow only a few of these in a minute from one address. In nginx, that is `limit_req`.
- **The access log.** The address of `/callback` holds a code. It works only once, only for a short time, and only together with the cookie. But there is no reason to keep it for months.
- **Several servers.** All of them need the same `COOKIE_KEY`. The login itself shares nothing else. What you save, such as tokens or `not_before`, belongs into one database.

### Change the key

`key=` also takes a list. The first key signs, and all of them are good for checking. So nobody has to log in again:

```python
login = oauth.WebLogin(
    discord,
    key=[os.environ["COOKIE_KEY"], os.environ["OLD_COOKIE_KEY"]],
)
```

After `session_lifetime`, take the old key out. With several servers, first give `[old, new]` to all of them, and then `[new, old]`. Has somebody stolen the key? Then do not wait, and remove it at once. Everybody has to log in again, and so does the thief.

## What goes wrong

### `KeyError: 'DISCORD_CLIENT_ID'`

This terminal does not know your three values. Each new window starts without them, so [give them](#prepare-your-app) to it again. Take the same `COOKIE_KEY` as before, or everybody has to log in again.

### `Invalid OAuth2 redirect_uri` on Discord's page

The address in `redirect_uri=` is not in the list on the page **OAuth2** of your app. Look for `http` or `https`, for the port, for `localhost` or `127.0.0.1`, and for a `/` at the end. And press save.

### `This login did not start in this browser`

- The browser did not send the cookie of the login. Do you open the website as `127.0.0.1`, while the redirect says `localhost`? For a browser, these are two websites.
- Your program does not set `begun.cookies`, or another cookie of your website overwrites the header `Set-Cookie`.
- The redirect starts with `https`, but the visitor has opened your website with `http`. Then the browser throws the protected cookies away. Let your web server send everybody to `https`.
- The key is another one than at the start of the login. Does your program make a new key each time it starts, or do two servers have different ones?
- The person needed more than ten minutes, loaded the page twice, or used the button to go back.

The log has a line about it, with the level `INFO`: how many cookies of logins the browser has sent, and how many of them are good. FastAPI, Quart, Flask and Django do not show this level by themselves. Write `logging.basicConfig(level=logging.INFO)` at the top of your file, below the imports, or in Django's `settings.py`. With 0, the cookie got lost on its way, or this login is over already. With some that are not good, look at the key.

### `This login is over or was used before. Please start again.`

A code works only once, and this one was used already. Maybe your program failed after `login.finish`, and then you loaded the page again. Look for the first error in the log, repair it, and start again at `/login`.

### `Discord did not accept this login.`

The log says why, with the level `WARNING`. For example, you ask for a scope that your app may not have.

### `The login does not work now. Please try again later.`

Look into the log. If it says `invalid_client`, the client ID and the client secret do not fit together. If it says that Discord wants no such call for thousands of seconds, Discord has blocked the internet address of your server for this time. That happens after thousands of refused calls. They come from your own program, or from others with the same address, as on some free hosts. Wait until the time is over. If it happens again and your program is not the reason, only another host helps.

### `The client is not open. Use it inside async with.`

Nobody runs `async with discord`. In the example, this happens without `website.cleanup_ctx.append(open_client)`. If you have [a second client](#connect-an-account-that-exists-already), it must be open too.

### `The key for the cookies needs 40 characters or more`

Make one with the command [above](#prepare-your-app). It is a value of your own, and nothing from Discord.

--8<-- "help.md"

## Next

- [Act for a person](people.md): their servers, linked roles, and tokens that you keep
- [How the login works](../how-it-works/login.md): what the browser, your website and Discord say to each other
- [Security](security.md): what else to look at when your program is on the internet
