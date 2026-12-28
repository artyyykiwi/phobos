"""A real website and a real browser session, over real sockets."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Iterable
import contextlib
import dataclasses
import socket
from typing import Self

import aiohttp
from aiohttp import web
import pytest

from fake_discord import rest as fake_rest
from oauth import websites
from phobos import errors
from phobos import oauth


class Website:
    """The routes that people write around a `WebLogin`."""

    def __init__(self, login: oauth.WebLogin) -> None:
        self.login = login
        self.app = web.Application()
        self.app.router.add_get("/login", self.start)
        self.app.router.add_get("/callback", self.come_back)
        self.app.router.add_get("/me", self.show)
        self.app.router.add_post("/logout", self.log_out)

    async def start(self, request: web.Request) -> web.Response:
        begun = self.login.start(
            request.headers.get("Cookie"), return_to=request.query.get("next")
        )
        return redirect(begun.url, begun.cookies)

    async def come_back(self, request: web.Request) -> web.Response:
        try:
            done = await self.login.finish(
                request.headers.get("Cookie"), request.query
            )
        except errors.LoginError as error:
            return web.Response(status=400, text=str(error))
        session = self.login.make_session_cookie(done.user.id)
        return redirect(done.return_to, [*done.cookies, session])

    async def show(self, request: web.Request) -> web.Response:
        session = self.login.read_session(request.headers.get("Cookie"))
        if session is None:
            return web.Response(status=401, text="Who are you?")
        return web.Response(text=str(session.user_id))

    async def log_out(self, request: web.Request) -> web.Response:
        cookies = self.login.make_logout_cookies(request.headers.get("Cookie"))
        return redirect("/", cookies)


def redirect(address: str, cookies: Iterable[oauth.Cookie]) -> web.Response:
    response = web.Response(status=303, headers={"Location": address})
    for cookie in cookies:
        response.set_cookie(cookie.name, cookie.value, **cookie.attributes)
    return response


@contextlib.asynccontextmanager
async def serve(discord: fake_rest.FakeREST) -> AsyncGenerator[str]:
    """Runs the website, and returns its address."""
    # The port must be known first, because it stands in the redirect.
    door = socket.create_server(("127.0.0.1", 0))
    address = f"http://localhost:{door.getsockname()[1]}"
    callback = f"{address}/callback"
    discord.oauth.redirects.add(callback)
    client = websites.make_client(discord.url, redirect_uri=callback)
    async with client:
        website = Website(oauth.WebLogin(client, key=websites.KEY))
        runner = web.AppRunner(website.app, access_log=None)
        await runner.setup()
        try:
            await web.SockSite(runner, door).start()
            yield address
        finally:
            await runner.cleanup()


@dataclasses.dataclass
class Answer:
    status: int
    text: str
    location: str
    new_cookies: list[str]


class Visitor:
    """A browser that keeps cookies as aiohttp does.

    It never follows a redirect by itself, because the first one leads
    to the real Discord.
    """

    def __init__(self, address: str, discord: fake_rest.FakeREST) -> None:
        self.address = address
        self._discord = discord
        self._session = aiohttp.ClientSession()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._session.close()

    @property
    def cookies(self) -> dict[str, str]:
        return {
            cookie.key: cookie.value for cookie in self._session.cookie_jar
        }

    async def ask(
        self,
        path: str,
        *,
        method: str = "GET",
        query: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Answer:
        assert path.startswith("/")
        async with self._session.request(
            method,
            self.address + path,
            params=query,
            headers=headers,
            allow_redirects=False,
        ) as response:
            return Answer(
                response.status,
                await response.text(),
                response.headers.get("Location", ""),
                response.headers.getall("Set-Cookie", []),
            )

    async def begin(
        self, *, return_to: str = "/me", cancel: bool = False
    ) -> dict[str, str]:
        """Opens the login and Discord's page, and presses a button."""
        answer = await self.ask("/login", query={"next": return_to})
        assert answer.status == 303
        return self._discord.oauth.press(answer.location, cancel=cancel)

    async def log_in(self) -> None:
        answer = await self.ask("/callback", query=await self.begin())
        assert (answer.status, answer.location) == (303, "/me")


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def visitor(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[Visitor]:
    async with serve(discord) as address, Visitor(address, discord) as one:
        yield one


async def test_somebody_logs_in_and_out(visitor: Visitor) -> None:
    assert (await visitor.ask("/me")).status == 401

    query = await visitor.begin(return_to="/me?tab=2")
    (login,) = visitor.cookies
    assert login.startswith("phobos-login-")
    answer = await visitor.ask("/callback", query=query)
    assert (answer.status, answer.location) == (303, "/me?tab=2")
    assert [*visitor.cookies] == ["phobos-session"]
    answer = await visitor.ask(answer.location)
    assert (answer.status, answer.text) == (200, "42")

    assert (await visitor.ask("/logout", method="POST")).status == 303
    assert not visitor.cookies
    assert (await visitor.ask("/me")).status == 401


async def test_two_tabs_end_in_another_order(visitor: Visitor) -> None:
    first = await visitor.begin(return_to="/first")
    second = await visitor.begin(return_to="/second")

    answer = await visitor.ask("/callback", query=second)
    assert (answer.status, answer.location) == (303, "/second")
    answer = await visitor.ask("/callback", query=first)
    assert (answer.status, answer.location) == (303, "/first")
    assert [*visitor.cookies] == ["phobos-session"]


async def test_a_double_click_logs_in_once(visitor: Visitor) -> None:
    query = await visitor.begin()

    answers = await asyncio.gather(
        visitor.ask("/callback", query=query),
        visitor.ask("/callback", query=query),
    )

    assert sorted(answer.status for answer in answers) == [303, 400]
    assert (await visitor.ask("/me")).text == "42"
    late = await visitor.ask("/callback", query=query)
    assert (late.status, late.new_cookies) == (400, [])


async def test_who_cancels_is_not_logged_in(visitor: Visitor) -> None:
    query = await visitor.begin(cancel=True)

    answer = await visitor.ask("/callback", query=query)

    assert answer.status == 400
    assert answer.text == "You did not allow it on Discord's page."
    assert (await visitor.ask("/me")).status == 401


async def test_another_browser_gets_nothing_from_the_way_back(
    discord: fake_rest.FakeREST, visitor: Visitor
) -> None:
    query = await visitor.begin()

    async with Visitor(visitor.address, discord) as victim:
        answer = await victim.ask("/callback", query=query)
        assert answer.status == 400
        assert not victim.cookies


async def test_nobody_can_lock_themselves_out_with_many_logins(
    visitor: Visitor,
) -> None:
    # A web server refuses every request if the header is too long. With
    # aiohttp, this is so from 8190 bytes on.
    await visitor.log_in()
    for _ in range(40):
        await visitor.begin(return_to=f"/{'é' * 135}")

    assert len(visitor.cookies) == 7
    assert 3_000 < len(websites.write(visitor.cookies)) < 3_500
    answer = await visitor.ask("/me")
    assert (answer.status, answer.text) == (200, "42")
    await visitor.log_in()


async def test_another_website_cannot_log_somebody_out(
    discord: fake_rest.FakeREST, visitor: Visitor
) -> None:
    # A browser leaves out the cookies if a form of another website
    # sends this. But it would obey an answer that deletes them.
    async with Visitor(visitor.address, discord) as stranger:
        answer = await stranger.ask("/logout", method="POST")

    assert (answer.status, answer.new_cookies) == (303, [])


async def test_a_name_with_an_odd_space_is_another_cookie(
    discord: fake_rest.FakeREST, visitor: Visitor
) -> None:
    # Another website below the same domain may set such a cookie.
    await visitor.log_in()
    (value,) = visitor.cookies.values()

    async with Visitor(visitor.address, discord) as victim:
        planted = {"Cookie": f"a=1; \u2000phobos-session={value}"}
        assert (await victim.ask("/me", headers=planted)).status == 401
        real = {"Cookie": f"a=1; phobos-session={value}"}
        assert (await victim.ask("/me", headers=real)).status == 200


async def test_a_stranger_cannot_choose_where_the_login_ends(
    visitor: Visitor,
) -> None:
    query = await visitor.begin(return_to="//evil.com")

    answer = await visitor.ask("/callback", query=query)

    assert (answer.status, answer.location) == (303, "/")


async def test_a_website_on_another_port_is_a_stranger(
    discord: fake_rest.FakeREST, visitor: Visitor
) -> None:
    # A browser sends the cookies to both, and both have the same key.
    await visitor.log_in()

    async with serve(discord) as address, Visitor(address, discord) as other:
        answer = await other.ask(
            "/me", headers={"Cookie": websites.write(visitor.cookies)}
        )

    assert answer.status == 401
