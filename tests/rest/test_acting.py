"""Everything that `RESTClient` returns can act, in the right server."""

from collections.abc import Iterator, Mapping
import inspect
import typing

import msgspec
import pytest

from fake_discord import rest as fake_rest
from phobos import errors
from phobos import models
from phobos import restful
from rest import discord_schemas
from rest import test_calls

HOME = 20
AWAY = 30

ROLE = {"id": "50", "name": "Mods"}
MEMBER = {"user": {"id": "7", "username": "ada"}, "roles": []}


def find_connected(thing: object) -> Iterator[models.Connected]:
    """Yields every object in an answer that has methods."""
    if isinstance(thing, models.Connected):
        yield thing
    if isinstance(thing, msgspec.Struct):
        thing = [getattr(thing, name) for name in thing.__struct_fields__]
    if isinstance(thing, Mapping):
        thing = list(thing.values())
    if isinstance(thing, list | tuple):
        for part in thing:
            yield from find_connected(part)


@pytest.mark.parametrize("name", sorted(discord_schemas.CALLS))
async def test_every_answer_can_act_with_the_client_that_asked(
    name: str,
) -> None:
    call = discord_schemas.CALLS[name]
    method = test_calls.METHODS[name]
    form = discord_schemas.forms(call["body"])[0]
    wanted = test_calls.Wanted(call, form, method, "nothing")
    answer = test_calls.make_answer(typing.get_type_hints(method)["return"])
    boxes = test_calls.BOXES

    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next({boxes[name]: answer} if name in boxes else answer)
        result = await getattr(client, name)(*wanted.path, **wanted.options)

    signature = inspect.signature(method)
    given = signature.bind(None, *wanted.path, **wanted.options).arguments
    for thing in find_connected(result):
        assert thing._client is client
        if isinstance(thing, models.Role | models.Member):
            assert thing.guild_id == given.get("guild_id")


async def test_a_long_list_of_members_knows_its_server() -> None:
    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next([MEMBER], None)
        (member,) = [one async for one in client.guild_members(HOME)]
        await member.add_role(50)

    assert member.guild_id == HOME
    assert discord.calls[-1].path == f"/guilds/{HOME}/members/7/roles/50"


async def test_the_id_of_a_channel_is_never_taken_for_a_server() -> None:
    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next(
            {"id": "5", "guild_id": f"{HOME}"},
            [{"user_id": "7", "member": MEMBER}],
        )
        thread = await client.get_channel(5)
        (person,) = await thread.fetch_members(with_member=True)

        # Discord does not say the server in this list.
        assert person.member is not None
        with pytest.raises(errors.NotConnectedError, match="guild_id="):
            await person.member.kick()

    assert person.member.guild_id is None
    assert len(discord.calls) == 2


async def test_members_found_by_a_search_know_their_server() -> None:
    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next(
            {
                "messages": [
                    [
                        {
                            "id": "1",
                            "channel_id": "5",
                            "author": {"id": "7", "username": "ada"},
                        }
                    ]
                ],
                "total_results": 1,
            }
        )
        found = await client.search_guild_messages(HOME, content="cat")

        assert isinstance(found, models.MessageSearchResults)
        await found.messages[0][0].respond("x")

    assert discord.calls[-1].path == "/channels/5/messages"


async def test_an_invite_from_a_list_leads_into_its_own_server() -> None:
    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next(
            {"code": "abc", "guild": {"id": f"{AWAY}"}, "roles": [ROLE]}
        )
        invite = await client.get_invite("abc")

    assert invite.roles is not None
    assert invite.roles[0].guild_id == AWAY


async def test_a_new_member_or_nobody_after_adding_someone() -> None:
    async with (
        fake_rest.FakeREST() as discord,
        restful.RESTClient(fake_rest.TOKEN, url=discord.url) as client,
    ):
        discord.reply_next(MEMBER, None)
        token = models.Secret("of-a-person")
        new = await client.add_guild_member(HOME, 7, access_token=token)
        old = await client.add_guild_member(HOME, 7, access_token=token)

    assert new is not None
    assert new.guild_id == HOME
    assert old is None
