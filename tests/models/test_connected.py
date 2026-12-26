"""An object from Discord remembers its client, and nobody can see it."""

import asyncio
import copy
import gc
import pickle
import sys
import threading
import weakref

import msgspec
import pytest

from events import test_every_event
from models import recorder
from phobos import errors
from phobos import events
from phobos import models

MEMBER = {
    "user": {"id": "7", "username": "ada"},
    "roles": ["5"],
    "joined_at": "2026-12-26T00:00:00+00:00",
}


@pytest.fixture
def role(client) -> models.Role:
    return models.decode(
        b'{"id": "5", "name": "Mods"}',
        models.Role,
        client=client,
        guild_id=100,
    )


async def test_an_object_from_discord_can_act(role, client) -> None:
    await role.delete(reason="old")

    assert client.last == ("delete_guild_role", 100, 5, {"reason": "old"})


# Errors.


async def test_an_object_without_a_client_says_how_to_get_one() -> None:
    with pytest.raises(errors.NotConnectedError) as caught:
        await models.Role(id=5).edit(name="x")

    text = str(caught.value)
    assert text.startswith("This Role has no client, so Role.edit() ")
    assert "from an event" in text
    assert "models.connect(thing, rest)" in text
    assert "unless models.replace made it" in text


async def test_an_object_without_a_server_says_how_to_name_it(client) -> None:
    role = models.connect(models.Role(id=5), client)

    with pytest.raises(errors.NotConnectedError) as caught:
        await role.edit(name="x")

    text = str(caught.value)
    assert text.startswith("This Role does not know its server, so Role.edit")
    assert "guild_id=" in text


async def test_an_error_names_the_method_that_somebody_called() -> None:
    # `send` asks for the channel first, but nobody called that.
    user = models.User(id=7, username="ada")
    channel = models.Channel(id=3)

    with pytest.raises(errors.NotConnectedError, match=r"User\.send\(\)"):
        await user.send("x")
    with pytest.raises(errors.NotConnectedError, match=r"Channel\.history"):
        channel.history()


async def test_a_member_of_nobody_says_what_is_missing(client) -> None:
    member = models.connect(models.Member(), client, guild_id=100)
    guild = models.connect(models.Guild(id=100), client)

    with pytest.raises(errors.NotConnectedError, match="without `user`"):
        await member.kick()
    with pytest.raises(errors.NotConnectedError, match="without `user`"):
        await guild.kick(member)


@pytest.mark.parametrize("thing", [[models.Role(id=5)], {}, "role", None])
def test_only_an_object_can_be_connected(thing, client) -> None:
    with pytest.raises(ValueError, match="for each object"):
        models.connect(thing, client)


# Nobody can see the client.


@pytest.mark.parametrize("name", sorted(test_every_event.NAMES))
def test_no_event_shows_that_it_can_act(name, client) -> None:
    raw = msgspec.json.encode(test_every_event.FULL[name])
    plain = events.decode(name, raw)
    event = events.decode(name, raw, client=client)

    assert event == plain
    assert repr(event) == repr(plain)
    assert models.encode(event) == models.encode(plain)
    assert msgspec.structs.asdict(event) == msgspec.structs.asdict(plain)
    assert list(event.__rich_repr__()) == list(plain.__rich_repr__())
    assert event.__struct_fields__ == plain.__struct_fields__
    if isinstance(event, models.Unique):
        assert hash(event) == hash(plain)


@pytest.mark.parametrize("name", sorted(test_every_event.NAMES))
def test_every_event_can_be_connected_again(name, client) -> None:
    event = test_every_event.full(name)

    copied = models.connect(event, client, guild_id=1)

    assert type(copied) is type(event)
    assert models.encode(copied) == models.encode(event)


def test_nobody_can_change_an_object_or_its_client(role) -> None:
    with pytest.raises(AttributeError):
        role.name = "x"
    with pytest.raises(AttributeError):
        role._origin = None
    with pytest.raises(AttributeError):
        role.guild_id = 5
    assert not hasattr(role, "__dict__")


# Copies.


async def test_a_changed_copy_can_still_act(role, client) -> None:
    copied = models.replace(role, name="x")

    assert (copied.name, role.name) == ("x", "Mods")
    await copied.delete()
    assert client.last == ("delete_guild_role", 100, 5)


