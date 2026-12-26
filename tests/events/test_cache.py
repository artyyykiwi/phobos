"""The cache knows what the events said, and nothing else."""

import asyncio
from collections.abc import Mapping
import random

import msgspec
import pytest

import fake_discord
from phobos import cache
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import intents
from phobos import listeners
from phobos import models


def read(name: str, value: object) -> events.Event:
    return events.decode(name, msgspec.json.encode(value))


def feed(memory: cache.Cache, name: str, /, **value: object) -> None:
    """Feeds one event, written the way Discord sends it."""
    memory.feed(read(name, value))


def person(number: int, name: str = "ada") -> dict:
    return {"id": str(number), "username": name}


def server(number: int = 1, **more: object) -> dict:
    """What Discord sends for a server. Its channels name no server."""
    return {
        "id": str(number),
        "name": f"server {number}",
        "owner_id": "100",
        "member_count": 2,
        "roles": [{"id": str(number), "name": "@everyone"}],
        "channels": [
            {"id": f"{number}0", "type": 0, "name": "general"},
            {"id": f"{number}1", "type": 2, "name": "Talk"},
        ],
        "threads": [
            {"id": f"{number}7", "type": 11, "parent_id": f"{number}0"}
        ],
        "members": [
            {"user": person(100), "roles": [], "nick": "boss"},
            {"user": person(101, "bob"), "roles": []},
        ],
    } | more


def full(*numbers: int, **options) -> cache.Cache:
    """Returns a cache that keeps everything and knows some servers."""
    memory = cache.Cache(**({"members": True, "messages": 100} | options))
    for number in numbers:
        feed(memory, "GUILD_CREATE", **server(number))
    return memory


def message(number: int, **more: object) -> dict:
    return {
        "id": str(number),
        "channel_id": "10",
        "guild_id": "1",
        "author": person(100),
        "content": "hi",
    } | more


def written(table: Mapping[int, object]) -> dict[int, str]:
    """Writes every field down, because `==` looks only at the ID."""
    return {key: repr(value) for key, value in table.items()}


def everything(memory: cache.Cache) -> dict[str, dict]:
    """Copies all that a cache knows, to compare it later."""
    return {
        "guilds": written(memory.guilds),
        "channels": written(memory.channels),
        "roles": written(memory.roles),
        "threads": written(memory.threads),
        "members": {
            key: written(each) for key, each in memory.members.items()
        },
        "messages": written(memory.messages),
    }


# Servers


def test_a_server_brings_everything_in_it():
    memory = full(1, 2)

    assert memory.guilds[1].name == "server 1"
    assert memory.channels[10].name == "general"
    assert memory.channels[10].guild_id == 1
    assert memory.threads[17].parent_id == 10
    assert memory.threads[17].guild_id == 1
    assert memory.roles[2].name == "@everyone"
    assert memory.members[1][100].nick == "boss"
    assert set(memory.channels) == {10, 11, 20, 21}


def test_a_server_lists_its_own_roles_and_channels():
    memory = full(1, 2)

    assert memory.guilds[1].channels == (
        memory.channels[10],
        memory.channels[11],
    )
    assert memory.guilds[2].roles == (memory.roles[2],)


def test_an_update_of_a_server_keeps_its_channels():
    memory = full(1)
    feed(
        memory,
        "GUILD_UPDATE",
        id="1",
        name="new name",
        roles=[{"id": "1", "name": "@everyone"}, {"id": "5", "name": "Mod"}],
    )

    assert memory.guilds[1].name == "new name"
    assert [role.name for role in memory.guilds[1].roles] == [
        "@everyone",
        "Mod",
    ]
    assert memory.roles[5].name == "Mod"
    assert len(memory.guilds[1].channels) == 2
    assert len(memory.members[1]) == 2


def test_an_update_without_roles_removes_none():
    memory = full(1)
    feed(memory, "GUILD_UPDATE", id="1", name="new name")

    assert memory.guilds[1].roles == (memory.roles[1],)


