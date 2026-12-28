"""A website where people log in with Discord.

Your application is on https://discord.com/developers/applications. On
its page OAuth2, add the redirect http://localhost:8080/callback. Put
the client ID and the client secret from that page into
DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET, and at least 40 random
characters into COOKIE_KEY. Then run this file and open
http://localhost:8080. It needs no bot.
"""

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