def test_replace_keeps_an_object_without_a_client_as_it_is() -> None:
    copied = models.replace(models.Role(id=5), name="x")

    assert copied.name == "x"
    assert copied.guild_id is None


async def test_a_member_in_an_event_becomes_one_that_can_act(client) -> None:
    raw = msgspec.json.encode(MEMBER | {"guild_id": "100"})
    event = events.decode("GUILD_MEMBER_ADD", raw, client=client)

    member = models.copy_as(models.Member, event)

    assert type(member) is models.Member
    await member.kick()
    assert client.last == ("remove_guild_member", 100, 7)


@pytest.mark.parametrize(
    "duplicate",
    [
        copy.copy,
        copy.deepcopy,
        lambda thing: msgspec.structs.replace(thing, name="Mods"),
        lambda thing: pickle.loads(pickle.dumps(thing)),
    ],
    ids=["copy", "deepcopy", "msgspec", "pickle"],
)
async def test_any_other_copy_is_loud_and_has_no_client(
    duplicate, role
) -> None:
    copied = duplicate(role)

    assert copied == role
    assert copied.name == "Mods"
    assert copied.guild_id is None
    with pytest.raises(errors.NotConnectedError, match="has no client"):
        await copied.delete()


async def test_an_object_that_a_program_makes_has_no_client(client) -> None:
    # Even while Phobos reads JSON for somebody else.
    models.decode(b'{"id": "1"}', models.Role, client=client, guild_id=1)

    with pytest.raises(errors.NotConnectedError):
        await models.Role(id=5).delete()


def test_json_that_does_not_fit_leaves_nothing_behind(client) -> None:
    with pytest.raises(errors.DecodeError):
        models.decode(b'{"id": []}', models.Role, client=client, guild_id=1)

    assert models.decode(b'{"id": "5"}', models.Role).guild_id is None


# Several clients.


async def test_two_clients_never_share_an_object() -> None:
    first, second = recorder.Recorder(), recorder.Recorder()
    one = models.decode(b'{"id": "1"}', models.Guild, client=first)
    two = models.decode(b'{"id": "2"}', models.Guild, client=second)

    await one.leave()
    await two.leave()

    assert first.calls == [("leave_guild", (1,), {})]
    assert second.calls == [("leave_guild", (2,), {})]


def test_two_threads_read_at_the_same_time() -> None:
    wrong: list[object] = []
    start = threading.Barrier(4)

    def read(guild_id: int) -> None:
        client = recorder.Recorder()
        raw = msgspec.json.encode(
            {
                "id": f"{guild_id}",
                "roles": [{"id": f"{number}"} for number in range(200)],
            }
        )
        start.wait(10)
        for _ in range(100):
            guild = models.decode(raw, models.Guild, client=client)
            wrong.extend(
                role
                for role in guild.roles
                if role.guild_id != guild_id or role._client is not client
            )

    threads = [
        threading.Thread(target=read, args=(guild_id,))
        for guild_id in range(1, 5)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert wrong == []


async def test_two_tasks_read_at_the_same_time() -> None:
    async def read(guild_id: int) -> set[int | None]:
        raw = b'{"id": "5"}'
        found = set[int | None]()
        for _ in range(50):
            role = models.decode(raw, models.Role, guild_id=guild_id)
            await asyncio.sleep(0)
            found.add(role.guild_id)
        return found

    assert await asyncio.gather(read(1), read(2)) == [{1}, {2}]


# Memory.


def test_a_client_is_free_when_nobody_needs_its_objects(role) -> None:
    client = recorder.Recorder()
    raw = msgspec.json.encode([MEMBER] * 3)
    members = models.decode(raw, list[models.Member], client=client)
    seen = weakref.ref(client)

    del client
    gc.collect()
    assert seen() is not None  # Its objects can still act.

    del members
    gc.collect()
    assert seen() is None


def test_an_object_grows_by_at_most_16_bytes(role) -> None:
    fields = [
        (field.name, field.type, field.default)
        for field in msgspec.structs.fields(models.Role)
        if field.name != "id"
    ]
    plain = msgspec.defstruct(
        "Plain", [("id", int), *fields], frozen=True, kw_only=True
    )

    assert sys.getsizeof(role) - sys.getsizeof(plain(id=5)) <= 16
