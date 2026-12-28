"""Who stands above whom, and what people may do in a server."""

import datetime
import functools
import itertools
import operator

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models
from phobos import permissions

P = permissions.Permissions
ALL = ~P(0)
SERVER, OWNER = 1, 20


def role(number: int, position: int, *allowed: P) -> models.Role:
    return models.Role(
        id=models.Snowflake(number),
        position=position,
        permissions=functools.reduce(operator.or_, allowed, P(0)),
    )


EVERYONE = role(SERVER, 0, P.VIEW_CHANNEL, P.SEND_MESSAGES)
CADET = role(12, 1, P.READ_MESSAGE_HISTORY)
PILOT = role(11, 2, P.KICK_MEMBERS)
NAVIGATOR = role(13, 2, P.BAN_MEMBERS)
CAPTAIN = role(14, 3, P.ADMINISTRATOR)
GUILD = models.Guild(
    id=models.Snowflake(SERVER),
    owner_id=models.Snowflake(OWNER),
    # Discord promises no order.
    roles=(NAVIGATOR, EVERYONE, CAPTAIN, CADET, PILOT),
)


def member(number: int, *roles: models.Role, **more) -> models.Member:
    return models.Member(
        user=models.User(id=models.Snowflake(number)),
        roles=tuple(one.id for one in roles),
        **more,
    )


# Roles in their order.


def test_the_highest_role_comes_first_and_everyone_last() -> None:
    ada = member(21, CADET, CAPTAIN, PILOT)

    assert GUILD.find_roles(ada) == [CAPTAIN, PILOT, CADET, EVERYONE]
    assert GUILD.find_roles(member(22)) == [EVERYONE]


def test_with_the_same_position_the_lower_id_is_higher() -> None:
    ada = member(21, NAVIGATOR, PILOT)

    assert GUILD.find_roles(ada) == [PILOT, NAVIGATOR, EVERYONE]


def test_nothing_is_below_everyone() -> None:
    # A new role can have the same position, and it always has a higher
    # ID than the server.
    new = role(99, 0)
    guild = models.replace(GUILD, roles=(EVERYONE, new))

    assert guild.find_roles(member(21, new)) == [new, EVERYONE]
    assert guild.outranks(member(21, new), member(22))
    assert not guild.outranks(member(22), member(21, new))


# Who outranks whom.


def test_the_higher_role_wins() -> None:
    captain, pilot = member(21, CAPTAIN), member(22, PILOT, CADET)

    assert GUILD.outranks(captain, pilot)
    assert not GUILD.outranks(pilot, captain)
    assert GUILD.outranks(pilot, member(23, CADET))
    assert GUILD.outranks(member(23, CADET), member(24))


def test_one_of_two_people_stands_above_or_none() -> None:
    people = [
        member(OWNER),
        *(member(30 + n, one) for n, one in enumerate(GUILD.roles)),
        member(40, PILOT),
        member(41),
    ]

    for first, second in itertools.product(people, repeat=2):
        both = GUILD.outranks(first, second), GUILD.outranks(second, first)
        assert both != (True, True)
        same = (
            GUILD.find_roles(first)[0] == GUILD.find_roles(second)[0]
            and people[0] not in (first, second)
        ) or first is second
        assert (both == (False, False)) is same


def test_the_owner_stands_above_all_and_nobody_above_the_owner() -> None:
    owner, captain = member(OWNER), member(21, CAPTAIN)

    assert GUILD.outranks(owner, captain)
    assert not GUILD.outranks(captain, owner)
    assert GUILD.outranks(owner, CAPTAIN)
    assert not GUILD.outranks(captain, member(OWNER, CADET))


def test_nobody_outranks_themselves_or_an_equal() -> None:
    ada = member(21, PILOT)

    assert not GUILD.outranks(ada, ada)
    assert not GUILD.outranks(ada, member(22, PILOT))
    assert not GUILD.outranks(member(OWNER), member(OWNER))
    # Somebody has just got another role, and this is the same person.
    assert not GUILD.outranks(member(21, CAPTAIN), ada)
    assert not GUILD.outranks(member(22), member(23))


def test_a_role_can_be_the_second_one() -> None:
    pilot = member(21, PILOT)

    assert GUILD.outranks(pilot, CADET)
    assert GUILD.outranks(pilot, NAVIGATOR)
    assert GUILD.outranks(pilot, EVERYONE)
    assert not GUILD.outranks(pilot, PILOT)
    assert not GUILD.outranks(pilot, CAPTAIN)
    assert not GUILD.outranks(member(22), EVERYONE)


def test_the_server_knows_the_place_of_a_role_better() -> None:
    # Somebody has moved the role since this object was made.
    old = models.replace(CAPTAIN, position=1)

    assert not GUILD.outranks(member(21, PILOT), old)


# What people may do.


def test_the_roles_add_up() -> None:
    ada = member(21, PILOT, CADET)

    allowed = GUILD.find_permissions(ada)

    assert allowed == (
        P.VIEW_CHANNEL
        | P.SEND_MESSAGES
        | P.READ_MESSAGE_HISTORY
        | P.KICK_MEMBERS
    )
    assert GUILD.find_permissions(member(22)) == EVERYONE.permissions