def test_an_outage_keeps_the_server():
    memory = full(1, 2)
    before = everything(memory)
    feed(memory, "GUILD_DELETE", id="1", unavailable=True)

    assert memory.guilds[1].unavailable
    assert memory.guilds[1].name == "server 1"
    after = everything(memory)
    after["guilds"][1] = repr(
        msgspec.structs.replace(memory.guilds[1], unavailable=False)
    )
    assert after == before


def test_an_outage_in_a_create_message_keeps_the_server():
    # Discord may also describe a server this way during an outage.
    memory = full(1)
    before = everything(memory)
    feed(memory, "GUILD_CREATE", id="1", unavailable=True)

    assert memory.guilds[1].unavailable
    assert memory.guilds[1].name == "server 1"
    assert everything(memory)["channels"] == before["channels"]
    assert everything(memory)["members"] == before["members"]


def test_after_an_outage_the_server_is_as_discord_describes_it():
    memory = full(1)
    feed(memory, "GUILD_DELETE", id="1", unavailable=True)
    later = server(
        1,
        channels=[{"id": "12", "name": "new"}],
        threads=[],
        members=[{"user": person(101, "bob")}],
    )
    feed(memory, "GUILD_CREATE", **later)

    assert not memory.guilds[1].unavailable
    assert set(memory.channels) == {12}
    assert not memory.threads
    assert set(memory.members[1]) == {101}


def test_a_server_that_nobody_knows_is_not_made_up():
    memory = cache.Cache(members=True)
    feed(memory, "GUILD_DELETE", id="1", unavailable=True)
    feed(memory, "GUILD_CREATE", id="2", unavailable=True)
    feed(memory, "GUILD_DELETE", id="3")

    assert not memory.guilds


def test_a_goodbye_forgets_everything_of_the_server():
    memory, alone = full(1, 2), full(2)
    for each in (memory, alone):
        feed(each, "MESSAGE_CREATE", **message(500, guild_id="2"))
        feed(each, "MESSAGE_CREATE", **message(501, guild_id=None))
    feed(memory, "MESSAGE_CREATE", **message(502))
    feed(memory, "GUILD_DELETE", id="1")

    assert everything(memory) == everything(alone)
    assert set(memory.messages) == {500, 501}


def test_ready_forgets_servers_that_the_bot_left_while_it_was_away():
    memory, alone = full(1, 2), full(2)
    ready = {"user": person(9), "session_id": "s"}
    feed(memory, "READY", **ready, guilds=[{"id": "2", "unavailable": True}])

    assert everything(memory) == everything(alone)


def test_ready_of_one_shard_forgets_only_servers_of_that_shard():
    first, second, third = 4 << 22, 5 << 22, 6 << 22
    memory = full(first, second, third)
    ready = {"user": person(9), "session_id": "s", "shard": [0, 2]}
    feed(memory, "READY", **ready, guilds=[{"id": str(third)}])

    assert set(memory.guilds) == {second, third}


# Channels, roles, threads and members


def test_channels_follow_their_events():
    memory = full(1)
    feed(memory, "CHANNEL_CREATE", id="12", name="new", guild_id="1")
    feed(memory, "CHANNEL_UPDATE", id="10", name="lobby", guild_id="1")
    feed(memory, "CHANNEL_DELETE", id="11", name="Talk", guild_id="1")

    assert memory.channels[12].name == "new"
    assert memory.channels[10].name == "lobby"
    assert 11 not in memory.channels
    assert {each.name for each in memory.guilds[1].channels} == {
        "lobby",
        "new",
    }


def test_the_cache_holds_plain_objects_not_events():
    memory = full(1)
    feed(memory, "CHANNEL_UPDATE", id="10", name="lobby", guild_id="1")
    feed(memory, "GUILD_MEMBER_ADD", guild_id="1", user=person(102))

    # The event of a big server also holds all its members.
    assert type(memory.guilds[1]) is models.Guild
    assert type(memory.channels[10]) is models.Channel
    assert type(memory.members[1][102]) is models.Member


