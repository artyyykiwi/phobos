"""One exception in a channel changes, and the others stay."""

from collections.abc import AsyncIterator

import pytest

from fake_discord import rest as fake_rest
from phobos import models
from phobos import permissions
from phobos import restful

CHANNEL = 5
SERVER = 20

VIEW = permissions.Permissions.VIEW_CHANNEL
SEND = permissions.Permissions.SEND_MESSAGES
SPEAK = permissions.Permissions.SPEAK
NEWER = permissions.Permissions(1 << 60)
"""Something that Discord may add after this version of Phobos."""

GUILD = models.Guild(id=models.Snowflake(SERVER))
ROLE = models.Role(id=models.Snowflake(8))
USER = models.User(id=models.Snowflake(9), username="ada")
MEMBER = models.Member(user=USER)


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        server.add_channel(CHANNEL, guild_id=SERVER)
        yield server


@pytest.fixture
async def rest(discord) -> AsyncIterator[restful.RESTClient]:
    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        yield client


@pytest.fixture
async def channel(rest) -> models.Channel:
    return await rest.get_channel(CHANNEL)


def show(discord) -> dict[int, tuple[int, int, int]]:
    """Returns for each target the type, and what it may and may not."""
    return {
        int(one["id"]): (one["type"], int(one["allow"]), int(one["deny"]))
        for one in discord.places[CHANNEL].get("permission_overwrites", ())
    }


def give(discord, target: int, kind: int, allow: int, deny: int) -> None:
    """Puts an exception into the channel, as a moderator would."""
    old = discord.places[CHANNEL].setdefault("permission_overwrites", [])
    old.append(
        {
            "id": str(target),
            "type": kind,
            "allow": str(int(allow)),
            "deny": str(int(deny)),
        }
    )


def changes(discord) -> int:
    return sum(call.method == "PUT" for call in discord.calls)


async def test_a_private_channel_stays_private_when_it_is_locked(
    discord, channel
) -> None:
    give(discord, SERVER, 0, 0, VIEW)
    give(discord, ROLE.id, 0, VIEW, 0)

    await channel.change_permissions(GUILD, deny=SEND)
    assert show(discord)[SERVER] == (0, 0, VIEW | SEND)

    await channel.change_permissions(GUILD, clear=SEND)
    assert show(discord) == {SERVER: (0, 0, VIEW), ROLE.id: (0, VIEW, 0)}


async def test_what_was_allowed_can_be_forbidden_and_back(
    discord, channel
) -> None:
    give(discord, ROLE.id, 0, SEND | SPEAK, VIEW)

    await channel.change_permissions(ROLE, allow=VIEW, deny=SEND)

    # The same thing is never on both sides.
    assert show(discord) == {ROLE.id: (0, VIEW | SPEAK, SEND)}


async def test_all_three_at_once(discord, channel) -> None:
    give(discord, ROLE.id, 0, SEND, SPEAK)

    await channel.change_permissions(ROLE, allow=SPEAK, deny=VIEW, clear=SEND)

    assert show(discord) == {ROLE.id: (0, SPEAK, VIEW)}


async def test_it_keeps_what_phobos_does_not_know(discord, channel) -> None:
    give(discord, ROLE.id, 0, NEWER | SEND, 0)

    await channel.change_permissions(ROLE, clear=SEND, deny=VIEW)

    assert show(discord) == {ROLE.id: (0, NEWER, VIEW)}


async def test_it_looks_at_discord_and_not_at_the_old_object(
    discord, channel
) -> None:
    assert channel.permission_overwrites == ()
    give(discord, SERVER, 0, 0, VIEW)

    await channel.change_permissions(GUILD, deny=SEND)

    assert show(discord)[SERVER] == (0, 0, VIEW | SEND)


@pytest.mark.parametrize(
    ("target", "number", "kind"),
    [
        (GUILD, SERVER, 0),
        (SERVER, SERVER, 0),
        (ROLE, 8, 0),
        (USER, 9, 1),
        (MEMBER, 9, 1),
    ],
    ids=["guild", "id of the guild", "role", "user", "member"],
)
async def test_everybody_who_can_have_an_exception(
    target, number, kind, discord, channel
) -> None:
    await channel.change_permissions(target, allow=VIEW)
    assert show(discord) == {number: (kind, VIEW, 0)}

    await channel.set_permissions(target, deny=SEND)
    assert show(discord) == {number: (kind, 0, SEND)}


