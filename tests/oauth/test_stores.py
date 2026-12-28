"""The token of a person stays fresh, and nobody loses it."""

import asyncio
from collections.abc import AsyncIterator
import datetime

import pytest

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from fake_discord import waiting
from oauth import helpers
from phobos import errors
from phobos import models
from phobos import oauth
from phobos.oauth import stores

LONG = datetime.timedelta(days=3)


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


@pytest.fixture
async def client(
    discord: fake_rest.FakeREST,
) -> AsyncIterator[oauth.OAuthClient]:
    async with helpers.make_client(discord) as opened:
        yield opened


@pytest.fixture
async def store(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> helpers.FakeStore:
    """Has the token of somebody who logged in almost a week ago."""
    return await helpers.make_store(discord, client)


@pytest.fixture
def impatient(monkeypatch: pytest.MonkeyPatch) -> None:
    """Looks for the token of another program only for a moment."""
    monkeypatch.setattr(stores, "_LOOK_FOR", 0.05)
    monkeypatch.setattr(stores, "_LOOK_EVERY", 0.01)


def end_access(discord: fake_rest.FakeREST) -> None:
    """Makes the access token too old, but not the one to renew it."""
    for permit in discord.oauth.permits:
        permit.access = "nobody has this"


def read(store: helpers.FakeStore) -> tuple[str, str]:
    """Reveals what is stored."""
    assert store.token is not None
    assert store.token.refresh_token is not None
    return (
        store.token.access_token.reveal(),
        store.token.refresh_token.reveal(),
    )


def read_good(discord: fake_rest.FakeREST) -> tuple[str, str]:
    """Reveals the only pair that Discord accepts."""
    [permit] = discord.oauth.permits
    return permit.access, permit.refresh


# When a token is renewed.


@pytest.mark.parametrize(
    ("seconds", "refreshes"), [(-5, 1), (0, 1), (55, 1), (65, 0), (90_000, 0)]
)
async def test_a_token_is_renewed_a_minute_early(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
    seconds: int,
    refreshes: int,
) -> None:
    assert store.token is not None
    left = datetime.timedelta(seconds=seconds)
    store.token = helpers.leave(store.token, left)

    person = client.person(store)
    assert await helpers.get_name(person) == "ada"
    assert await helpers.get_name(person) == "ada"

    assert helpers.count_refreshes(discord) == store.saves == refreshes
    assert read(store) == read_good(discord)


async def test_a_token_that_ended_too_early_is_renewed_once(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    store.token = helpers.leave(store.token, LONG)
    end_access(discord)

    assert await helpers.get_name(client.person(store)) == "ada"

    paths = [call.path for call in discord.calls[1:]]
    assert paths == ["/users/@me", "/oauth2/token", "/users/@me"]
    assert store.saves == 1
    assert read(store) == read_good(discord)


async def test_a_token_that_is_refused_right_after_its_renewal(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    # Discord renews the token of a blocked account, and then refuses it.
    assert store.token is not None
    store.token = helpers.leave(store.token, LONG)
    person = client.person(store)
    discord.refuse_next(401, 50025, "Invalid OAuth2 access token provided")
    discord.accidents.append(fake_rest.Accident())
    discord.refuse_next(401, 50025, "Invalid OAuth2 access token provided")

    for one in (person, person, client.person(store)):
        with pytest.raises(errors.LoginNeededError, match="log in again"):
            await one.get_current_user()

    assert helpers.count_refreshes(discord) == 1
    assert len(discord.calls) == 4
    assert read(store) == read_good(discord)


async def test_a_token_without_an_end_is_renewed_after_a_refusal(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    store.token = models.replace(store.token, expires_at=None, expires_in=None)
    person = client.person(store)

    assert await helpers.get_name(person) == "ada"
    assert helpers.count_refreshes(discord) == 0
    end_access(discord)
    assert await helpers.get_name(person) == "ada"
    assert helpers.count_refreshes(discord) == 1


async def test_a_token_that_nobody_can_renew_is_used_until_its_end(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    store.token = models.replace(store.token, refresh_token=None)
    person = client.person(store)

    assert await helpers.get_name(person) == "ada"
    end_access(discord)
    with pytest.raises(errors.UnauthorizedError, match="log in again"):
        await person.get_current_user()

    assert helpers.count_refreshes(discord) == 0
    assert store.saves == 0


async def test_a_refresh_token_that_discord_does_not_change_works_again(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    # The standard allows it. Then the old one stays good.
    [permit] = discord.oauth.permits
    for number in (1, 2):
        permit.access = f"next-{number}"
        discord.reply_next({"access_token": permit.access, "expires_in": 30})

        assert await helpers.get_name(client.person(store)) == "ada"

        assert helpers.count_refreshes(discord) == number
        assert read(store) == read_good(discord)


async def test_no_token_is_stored(
    discord: fake_rest.FakeREST, client: oauth.OAuthClient
) -> None:
    with pytest.raises(errors.LoginNeededError, match="No token is stored"):
        await client.person(helpers.FakeStore(None)).get_current_user()

    assert not discord.calls


async def test_a_token_from_a_database_without_time_zones(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    assert store.token.expires_at is not None
    naive = store.token.expires_at.replace(tzinfo=None)
    store.token = models.replace(store.token, expires_at=naive)

    with pytest.raises(ValueError, match=r"replace\(tzinfo=datetime\.UTC\)"):
        await client.person(store).get_current_user()

    assert helpers.count_refreshes(discord) == 0


# Many at the same time.


@pytest.mark.parametrize("is_too_early", [False, True])
async def test_many_callers_make_one_refresh(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
    is_too_early: bool,
) -> None:
    assert store.token is not None
    if is_too_early:
        store.token = helpers.leave(store.token, LONG)
        end_access(discord)
    person = client.person(store)
    people = [person] * 5 + [client.person(store) for _ in range(5)]

    names = await asyncio.gather(*map(helpers.get_name, people))

    assert names == ["ada"] * 10
    assert helpers.count_refreshes(discord) == 1
    assert read(store) == read_good(discord)


async def test_an_old_token_gives_the_same_new_one_later_too(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    # Two requests of a website read the database before the renewal.
    slow = helpers.FakeStore(store.token)
    assert await helpers.get_name(client.person(store)) == "ada"
    assert await helpers.get_name(client.person(slow)) == "ada"

    assert helpers.count_refreshes(discord) == 1
    assert read(slow) == read(store) == read_good(discord)


async def test_a_client_takes_what_another_one_has_stored(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    store.token = helpers.leave(store.token, LONG)
    old = client.person(store)
    await old.get_current_user()

    async with helpers.make_client(discord) as other:
        store.token = await other.refresh_token(store.token)

    assert await helpers.get_name(old) == "ada"
    assert helpers.count_refreshes(discord) == 1


async def test_refresh_token_gives_the_same_new_one_too(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    assert store.token is not None
    old = store.token

    tokens = await asyncio.gather(
        client.refresh_token(old),
        client.refresh_token(old),
        client.person(store).get_access_token(),
    )

    assert helpers.count_refreshes(discord) == 1
    assert await client.refresh_token(old) == tokens[0] == tokens[1]
    assert tokens[0].access_token == tokens[2]


async def test_a_second_program_gets_the_token_of_the_first(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    store.is_open.clear()  # The database of the first one is slow.
    async with helpers.make_client(discord) as other:
        first = asyncio.create_task(helpers.get_name(client.person(store)))
        await waiting.until(lambda: store.saves == 1)
        second = asyncio.create_task(helpers.get_name(other.person(store)))
        await waiting.until(lambda: helpers.count_refreshes(discord) == 2)
        seen = store.loads
        await waiting.until(lambda: store.loads > seen)
        store.is_open.set()

        assert (await first, await second) == ("ada", "ada")

    assert store.saves == 1
    assert read(store) == read_good(discord)


# Something goes wrong.


@pytest.mark.usefixtures("impatient")
async def test_a_refused_refresh_is_not_sent_again(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    discord.oauth.remove_app("42")
    person = client.person(store)

    for one in (person, person, client.person(store)):
        with pytest.raises(errors.LoginNeededError, match="log in again"):
            await one.get_current_user()

    assert helpers.count_refreshes(discord) == 1
    assert store.saves == 0

    # They log in again, and the program stores the token.
    store.token = await helpers.log_in(discord, client)
    assert await helpers.get_name(person) == "ada"


async def test_looking_for_a_newer_token_spares_the_database(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stores, "_LOOK_FOR", 0.1)
    monkeypatch.setattr(stores, "_LOOK_EVERY", 0.02)
    discord.oauth.remove_app("42")

    with pytest.raises(errors.LoginNeededError):
        await client.person(store).get_current_user()

    # One for the call, and five or six with a pause after each. A slow
    # computer makes fewer.
    assert store.loads <= 7


async def test_a_refresh_that_failed_without_a_verdict_is_tried_again(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    person = client.person(store)
    discord.fail_next(500)
    with pytest.raises(errors.ServerError):
        await person.get_current_user()
    discord.slow_next(0.05)

    assert await helpers.get_name(person) == "ada"
    assert read(store) == read_good(discord)


async def test_a_wrong_client_secret_is_not_the_fault_of_the_person(
    discord: fake_rest.FakeREST, store: helpers.FakeStore
) -> None:
    async with oauth.OAuthClient(
        fake_oauth.CLIENT_ID, "wrong-secret", url=discord.url
    ) as client:
        with pytest.raises(errors.OAuthError, match="client secret is wrong"):
            await client.person(store).get_current_user()

    assert store.saves == 0


async def test_a_token_that_could_not_be_saved_is_not_lost(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    person = client.person(store)
    store.problems = [OSError("The disk is full"), OSError("Still full")]

    for one in (person, client.person(store)):
        with pytest.raises(OSError, match="full"):
            await one.get_current_user()
    # Nobody may use a token that is not saved.
    assert [call.path for call in discord.calls] == ["/oauth2/token"] * 2
    assert await helpers.get_name(person) == "ada"

    assert helpers.count_refreshes(discord) == 1
    assert read(store) == read_good(discord)
    assert "could not be saved" in caplog.text
    assert not [
        word for word in ("access-", "refresh-") if word in caplog.text
    ]


async def test_two_calls_at_once_do_not_hide_a_token_that_is_not_saved(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    person = client.person(store)
    store.problems = [OSError("The disk is full")]
    store.is_open.clear()
    tasks = [asyncio.create_task(person.get_current_user()) for _ in "12"]
    await waiting.until(lambda: store.saves == 1)
    store.is_open.set()
    await asyncio.wait(tasks)
    assert [type(task.exception()) for task in tasks] == [OSError] * 2

    assert await helpers.get_name(person) == "ada"

    # Otherwise the token is gone when the program ends.
    assert store.saves == 2
    assert read(store) == read_good(discord)
    assert helpers.count_refreshes(discord) == 1


async def test_a_token_is_saved_before_anybody_gets_it(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
) -> None:
    store.is_open.clear()
    person = client.person(store)
    task = asyncio.create_task(person.get_access_token())
    await waiting.until(lambda: store.saves == 1)

    assert not task.done()
    store.is_open.set()

    assert (await task).reveal() == read(store)[0] == read_good(discord)[0]


@pytest.mark.parametrize("moment", ["renewing", "saving"])
async def test_a_caller_who_goes_away_loses_no_token(
    discord: fake_rest.FakeREST,
    client: oauth.OAuthClient,
    store: helpers.FakeStore,
    moment: str,
) -> None:
    store.is_open.clear()
    if moment == "renewing":
        # Discord has made the new token, but nobody has it yet.
        discord.lag_next(0.05, after=True)
    task = asyncio.create_task(helpers.get_name(client.person(store)))
    if moment == "renewing":
        await waiting.until(lambda: helpers.count_refreshes(discord) == 1)
        assert store.saves == 0
    else:
        await waiting.until(lambda: store.saves == 1)

    task.cancel()
    await asyncio.wait([task])
    assert task.cancelled()
    store.is_open.set()

    await waiting.until(lambda: read(store) == read_good(discord))
    assert await helpers.get_name(client.person(store)) == "ada"
    assert helpers.count_refreshes(discord) == 1