def test_roles_follow_their_events():
    memory = full(1)
    role = {"id": "5", "name": "Mod"}
    feed(memory, "GUILD_ROLE_CREATE", guild_id="1", role=role)
    assert memory.guilds[1].roles == (memory.roles[1], memory.roles[5])

    feed(memory, "GUILD_ROLE_UPDATE", guild_id="1", role=role | {"name": "X"})
    assert memory.roles[5].name == memory.guilds[1].roles[1].name == "X"

    feed(memory, "GUILD_ROLE_DELETE", guild_id="1", role_id="5")
    assert 5 not in memory.roles
    assert memory.guilds[1].roles == (memory.roles[1],)


def test_a_deleted_role_leaves_its_members():
    memory = full(1, 2)
    for guild in ("1", "2"):
        feed(
            memory,
            "GUILD_MEMBER_UPDATE",
            guild_id=guild,
            user=person(100),
            roles=["5", "6"],
        )
    feed(memory, "GUILD_ROLE_DELETE", guild_id="1", role_id="5")

    assert memory.members[1][100].roles == (6,)
    assert memory.members[2][100].roles == (5, 6)


def test_members_follow_their_events():
    memory = full(1)
    feed(memory, "GUILD_MEMBER_ADD", guild_id="1", user=person(102, "eve"))
    feed(memory, "GUILD_MEMBER_UPDATE", guild_id="1", user=person(100, "x"))
    feed(memory, "GUILD_MEMBER_REMOVE", guild_id="1", user=person(101))

    assert set(memory.members[1]) == {100, 102}
    assert memory.members[1][100].nick is None  # The nickname is gone.
    assert memory.members[1][100].user.username == "x"


def test_a_change_that_does_not_name_mute_and_deaf_keeps_them():
    # Discord's documentation marks both as optional.
    memory = full(1)
    where = {"guild_id": "1", "user": person(100)}
    feed(memory, "GUILD_MEMBER_UPDATE", **where, mute=True, deaf=False)
    feed(memory, "GUILD_MEMBER_UPDATE", **where, roles=["5"])
    assert memory.members[1][100].roles == (5,)
    assert memory.members[1][100].mute is True
    assert memory.members[1][100].deaf is False

    feed(memory, "GUILD_MEMBER_UPDATE", **where, mute=False)
    assert memory.members[1][100].mute is False

    feed(memory, "GUILD_MEMBER_REMOVE", **where)
    feed(memory, "GUILD_MEMBER_ADD", **where)
    assert memory.members[1][100].mute is None


def test_a_member_of_several_servers_is_kept_for_each():
    memory = full(1, 2)
    feed(memory, "GUILD_MEMBER_REMOVE", guild_id="1", user=person(100))

    assert 100 not in memory.members[1]
    assert memory.members[2][100].nick == "boss"


def test_threads_follow_their_events():
    memory = full(1)
    thread = {"type": 11, "guild_id": "1", "parent_id": "10"}
    feed(memory, "THREAD_CREATE", id="18", name="plans", **thread)
    feed(memory, "THREAD_UPDATE", id="18", name="more plans", **thread)
    assert memory.threads[18].name == "more plans"
    assert 18 not in memory.channels

    feed(memory, "THREAD_DELETE", id="17", **thread)
    assert set(memory.threads) == {18}


def test_an_archived_thread_leaves_until_it_is_back():
    # Discord never tells about old threads, so they would pile up.
    memory = full(1)
    thread = {"id": "17", "type": 11, "guild_id": "1", "parent_id": "10"}
    for archived in (True, False):
        metadata = {"archived": archived, "locked": False}
        feed(memory, "THREAD_UPDATE", **thread, thread_metadata=metadata)

        assert (17 in memory.threads) is not archived