async def test_another_id_needs_its_type(discord, channel) -> None:
    for method in (channel.change_permissions, channel.set_permissions):
        with pytest.raises(ValueError, match="type="):
            await method(9, allow=VIEW)
        await method(9, type=models.PermissionOverwriteType.MEMBER, allow=VIEW)
        assert show(discord) == {9: (1, VIEW, 0)}


async def test_an_empty_exception_stays_and_does_nothing(
    discord, channel
) -> None:
    give(discord, ROLE.id, 0, VIEW, 0)

    await channel.change_permissions(ROLE, clear=VIEW)

    assert show(discord) == {ROLE.id: (0, 0, 0)}


async def test_no_change_makes_no_call(discord, channel) -> None:
    give(discord, ROLE.id, 0, VIEW, 0)

    await channel.change_permissions(ROLE, allow=VIEW)
    # And an exception that says nothing does not appear.
    await channel.change_permissions(USER, clear=VIEW)

    assert changes(discord) == 0
    assert show(discord) == {ROLE.id: (0, VIEW, 0)}


async def test_the_reason_goes_into_the_audit_log(discord, channel) -> None:
    await channel.change_permissions(ROLE, allow=VIEW, reason="party")

    assert discord.calls[-1].headers["X-Audit-Log-Reason"] == "party"


@pytest.mark.parametrize(
    "options",
    [
        {"allow": VIEW | SEND, "deny": SEND},
        {"allow": SEND, "clear": SEND},
        {"deny": SEND | VIEW, "clear": SEND},
    ],
)
async def test_the_same_permission_twice_is_a_mistake(
    options, discord, channel
) -> None:
    calls = len(discord.calls)

    with pytest.raises(ValueError, match="can have SEND_MESSAGES") as caught:
        await channel.change_permissions(ROLE, **options)

    assert "VIEW_CHANNEL" not in str(caught.value)
    assert len(discord.calls) == calls


async def test_a_newer_permission_twice_has_its_number(channel) -> None:
    with pytest.raises(ValueError, match=f"can have {int(NEWER)}"):
        await channel.change_permissions(ROLE, allow=NEWER, deny=NEWER)


async def test_naming_nothing_is_a_mistake(discord, channel) -> None:
    with pytest.raises(ValueError, match="allow=, deny= or clear="):
        await channel.change_permissions(ROLE)

    assert changes(discord) == 0


async def test_a_thread_has_no_exceptions(discord, rest) -> None:
    discord.add_channel(6, guild_id=SERVER, kind=11)
    thread = await rest.get_channel(6)

    for method in (thread.change_permissions, thread.set_permissions):
        with pytest.raises(ValueError, match="parent_id"):
            await method(ROLE, allow=VIEW)

    assert changes(discord) == 0


async def test_the_server_stands_for_everyone_when_an_exception_goes(
    client,
) -> None:
    channel = models.connect(
        models.Channel(id=models.Snowflake(CHANNEL)), client
    )

    await channel.remove_permissions(GUILD)

    assert client.last == ("delete_channel_permission", CHANNEL, SERVER)


# An exception for a new channel.


def test_an_exception_takes_the_object_or_the_id() -> None:
    make = models.PermissionOverwrite

    assert make.for_role(ROLE, allow=VIEW) == make.for_role(8, allow=VIEW)
    assert make.for_role(GUILD, deny=VIEW) == make.for_role(20, deny=VIEW)
    assert make.for_member(USER, allow=VIEW) == make.for_member(9, allow=VIEW)
    assert make.for_member(MEMBER) == make.for_member(9)
    assert make.for_role(ROLE).id == 8
    assert make.for_role(GUILD).type is models.PermissionOverwriteType.ROLE
    assert make.for_member(USER).type is models.PermissionOverwriteType.MEMBER


@pytest.mark.parametrize("person", [USER, MEMBER])
def test_a_person_is_no_role(person) -> None:
    with pytest.raises(ValueError, match="for_member"):
        models.PermissionOverwrite.for_role(person)


@pytest.mark.parametrize("target", [ROLE, GUILD])
def test_a_role_is_no_person(target) -> None:
    with pytest.raises(ValueError, match="for_role"):
        models.PermissionOverwrite.for_member(target)
