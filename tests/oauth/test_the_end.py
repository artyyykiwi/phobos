"""The end of a client, while the token of somebody is still on its way."""

import asyncio
from collections.abc import AsyncIterator
import gc
from typing import Any, override

import pytest

from fake_discord import rest as fake_rest
from fake_discord import waiting
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth
from phobos.oauth import stores
from phobos.restful import transport


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def store(discord: fake_rest.FakeREST) -> helpers.FakeStore:
    """Has the token of somebody who logged in almost a week ago."""
    async with helpers.make_client(discord) as client:
        return await helpers.make_store(discord, client)


@pytest.fixture
def impatient(monkeypatch: pytest.MonkeyPatch) -> None:
    """Waits at the end only for a moment."""
    monkeypatch.setattr(stores, "_PATIENCE", 0.05)


@pytest.fixture
async def complaints() -> list[dict[str, Any]]:
    """Gets what asyncio would write into the log as a mistake."""
    found: list[dict[str, Any]] = []
    asyncio.get_running_loop().set_exception_handler(
        lambda _, context: found.append(context)
    )
    return found


async def start_saving(
    client: oauth.OAuthClient, store: helpers.FakeStore
) -> asyncio.Task[str]:
    """Starts a call, and returns when `save` runs."""
    task = asyncio.create_task(helpers.get_name(client.person(store)))
    await waiting.until(lambda: store.saves == 1)
    return task


# The end waits.


async def test_a_client_waits_for_the_last_save(
    discord: fake_rest.FakeREST, store: helpers.FakeStore
) -> None:
    async with helpers.make_client(discord) as client:
        store.is_open.clear()
        task = await start_saving(client, store)
        task.cancel()
        await asyncio.wait([task])
        asyncio.get_running_loop().call_later(0.05, store.is_open.set)

    # Nothing may run between the end of the block and this.
    assert store.token is not None
    [permit] = discord.oauth.permits
    assert store.token.access_token.reveal() == permit.access


async def test_the_end_also_waits_for_what_started_meanwhile(
    discord: fake_rest.FakeREST, store: helpers.FakeStore
) -> None:
    store.is_open.clear()
    async with helpers.make_client(discord) as client:
        bob = await helpers.make_store(discord, client)
        first = await start_saving(client, store)
        first.cancel()

        async def come_late() -> None:
            # By now, the client waits for the first token.
            discord.lag_next(0.1, after=True)
            person = client.person(bob)
            second = asyncio.create_task(person.get_access_token())
            await waiting.until(lambda: helpers.count_refreshes(discord) == 2)
            second.cancel()
            store.is_open.set()

        late = asyncio.create_task(come_late())

    assert late.done()
    assert store.saves == bob.saves == 1
    good = {one.access for one in discord.oauth.permits}
    tokens = [one.token for one in (store, bob) if one.token is not None]
    assert {token.access_token.reveal() for token in tokens} == good


async def test_the_end_waits_for_a_refresh_without_a_store(
    discord: fake_rest.FakeREST,
) -> None:
    async with helpers.make_client(discord) as client:
        token = await helpers.log_in(discord, client)
        discord.lag_next(0.05, after=True)
        task = asyncio.create_task(client.refresh_token(token))
        await waiting.until(lambda: helpers.count_refreshes(discord) == 1)

    # The old token is dead, so this one must not get lost.
    [permit] = discord.oauth.permits
    assert (await task).access_token.reveal() == permit.access


def test_the_end_waits_longer_than_one_answer_may_take() -> None:
    # Discord has made the new token before its answer arrives.
    assert stores._PATIENCE > transport.LONGEST_READ


# But not for ever.


@pytest.mark.usefixtures("impatient")
async def test_a_save_that_never_ends_does_not_stop_the_program(
    discord: fake_rest.FakeREST,
    store: helpers.FakeStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store.is_open.clear()
    async with helpers.make_client(discord) as client:
        task = await start_saving(client, store)

    with pytest.raises(errors.TaskCancelledError):
        await task
    assert "Not every renewed token could be saved in time" in caplog.text


@pytest.mark.usefixtures("impatient")
async def test_a_save_that_ignores_its_end_does_not_stop_the_program(
    discord: fake_rest.FakeREST,
    store: helpers.FakeStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stores, "_LAST", 0.05)
    may_end = asyncio.Event()

    class Stubborn(helpers.FakeStore):
        @override
        async def save(self, token: models.AccessToken) -> None:
            self.saves += 1
            try:
                await may_end.wait()
            except asyncio.CancelledError:
                await may_end.wait()

    async with asyncio.timeout(3):
        async with helpers.make_client(discord) as client:
            task = await start_saving(client, Stubborn(store.token))

    assert not task.done()
    may_end.set()
    await asyncio.wait([task])


@pytest.mark.usefixtures("impatient")
async def test_a_save_that_is_stopped_has_time_to_clean_up(
    discord: fake_rest.FakeREST, store: helpers.FakeStore
) -> None:
    events: list[str] = []

    class Careful(helpers.FakeStore):
        @override
        async def save(self, token: models.AccessToken) -> None:
            self.saves += 1
            try:
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0.05)  # The database is slow.
                events.append("rolled back")

    async with helpers.make_client(discord) as client:
        task = await start_saving(client, Careful(store.token))

    assert events == ["rolled back"]
    await asyncio.wait([task])


async def test_an_end_that_is_cancelled_still_closes_the_connections(
    discord: fake_rest.FakeREST, store: helpers.FakeStore
) -> None:
    store.is_open.clear()
    client = helpers.make_client(discord)
    await client.__aenter__()
    task = await start_saving(client, store)

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.05):
            await client.__aexit__()

    # The call goes on after `save`, and finds no connection.
    store.is_open.set()
    with pytest.raises(errors.NotConnectedError):
        await task


# Asyncio writes no long traceback for something ordinary.


@pytest.mark.usefixtures("impatient")
async def test_nobody_hears_of_a_save_that_was_stopped(
    discord: fake_rest.FakeREST,
    store: helpers.FakeStore,
    complaints: list[dict[str, Any]],
) -> None:
    store.is_open.clear()
    async with helpers.make_client(discord) as client:
        task = await start_saving(client, store)
    await asyncio.wait([task])

    assert not complaints


async def test_nobody_hears_of_a_refusal_when_the_visitor_is_gone(
    discord: fake_rest.FakeREST,
    store: helpers.FakeStore,
    monkeypatch: pytest.MonkeyPatch,
    complaints: list[dict[str, Any]],
) -> None:
    monkeypatch.setattr(stores, "_LOOK_FOR", 0.0)
    discord.oauth.remove_app("42")
    discord.lag_next(0.05)
    async with helpers.make_client(discord) as client:
        task = asyncio.create_task(helpers.get_name(client.person(store)))
        await waiting.until(lambda: helpers.count_refreshes(discord) == 1)
        task.cancel()
        await asyncio.wait([task])

    # Asyncio complains when the renewal goes, and this holds on to it.
    del task
    gc.collect()

    assert not complaints