def test_a_thread_sync_replaces_only_what_it_names():
    memory = full(1, 2)
    thread = {"type": 11, "guild_id": "1"}
    feed(memory, "THREAD_CREATE", id="18", parent_id="11", **thread)
    new = {"id": "19", "type": 11, "parent_id": "10"}
    feed(
        memory,
        "THREAD_LIST_SYNC",
        guild_id="1",
        channel_ids=["10"],
        threads=[new],
    )
    assert set(memory.threads) == {18, 19, 27}
    assert memory.threads[19].guild_id == 1

    feed(memory, "THREAD_LIST_SYNC", guild_id="1", threads=[])
    assert set(memory.threads) == {27}


PRIVATE = {"id": "18", "type": 12, "guild_id": "1", "parent_id": "10"}


def test_a_private_thread_leaves_when_the_bot_is_removed_from_it():
    memory = full(1)
    feed(memory, "READY", user=person(9), session_id="s", guilds=[{"id": "1"}])
    feed(memory, "THREAD_CREATE", **PRIVATE)

    feed(
        memory,
        "THREAD_MEMBERS_UPDATE",
        id="18",
        guild_id="1",
        member_count=2,
        removed_member_ids=["100"],
    )
    assert memory.threads[18].member_count == 2

    feed(
        memory,
        "THREAD_MEMBERS_UPDATE",
        id="18",
        guild_id="1",
        member_count=1,
        removed_member_ids=["100", "9"],
    )
    assert set(memory.threads) == {17}


def test_a_public_thread_stays_and_knows_whether_the_bot_is_in_it():
    # Everyone sees a public thread, so more events about it will come.
    memory = full(1)
    feed(memory, "READY", user=person(9), session_id="s", guilds=[{"id": "1"}])
    place = {"id": "17", "guild_id": "1"}
    joined = [
        {"id": "17", "user_id": "100", "flags": 1},
        {"id": "17", "user_id": "9", "flags": 2},
    ]
    feed(
        memory,
        "THREAD_MEMBERS_UPDATE",
        **place,
        member_count=2,
        added_members=joined,
    )
    assert memory.threads[17].member_count == 2
    assert memory.threads[17].member.flags == 2

    feed(memory, "THREAD_MEMBER_UPDATE", **place, user_id="9", flags=4)
    assert type(memory.threads[17].member) is models.ThreadMember
    assert memory.threads[17].member.flags == 4

    feed(
        memory,
        "THREAD_MEMBERS_UPDATE",
        **place,
        member_count=2,
        added_members=joined[:1],
        removed_member_ids=["101"],
    )
    assert memory.threads[17].member.flags == 4

    feed(
        memory,
        "THREAD_MEMBERS_UPDATE",
        **place,
        member_count=1,
        removed_member_ids=["9"],
    )
    assert memory.threads[17].member is None
    assert memory.threads[17].parent_id == 10


def test_a_changed_thread_does_not_forget_that_the_bot_is_in_it():
    # Discord says so when the thread comes, but not when it changes.
    memory = full(1)
    thread = {"id": "18", "type": 11, "guild_id": "1", "parent_id": "10"}
    bot = {"id": "18", "user_id": "9", "flags": 1}
    feed(memory, "THREAD_CREATE", **thread, member=bot)
    feed(memory, "THREAD_UPDATE", **thread, name="new")
    assert memory.threads[18].name == "new"
    assert memory.threads[18].member.user_id == 9

    feed(memory, "THREAD_UPDATE", **thread, member=bot | {"flags": 2})
    assert memory.threads[18].member.flags == 2


def test_a_thread_sync_says_where_the_bot_is():
    memory = full(1)
    threads = [{"id": "18", "type": 11}, {"id": "19", "type": 11}]
    feed(
        memory,
        "THREAD_LIST_SYNC",
        guild_id="1",
        threads=threads,
        members=[{"id": "19", "user_id": "9", "flags": 1}],
    )
    assert memory.threads[18].member is None
    assert memory.threads[19].member.user_id == 9