def test_the_owner_and_administrators_may_do_everything() -> None:
    assert GUILD.find_permissions(member(OWNER)) == ALL
    assert GUILD.find_permissions(member(21, CADET, CAPTAIN)) == ALL
    assert P.MANAGE_GUILD in ALL


def test_a_timeout_leaves_only_seeing_and_reading() -> None:
    now = datetime.datetime.now(datetime.UTC)
    hour = datetime.timedelta(hours=1)

    def quiet(number: int, *roles: models.Role, end=now + hour) -> P:
        return GUILD.find_permissions(
            member(number, *roles, communication_disabled_until=end)
        )

    assert quiet(21, PILOT, CADET) == P.VIEW_CHANNEL | P.READ_MESSAGE_HISTORY
    # It takes away, and never gives.
    assert quiet(21, PILOT) == P.VIEW_CHANNEL
    assert quiet(21, PILOT, end=now - hour).allows(P.KICK_MEMBERS)
    assert quiet(21, CAPTAIN) == ALL
    assert quiet(OWNER) == ALL


# What is not whole never gives an answer.


QUESTIONS = {
    "find_roles": lambda guild, one: guild.find_roles(one),
    "outranks": lambda guild, one: guild.outranks(one, member(99)),
    "find_permissions": lambda guild, one: guild.find_permissions(one),
}


@pytest.mark.parametrize("name", QUESTIONS)
@pytest.mark.parametrize("roles", [(), (PILOT, CAPTAIN)])
def test_a_part_of_a_server_raises_and_never_says_no(name, roles) -> None:
    part = models.replace(GUILD, roles=roles)

    with pytest.raises(errors.NotConnectedError) as caught:
        QUESTIONS[name](part, member(21))

    assert str(caught.value) == (
        f"This Guild came without its roles, so Guild.{name}() cannot work. "
        "Ask for the whole server with `await guild.fetch()`."
    )


@pytest.mark.parametrize("name", ["outranks", "find_permissions"])
def test_a_server_must_know_its_owner(name) -> None:
    part = models.replace(GUILD, owner_id=None)

    with pytest.raises(errors.NotConnectedError, match="without its owner"):
        QUESTIONS[name](part, member(21))


@pytest.mark.parametrize("name", QUESTIONS)
def test_an_unknown_role_is_no_low_role(name) -> None:
    # The role may be new, and stand above all others.
    boss = member(21, role(77, 0))

    with pytest.raises(errors.NotConnectedError, match="role 77"):
        QUESTIONS[name](GUILD, boss)
    with pytest.raises(errors.NotConnectedError, match="role 77"):
        GUILD.outranks(member(22, CAPTAIN), boss)


def test_a_role_of_another_server_has_no_place_here() -> None:
    for number in (77, 2):
        with pytest.raises(ValueError, match=f"no role with the ID {number}"):
            GUILD.outranks(member(21, CAPTAIN), role(number, 0))


@pytest.mark.parametrize("name", QUESTIONS)
def test_a_member_of_another_server_has_no_rank_here(name) -> None:
    raw = msgspec.json.encode({"user": {"id": "21"}, "roles": []})
    here = models.decode(raw, models.Member, guild_id=SERVER)
    there = models.decode(raw, models.Member, guild_id=2)

    QUESTIONS[name](GUILD, here)
    with pytest.raises(ValueError, match="from another server"):
        QUESTIONS[name](GUILD, there)
    with pytest.raises(ValueError, match="from another server"):
        GUILD.outranks(member(22, CAPTAIN), there)


@pytest.mark.parametrize(
    "wrong", [models.User(id=models.Snowflake(21)), 21, "21", None, PILOT]
)
def test_only_a_member_has_a_rank(wrong) -> None:
    for name, ask in QUESTIONS.items():
        with pytest.raises(ValueError, match="fetch_member") as caught:
            ask(GUILD, wrong)
        assert "is no models.Member" in str(caught.value), name
    if wrong is not PILOT:
        with pytest.raises(ValueError, match=r"is no models\.Member"):
            GUILD.outranks(member(22, CAPTAIN), wrong)


def test_a_member_without_a_person_could_be_the_owner() -> None:
    nobody = models.Member(roles=(CADET.id,))

    assert GUILD.find_roles(nobody) == [CADET, EVERYONE]
    for ask in (
        lambda: GUILD.outranks(nobody, member(21)),
        lambda: GUILD.outranks(member(21, CAPTAIN), nobody),
        lambda: GUILD.outranks(nobody, CADET),
        lambda: GUILD.find_permissions(nobody),
    ):
        with pytest.raises(errors.NotConnectedError, match="without `user`"):
            ask()


def test_events_are_members_and_servers_too() -> None:
    raw = {
        "id": "1",
        "owner_id": "20",
        "roles": [
            {"id": "1", "position": 0, "permissions": "0"},
            {"id": "11", "position": 2, "permissions": "2"},
        ],
        "members": [{"user": {"id": "21"}, "roles": ["11"]}],
    }
    guild = events.decode("GUILD_CREATE", msgspec.json.encode(raw))
    assert isinstance(guild, events.GuildCreate)
    new = events.decode(
        "GUILD_MEMBER_ADD",
        b'{"guild_id": "1", "user": {"id": "22"}, "roles": []}',
    )
    assert isinstance(new, events.GuildMemberAdd)

    assert guild.outranks(guild.members[0], new)
    assert guild.find_permissions(guild.members[0]) == P.KICK_MEMBERS
