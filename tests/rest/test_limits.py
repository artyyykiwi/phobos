"""Limits come from Discord's answers, and the table stays small."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
import math
import time
import types

import pytest

from phobos import errors
from phobos.restful import gates
from phobos.restful import limits
from phobos.restful import responses
from phobos.restful import routes


def answer(
    left: int,
    *,
    size: int = 5,
    window: float = 1000.0,
    seconds: float = 2.0,
    name: str = "abc",
) -> dict[str, str]:
    return {
        "X-RateLimit-Bucket": name,
        "X-RateLimit-Limit": str(size),
        "X-RateLimit-Remaining": str(left),
        "X-RateLimit-Reset": str(window),
        "X-RateLimit-Reset-After": str(seconds),
    }


def read(*args: int, **kwargs: float) -> limits.Headers | None:
    return limits.Headers.read(answer(*args, **kwargs))


def call(
    limit: limits.RouteLimit, now: float, *args: int, **kwargs: float
) -> None:
    """Makes one call from start to end."""
    limit.start()
    limit.finish(now)
    limit.learn(read(*args, **kwargs), now)


def test_without_an_answer_only_one_call_goes_ahead() -> None:
    limit = limits.RouteLimit()

    assert limit.pause(0) == 0
    limit.start()
    assert limit.pause(0) is None
    limit.finish(0)
    assert limit.pause(0) == 0


def test_an_answer_teaches_the_limit() -> None:
    limit = limits.RouteLimit()

    call(limit, 10, 1)
    assert limit.pause(10) == 0
    call(limit, 10, 0)
    assert limit.pause(10.5) == 1.5
    assert limit.pause(12) == 0


def test_calls_on_their_way_count_too() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 4)
    for _ in range(4):
        assert limit.pause(0) == 0
        limit.start()

    assert limit.pause(0) == 2
    limit.finish(0.1)
    limit.learn(read(3), 0.1)  # Discord has seen only one of the four.
    assert limit.pause(0.1) == 2


def test_an_answer_that_arrives_late_changes_nothing() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 0, window=2000.0)

    call(limit, 0, 4, window=1000.0, seconds=0.1)
    assert limit.pause(0) == 2


def test_answers_in_the_wrong_order_free_no_place() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 2)
    limit.start()
    limit.start()

    limit.finish(0)
    limit.learn(read(0), 0)
    limit.finish(0)
    limit.learn(read(1), 0)
    assert limit.pause(0) == 2


@pytest.mark.parametrize(
    ("first", "second"), [(1000.0, 1000.002), (999.998, 1000.0)]
)
def test_the_end_of_a_window_may_differ_a_little(first, second) -> None:
    # Discord does not promise the same number in every answer.
    limit = limits.RouteLimit()
    call(limit, 0, 2)
    limit.start()
    limit.start()

    limit.finish(0)
    limit.learn(read(0, window=first), 0)
    limit.finish(0)
    limit.learn(read(1, window=second), 0)
    assert limit.pause(0) == 2


def test_a_call_that_never_left_gives_its_place_back() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 1)
    limit.start()
    assert limit.pause(0) == 2

    limit.finish(0)
    assert limit.pause(0) == 0


def test_a_lost_answer_uses_up_a_place() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 1)
    limit.start()
    limit.finish(0)
    limit.lose()

    assert limit.pause(0) == 2


def test_a_limit_of_zero_does_not_wait_forever() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 0, size=0)

    assert limit.pause(0) == 2
    assert limit.pause(2) == 0


def test_a_new_window_opens_only_the_free_places() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 1, size=2)
    limit.start()

    assert limit.pause(1) == 1
    assert limit.pause(2) == 0
    limit.start()
    assert limit.pause(2) is None


def test_a_route_without_headers_has_no_limit() -> None:
    limit = limits.RouteLimit()
    limit.start()
    limit.finish(0)
    limit.learn(None, 0)
    for _ in range(100):
        limit.start()

    assert limit.pause(0) == 0


def test_one_answer_without_headers_does_not_erase_a_limit() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 0)
    limit.start()
    limit.finish(0)
    limit.learn(None, 0)

    assert limit.pause(0) == 2


def test_a_refusal_blocks_for_as_long_as_discord_says() -> None:
    limit = limits.RouteLimit()
    call(limit, 0, 4)
    limit.block(60)
    limit.block(30)

    assert limit.pause(10) == 50
    assert limit.pause(60) == 0


@pytest.mark.parametrize("name", list(answer(1)))
def test_headers_that_make_no_sense_are_ignored(name: str) -> None:
    whole = answer(1)
    missing = {key: value for key, value in whole.items() if key != name}

    assert limits.Headers.read(whole) is not None
    assert limits.Headers.read(missing) is None
    if name != "X-RateLimit-Bucket":
        assert limits.Headers.read(whole | {name: "soon"}) is None


def test_a_place_in_the_total_is_free_a_second_after_the_answer() -> None:
    total = limits.TotalLimit(size=2)
    total.start()
    total.start()

    assert total.pause(0) is None
    total.finish(5)
    assert total.pause(5.25) == 0.75
    assert total.pause(5.75) == 0.25
    assert total.pause(6) == 0


@pytest.mark.parametrize(
    ("path", "key", "major"),
    [
        (
            "/channels/1/messages/2",
            "GET /channels/{}/messages/{}",
            "channels/1",
        ),
        ("/guilds/1/bans/2?x=3", "GET /guilds/{}/bans/{}", "guilds/1"),
        ("/users/@me/guilds", "GET /users/@me/guilds", ""),
        ("/invites/abc", "GET /invites/{}", ""),
        ("/guilds/templates/abc", "GET /guilds/templates/{}", ""),
        (
            "/channels/1/messages/2/reactions/%F0%9F%91%8D/@me",
            "GET /channels/{}/messages/{}/reactions/{}/@me",
            "channels/1",
        ),
        ("/webhooks/1", "GET /webhooks/{}", "webhooks/1"),
        (
            "/applications/1/activity-instances/i-1-gc-2-3",
            "GET /applications/{}/activity-instances/{}",
            "",
        ),
        (
            "/applications/1/users/2/identities/ada%231/profile",
            "GET /applications/{}/users/{}/identities/{}/profile",
            "",
        ),
        (
            "/users/1/application-identities/2/NONE/ada%231/delete",
            "GET /users/{}/application-identities/{}/{}/{}/delete",
            "",
        ),
    ],
)
def test_a_route_knows_what_its_limit_depends_on(path, key, major) -> None:
    route = routes.Route("GET", path)

    assert (route.key, route.major) == (key, major)
    assert not route.has_token
    assert str(route) == f"GET {path.partition('?')[0]}"


@pytest.mark.parametrize(
    "path",
    [
        "/webhooks/1/secret/messages/@original",
        "/webhooks/1/secret?wait=true",
        "/interactions/1/secret/callback",
    ],
)
def test_a_token_in_a_path_stays_hidden(path: str) -> None:
    route = routes.Route("POST", path)

    assert route.has_token
    shown = f"{route} {route!r} {route.key} {route.major}"
    assert "secret" not in shown
    assert route.path == path


def test_only_answers_to_interactions_skip_the_total() -> None:
    webhook = routes.Route("POST", "/webhooks/1/x")
    follow_up = routes.Route("POST", "/webhooks/1/x", is_answer=True)

    assert not webhook.is_answer
    assert follow_up.is_answer
    assert routes.Route("POST", "/interactions/1/x/callback").is_answer


def test_a_method_may_be_written_in_small_letters() -> None:
    small = routes.Route("post", "/channels/1/messages")

    assert small.method == "POST"
    assert small.key == routes.Route("POST", "/channels/1/messages").key


@pytest.mark.parametrize("path", ["users/@me", "https://example.com/x", ""])
def test_a_path_starts_with_a_slash(path: str) -> None:
    with pytest.raises(ValueError, match="must start with"):
        routes.Route("GET", path)


@pytest.fixture
def quick(monkeypatch) -> None:
    """Lifts the total of fifty a second, which slows down big tests."""
    monkeypatch.setattr(limits, "TOTAL", 1_000_000)


def channel(number: int, method: str = "GET") -> routes.Route:
    return routes.Route(method, f"/channels/{number}/messages")


async def use(
    table: gates.Gates, route: routes.Route, headers: dict[str, str]
) -> None:
    async with table.turn(route):
        pass
    table.learn(route, responses.Response(status=200, headers=headers))


@pytest.fixture
async def slow_clock(monkeypatch) -> AsyncIterator[None]:
    """The clock of Windows, only slower. It moves ten times a second.

    Right now it is almost one tick late. The event loop uses it too,
    and wakes up a tick before a wait is over.
    """
    tick = 0.1
    start = time.perf_counter() - 0.9 * tick

    def read_clock() -> float:
        return math.floor((time.perf_counter() - start) / tick) * tick

    clock = types.SimpleNamespace(monotonic=read_clock)
    monkeypatch.setattr(gates, "time", clock)
    monkeypatch.setattr(gates, "_TICK", tick)
    loop = asyncio.get_running_loop()
    monkeypatch.setattr(loop, "time", read_clock)
    monkeypatch.setattr(loop, "_clock_resolution", tick)

    async def work() -> None:
        while True:
            await asyncio.sleep(0.001)

    # In a real bot, something else wakes up the loop all the time.
    task = asyncio.create_task(work())
    yield
    task.cancel()
    await asyncio.wait([task])


@pytest.mark.usefixtures("slow_clock")
@pytest.mark.parametrize("way", ["headers", "429", "429 for an answer"])
async def test_no_call_leaves_early_because_the_clock_is_late(way) -> None:
    table = gates.Gates()
    route = channel(1)
    seconds = 0.25  # The end lies between two ticks of the clock.
    learned = time.perf_counter()
    if way == "headers":
        await use(table, route, answer(0, seconds=seconds))
    else:
        if way == "429 for an answer":
            route = routes.Route("POST", "/webhooks/1/x", is_answer=True)
        wait = responses.Wait(seconds=seconds, scope=responses.Scope.ROUTE)
        await table.hold_back(route, wait)

    if way != "429 for an answer":
        await asyncio.sleep(0.15)  # Now the clock has moved on.
    async with asyncio.timeout(5), table.turn(route):
        assert time.perf_counter() - learned >= seconds


@pytest.mark.usefixtures("slow_clock")
async def test_a_late_clock_lets_only_fifty_out_in_one_second(
    monkeypatch,
) -> None:
    monkeypatch.setattr(limits, "TOTAL", 1)
    table = gates.Gates()
    async with table.turn(channel(1)):
        pass
    ended = time.perf_counter()

    await asyncio.sleep(0.15)  # Now the clock has moved on.
    async with asyncio.timeout(5), table.turn(channel(2)):
        assert time.perf_counter() - ended >= 1


async def test_one_time_tokens_do_not_fill_the_table() -> None:
    table = gates.Gates()
    for number in range(500):
        path = f"/interactions/{number}/token-{number}/callback"
        await use(table, routes.Route("POST", path), answer(0, seconds=60))
        path = f"/webhooks/1/token-{number}"
        follow_up = routes.Route("POST", path, is_answer=True)
        await use(table, follow_up, answer(0, seconds=60))
        table.lose(follow_up)

    assert len(table) == 0


async def test_old_channels_leave_the_table(quick) -> None:
    table = gates.Gates()
    busy = channel(2, "POST")
    # A window that is over since a second is over on every clock.
    # The first one teaches Discord's name for the limit.
    await use(table, channel(1, "POST"), answer(4, seconds=-1))
    await use(table, busy, answer(0, seconds=60))
    for number in range(3, 5000):
        await use(table, channel(number), answer(4, seconds=-1, name="old"))

    assert len(table) < 2000
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), table.turn(busy):
            pytest.fail("The limit of a busy channel was forgotten.")


async def test_old_names_of_limits_leave_the_table(quick) -> None:
    # Discord may add a path with an ID that does not look like one.
    table = gates.Gates()
    for number in range(5000):
        route = routes.Route("GET", f"/new-things/thing-{number}")
        await use(table, route, answer(4, seconds=-1))

    assert len(table) < 3000


async def test_what_a_route_knows_stays_when_another_one_joins() -> None:
    table = gates.Gates()
    await use(table, channel(1), answer(0, seconds=60))
    # This answer is older. It has only just arrived.
    await use(table, channel(1, "POST"), answer(3, seconds=60))

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), table.turn(channel(1)):
            pytest.fail("The limit was used up before.")


async def test_a_long_wait_is_in_the_log(caplog) -> None:
    caplog.set_level("INFO")
    table = gates.Gates()
    await use(table, channel(1), answer(0, seconds=60))

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), table.turn(channel(1)):
            pytest.fail("The limit is used up.")

    (line,) = caplog.messages
    assert "GET /channels/1/messages" in line
    assert "60" in line


async def test_routes_with_the_same_name_share_one_limit() -> None:
    table = gates.Gates()
    first = channel(1)
    second = channel(1, "POST")
    elsewhere = channel(2, "POST")
    await use(table, second, answer(4, seconds=60))
    await use(table, first, answer(0, window=2000.0, seconds=60))

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), table.turn(second):
            pytest.fail("Both routes have used up the same limit.")
    async with asyncio.timeout(1), table.turn(elsewhere):
        pass


async def test_a_waiting_call_moves_to_the_limit_that_was_found() -> None:
    table = gates.Gates()
    await use(table, channel(1), answer(4, seconds=60))
    unknown = channel(1, "POST")
    async with table.turn(unknown):
        waiting = asyncio.create_task(use(table, unknown, answer(0)))
        await asyncio.sleep(0)
    used_up = answer(0, window=2000.0, seconds=60)
    table.learn(unknown, responses.Response(status=200, headers=used_up))

    _, pending = await asyncio.wait([waiting], timeout=0.05)
    assert pending == {waiting}
    waiting.cancel()


def test_the_time_in_the_body_is_the_exact_one() -> None:
    # Discord rounds the header to whole seconds.
    answer = responses.Response(
        status=429,
        headers={"Retry-After": "2"},
        body=b'{"retry_after": 1.25, "global": false}',
    )

    assert responses.read_wait(answer) == responses.Wait(
        seconds=1.25, scope=responses.Scope.ROUTE
    )


async def test_an_error_page_does_not_mean_that_there_is_no_limit() -> None:
    table = gates.Gates()
    async with table.turn(channel(1)):
        pass
    table.learn(channel(1), responses.Response(status=502, headers={}))

    async with table.turn(channel(1)):
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.05), table.turn(channel(1)):
                pytest.fail("Nothing is known, so only one call may go.")


async def test_an_error_page_may_have_used_up_a_place() -> None:
    table = gates.Gates()
    await use(table, channel(1), answer(1, seconds=60))
    async with table.turn(channel(1)):
        table.learn(channel(1), responses.Response(status=502, headers={}))

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05), table.turn(channel(1)):
            pytest.fail("Discord may have counted the call.")


async def test_a_caller_that_gives_up_leaves_no_hole() -> None:
    table = gates.Gates()
    route = channel(1)
    async with table.turn(route):
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(0.01), table.turn(route):
                pytest.fail("Only one call may explore the limit.")

    async with asyncio.timeout(1), table.turn(route):
        pass


WHOSE = {
    responses.Scope.ROUTE: channel(1),
    responses.Scope.BOT: channel(2),
    responses.Scope.ADDRESS: routes.Route(
        "POST", "/webhooks/1/x", is_answer=True
    ),
}
"""A route that has to wait after a 429 of each kind for `channel(1)`."""


@pytest.mark.parametrize("scope", responses.Scope)
async def test_a_wait_behind_the_deadline_raises_at_once(
    scope: responses.Scope,
) -> None:
    table = gates.Gates()
    wait = responses.Wait(seconds=60, scope=scope)
    await table.hold_back(channel(1), wait)

    async with asyncio.timeout(1):
        with pytest.raises(errors.RateLimitedError) as caught:
            async with table.turn(WHOSE[scope], time.monotonic() + 30):
                pytest.fail("Discord wants a rest.")

    assert 58 < caught.value.seconds <= 61


@pytest.mark.parametrize("scope", responses.Scope)
async def test_a_wait_before_the_deadline_is_a_wait(
    scope: responses.Scope,
) -> None:
    table = gates.Gates()
    wait = responses.Wait(seconds=0.1, scope=scope)
    await table.hold_back(channel(1), wait)
    started = time.monotonic()

    async with table.turn(WHOSE[scope], started + 30):
        assert time.monotonic() - started >= 0.09


async def test_whoever_gives_up_in_the_queue_leaves_no_hole() -> None:
    table = gates.Gates()
    async with asyncio.timeout(5), table.turn(channel(1)):
        # Nobody knows the limit yet, so all of these wait.
        deadline = time.monotonic() + 0.05
        for _ in range(3):
            with pytest.raises(errors.RateLimitedError):
                async with table.turn(channel(1), deadline):
                    pytest.fail("Only one call may explore the limit.")

    async with asyncio.timeout(1), table.turn(channel(1), math.inf):
        pass


@pytest.mark.parametrize("scope", responses.Scope)
def test_every_queue_works_in_one_event_loop_after_the_other(scope) -> None:
    table = gates.Gates()
    route = WHOSE[scope]

    async def call() -> None:
        async with table.turn(route):
            pass

    async def job() -> None:
        wait = responses.Wait(seconds=0.05, scope=scope)
        await table.hold_back(channel(1), wait)
        # One waits for the limit, and the other one in the queue.
        await asyncio.gather(call(), call())

    for _ in range(2):
        asyncio.run(job())