def test_emojis_and_stickers_of_a_server_follow_their_events():
    memory = full(1, 2)
    emojis = [{"id": "7", "name": "ant"}, {"id": "8", "name": "bee"}]
    stickers = [{"id": "9", "name": "wave", "type": 2}]
    feed(memory, "GUILD_EMOJIS_UPDATE", guild_id="1", emojis=emojis)
    feed(memory, "GUILD_STICKERS_UPDATE", guild_id="1", stickers=stickers)
    assert [each.name for each in memory.guilds[1].emojis] == ["ant", "bee"]
    assert [each.name for each in memory.guilds[1].stickers] == ["wave"]
    assert memory.guilds[1].name == "server 1"
    assert memory.guilds[1].channels == full(1).guilds[1].channels

    feed(memory, "GUILD_EMOJIS_UPDATE", guild_id="1", emojis=[])
    assert not memory.guilds[1].emojis
    assert memory.guilds[1].stickers
    assert not memory.guilds[2].stickers


def test_people_that_the_bot_asked_for_join_the_others():
    memory = full(1)
    for index, number in enumerate((101, 102)):
        feed(
            memory,
            "GUILD_MEMBERS_CHUNK",
            guild_id="1",
            members=[{"user": person(number, "eve"), "roles": ["5"]}],
            chunk_index=index,
            chunk_count=2,
        )

    assert set(memory.members[1]) == {100, 101, 102}
    assert memory.members[1][100].nick == "boss"
    assert memory.members[1][101].user.username == "eve"
    assert memory.members[1][102].roles == (5,)


def test_a_new_name_of_the_bot_shows_in_every_server():
    memory = full(1, 2)
    feed(memory, "GUILD_MEMBER_ADD", guild_id="2", user=person(9), nick="b")
    feed(memory, "USER_UPDATE", **person(9, "robot"))
    feed(memory, "USER_UPDATE", **person(100, "robot"))

    assert memory.members[2][9].user.username == "robot"
    assert memory.members[2][9].nick == "b"
    assert type(memory.members[2][9].user) is models.User
    assert 9 not in memory.members[1]
    assert memory.members[1][100].user.username == "robot"
    assert memory.members[2][100].nick == "boss"


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("CHANNEL_DELETE", {}),
        # The bot may no longer see the channel, nor its threads.
        ("CHANNEL_UPDATE", {"flags": 1 << 17}),
    ],
)
def test_threads_leave_with_their_channel(name, change):
    memory = full(1, 2)
    feed(memory, name, id="11", guild_id="1", **change)
    assert set(memory.threads) == {17, 27}

    feed(memory, name, id="10", guild_id="1", **change)
    assert set(memory.threads) == {27}


# Messages


def test_messages_follow_their_events():
    memory = full(1)
    for number in range(500, 505):
        feed(memory, "MESSAGE_CREATE", **message(number))
    feed(memory, "MESSAGE_UPDATE", **message(500, content="changed"))
    feed(memory, "MESSAGE_DELETE", id="501", channel_id="10")
    feed(memory, "MESSAGE_DELETE_BULK", ids=["502", "9"], channel_id="10")

    assert set(memory.messages) == {500, 503, 504}
    assert memory.messages[500].content == "changed"
    assert memory.messages[500].guild_id == 1


def test_only_the_newest_messages_stay():
    memory = full(messages=3)
    for number in range(500, 510):
        feed(memory, "MESSAGE_CREATE", **message(number))
        # An edit does not make a message new again.
        feed(memory, "MESSAGE_UPDATE", **message(max(number - 2, 500)))

    assert list(memory.messages) == [507, 508, 509]


def test_an_edit_of_a_message_that_is_not_kept_changes_nothing():
    memory = full(messages=1)
    feed(memory, "MESSAGE_CREATE", **message(500))
    feed(memory, "MESSAGE_UPDATE", **message(3, content="old"))

    assert set(memory.messages) == {500}


@pytest.mark.parametrize("name", ["CHANNEL_DELETE", "THREAD_DELETE"])
def test_messages_leave_with_their_channel(name):
    memory = full(1)
    feed(memory, "MESSAGE_CREATE", **message(500))
    feed(memory, "MESSAGE_CREATE", **message(501, channel_id="11"))
    feed(memory, name, id="10", type=0, guild_id="1")

    assert set(memory.messages) == {501}


# What was chosen


SWITCHES = {
    "channels": True,
    "roles": True,
    "threads": True,
    "members": True,
    "messages": 5,
}


@pytest.mark.parametrize("name", SWITCHES)
def test_it_keeps_only_what_was_chosen(name):
    off = {key: type(value)(0) for key, value in SWITCHES.items()}
    memory = cache.Cache(**(off | {name: SWITCHES[name]}))
    feed(memory, "GUILD_CREATE", **server(1))
    feed(memory, "MESSAGE_CREATE", **message(500))
    feed(memory, "CHANNEL_UPDATE", id="10", name="lobby", guild_id="1")

    assert getattr(memory, name)
    assert memory.guilds[1].name == "server 1"
    assert bool(memory.guilds[1].channels) == (name == "channels")
    assert bool(memory.guilds[1].roles) == (name == "roles")
    for other in SWITCHES.keys() - {name}:
        with pytest.raises(errors.NotCachedError, match=rf"Cache\({other}="):
            getattr(memory, other)


def test_without_a_choice_it_keeps_no_people_and_no_messages():
    memory = cache.Cache()

    assert not memory.guilds
    assert not memory.channels
    assert not memory.roles
    assert not memory.threads
    for name in ("members", "messages"):
        with pytest.raises(errors.NotCachedError):
            getattr(memory, name)


@pytest.mark.parametrize("messages", [-1, True])
def test_the_number_of_messages_must_be_a_number(messages):
    with pytest.raises(ValueError, match="how many messages"):
        cache.Cache(messages=messages)


def test_nobody_can_change_what_it_keeps():
    memory = full(1)
    for table in (memory.guilds, memory.channels, memory.members[1]):
        with pytest.raises(TypeError):
            table[5] = None
        with pytest.raises(AttributeError):
            table.clear()


# Strange orders


def test_events_of_an_unknown_server_do_no_harm():
    memory = full()
    feed(memory, "CHANNEL_CREATE", id="10", name="a", guild_id="1")
    feed(memory, "CHANNEL_DELETE", id="11", guild_id="1")
    feed(memory, "GUILD_ROLE_DELETE", guild_id="1", role_id="5")
    feed(memory, "GUILD_MEMBER_REMOVE", guild_id="1", user=person(5))
    feed(memory, "GUILD_MEMBER_ADD", guild_id="1", user=person(6))
    feed(memory, "THREAD_DELETE", id="17", guild_id="1")
    assert not memory.guilds
    assert memory.channels[10].name == "a"
    assert set(memory.members[1]) == {6}

    # When the server is gone, they are gone as well.
    feed(memory, "GUILD_DELETE", id="1")
    assert everything(memory) == everything(full())


def test_events_without_a_server_do_no_harm():
    memory = full(1)
    before = everything(memory)
    for name in ("CHANNEL_CREATE", "CHANNEL_UPDATE", "CHANNEL_DELETE"):
        feed(memory, name, id="10", type=1)
    for name in ("THREAD_CREATE", "THREAD_UPDATE", "THREAD_DELETE"):
        feed(memory, name, id="17")
    feed(memory, "GUILD_MEMBER_ADD", guild_id="1")
    feed(memory, "GUILD_MEMBER_REMOVE", guild_id="1")
    feed(memory, "BRAND_NEW", id="1")

    assert everything(memory) == before


def test_news_about_what_is_not_here_makes_nothing_up():
    memory = full(1)
    before = everything(memory)
    where = {"id": "99", "guild_id": "1"}
    feed(memory, "THREAD_MEMBER_UPDATE", **where, user_id="9")
    feed(memory, "THREAD_MEMBERS_UPDATE", **where, member_count=1)
    feed(memory, "GUILD_EMOJIS_UPDATE", guild_id="5", emojis=[])
    feed(memory, "GUILD_STICKERS_UPDATE", guild_id="5", stickers=[])
    feed(memory, "USER_UPDATE", **person(9))

    assert everything(memory) == before


def random_event(chance: random.Random) -> events.Event:
    """Makes any event about three small servers."""
    guild = str(chance.randint(1, 3))
    channel = {"id": guild + chance.choice("01234"), "guild_id": guild}
    thread = channel | {
        "parent_id": guild + chance.choice("01234"),
        "type": chance.choice((11, 12)),
    }
    role = {"id": guild + chance.choice("56"), "name": "r"}
    member = {
        "guild_id": guild,
        "user": person(chance.randint(100, 103)),
        "roles": [role["id"]],
    }
    note = message(
        chance.randint(500, 520), channel_id=channel["id"], guild_id=guild
    )
    metadata = {"archived": chance.random() < 0.3}
    in_thread = {"id": channel["id"], "guild_id": guild}
    someone = str(chance.randint(100, 103))
    return read(
        *chance.choice(
            [
                ("GUILD_CREATE", server(int(guild))),
                ("GUILD_UPDATE", {"id": guild, "roles": [role]}),
                ("GUILD_DELETE", {"id": guild}),
                ("GUILD_DELETE", {"id": guild, "unavailable": True}),
                ("CHANNEL_CREATE", channel),
                ("CHANNEL_UPDATE", channel | {"name": "x"}),
                ("CHANNEL_DELETE", channel),
                ("THREAD_CREATE", thread),
                ("THREAD_UPDATE", thread | {"thread_metadata": metadata}),
                ("THREAD_DELETE", thread),
                ("THREAD_LIST_SYNC", {"guild_id": guild, "threads": []}),
                ("THREAD_MEMBER_UPDATE", in_thread | {"user_id": "100"}),
                (
                    "THREAD_MEMBERS_UPDATE",
                    in_thread
                    | {
                        "member_count": chance.randint(0, 50),
                        "added_members": [{"user_id": someone}],
                    },
                ),
                (
                    "THREAD_MEMBERS_UPDATE",
                    in_thread | {"removed_member_ids": [someone]},
                ),
                (
                    "READY",
                    {
                        "user": person(100),
                        "session_id": "s",
                        "guilds": [{"id": "1"}, {"id": "2"}],
                    },
                ),
                ("USER_UPDATE", person(100, f"name {someone}")),
                ("GUILD_EMOJIS_UPDATE", {"guild_id": guild, "emojis": [role]}),
                (
                    "GUILD_STICKERS_UPDATE",
                    {"guild_id": guild, "stickers": [role]},
                ),
                (
                    "GUILD_MEMBERS_CHUNK",
                    {
                        "guild_id": guild,
                        "members": [member],
                        "chunk_index": 0,
                        "chunk_count": 1,
                    },
                ),
                ("GUILD_ROLE_CREATE", {"guild_id": guild, "role": role}),
                ("GUILD_ROLE_UPDATE", {"guild_id": guild, "role": role}),
                (
                    "GUILD_ROLE_DELETE",
                    {"guild_id": guild, "role_id": role["id"]},
                ),
                ("GUILD_MEMBER_ADD", member),
                ("GUILD_MEMBER_UPDATE", member | {"nick": "x"}),
                ("GUILD_MEMBER_REMOVE", member),
                ("MESSAGE_CREATE", note),
                ("MESSAGE_UPDATE", note | {"content": "x"}),
                ("MESSAGE_DELETE", note),
                (
                    "MESSAGE_DELETE_BULK",
                    {"ids": [note["id"]], "channel_id": channel["id"]},
                ),
            ]
        )
    )


@pytest.mark.parametrize("seed", range(20))
def test_any_order_of_events_leaves_no_contradiction(seed):
    chance = random.Random(seed)
    memory = full(messages=10)
    for _ in range(300):
        memory.feed(random_event(chance))

        for number, guild in memory.guilds.items():
            channels = [
                each
                for each in memory.channels.values()
                if each.guild_id == number
            ]
            assert sorted(each.id for each in guild.channels) == sorted(
                each.id for each in channels
            )
            assert all(memory.channels[c.id] is c for c in guild.channels)
            assert all(memory.roles[r.id] is r for r in guild.roles)
        assert len(memory.messages) <= 10

    for number in range(1, 4):
        feed(memory, "GUILD_DELETE", id=str(number))
    assert everything(memory) == everything(full())


# As a listener


async def test_a_dispatcher_feeds_it_in_order():
    memory, by_hand = full(), full()
    dispatcher = listeners.Dispatcher()
    remove = dispatcher.add_listener(memory)
    chance = random.Random(1)
    for _ in range(100):
        for _ in range(10):
            event = random_event(chance)
            dispatcher.dispatch(event)
            by_hand.feed(event)
        await dispatcher.finish()
        assert everything(memory) == everything(by_hand)
    assert memory.messages

    remove()
    dispatcher.dispatch(read("GUILD_CREATE", server(9)))
    await dispatcher.finish()
    assert 9 not in memory.guilds


async def test_later_listeners_see_the_new_state():
    memory = cache.Cache()
    seen = []
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(memory)

    @dispatcher.listen(events.ChannelUpdate)
    async def look(event: events.ChannelUpdate) -> None:
        seen.append(memory.channels[event.id].name)

    dispatcher.dispatch(read("GUILD_CREATE", server(1)))
    dispatcher.dispatch(
        read("CHANNEL_UPDATE", {"id": "10", "name": "x", "guild_id": "1"})
    )
    await dispatcher.finish()

    assert seen == ["x"]


@pytest.mark.parametrize("name", SWITCHES)
async def test_each_part_hears_all_that_it_needs(name):
    def only() -> cache.Cache:
        off = {key: type(value)(0) for key, value in SWITCHES.items()}
        return cache.Cache(**(off | {name: SWITCHES[name]}))

    memory, by_hand = only(), only()
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(memory)
    chance = random.Random(2)
    for _ in range(2_000):
        event = random_event(chance)
        dispatcher.dispatch(event)
        by_hand.feed(event)
        await dispatcher.finish()
        ours, theirs = getattr(memory, name), getattr(by_hand, name)
        assert written(ours) == written(theirs), event


async def test_a_cache_of_your_own_can_hear_more():
    class Counting(cache.Cache):
        """Also counts joins."""

        joined = 0

        @listeners.listen(events.GuildMemberAdd)
        async def count(self, event: events.GuildMemberAdd) -> None:
            assert event.guild_id
            self.joined += 1

    memory = Counting(members=True)
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(memory)
    join = {"guild_id": "1", "user": person(5)}
    dispatcher.dispatch(read("GUILD_MEMBER_ADD", join))
    await dispatcher.finish()

    assert memory.joined == 1
    assert 5 in memory.members[1]


async def test_it_hears_only_what_it_needs():
    few = cache.Cache(channels=False, roles=False, threads=False)

    heard = {kind for kind, _ in few.provide_handlers()}

    assert heard == {
        events.Ready,
        events.GuildCreate,
        events.GuildUpdate,
        events.GuildDelete,
        events.GuildEmojisUpdate,
        events.GuildStickersUpdate,
    }
    every = {kind for kind, _ in full().provide_handlers()}
    # Each one is an event of its own, so nothing is heard twice.
    assert every <= set(events.KINDS.values())
    assert events.MessageCreate in every


async def test_it_follows_a_gateway_loop_without_a_bot():
    memory = cache.Cache()
    async with (
        asyncio.timeout(5),
        fake_discord.FakeGateway() as discord,
        gateway.GatewayClient(
            discord.token, intents=intents.Intents.GUILDS, url=discord.url
        ) as client,
    ):
        await discord.send("GUILD_CREATE", server(1))
        await discord.send("GUILD_DELETE", {"id": "1", "unavailable": True})
        await discord.send("LAST")
        async for event in client:
            memory.feed(event)
            if isinstance(event, events.UnknownEvent):
                break

    assert memory.guilds[1].unavailable
    assert memory.channels[10].name == "general"
