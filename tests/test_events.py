"""Every event has a class, and no event can break the reader."""

import inspect
import typing

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models

MESSAGE = {
    "id": "300",
    "channel_id": "200",
    "guild_id": "1",
    "author": {"id": "100", "username": "ada"},
    "content": "hi",
}


def read(name: str, value: object) -> events.Event:
    return events.decode(name, msgspec.json.encode(value))


def test_a_message_is_a_typed_event() -> None:
    event = read("MESSAGE_CREATE", MESSAGE | {"brand_new": 1})

    assert isinstance(event, events.MessageCreate)
    assert isinstance(event, models.Message)
    assert event.author.username == "ada"
    assert event.guild_id == 1


def test_the_example_from_the_docs() -> None:
    event = events.decode("MESSAGE_DELETE", b'{"id": "1", "channel_id": "2"}')

    assert isinstance(event, events.MessageDelete)
    assert event.channel_id == 2
    assert event.guild_id is None


def test_an_unknown_event_is_kept_and_its_data_is_hidden() -> None:
    event = events.decode("BRAND_NEW", b'{"token": "real-token"}')

    assert isinstance(event, events.UnknownEvent)
    assert event.name == "BRAND_NEW"
    assert event.data == b'{"token": "real-token"}'
    assert "real-token" not in repr(event)
    assert "real-token" not in str(list(event.__rich_repr__()))


def test_a_known_event_that_does_not_fit_is_a_decode_error() -> None:
    with pytest.raises(errors.DecodeError, match="MessageDelete"):
        read("MESSAGE_DELETE", {"id": "1"})


def test_events_without_data_load() -> None:
    assert isinstance(read("RESUMED", None), events.Resumed)
    assert isinstance(read("RESUMED", {"_trace": []}), events.Resumed)


def test_an_outage_is_not_a_goodbye() -> None:
    outage = read("GUILD_DELETE", {"id": "1", "unavailable": True})
    goodbye = read("GUILD_DELETE", {"id": "1"})

    assert isinstance(outage, events.GuildDelete)
    assert isinstance(goodbye, events.GuildDelete)
    assert outage.is_outage
    assert not goodbye.is_outage


def test_the_name_comes_from_the_class() -> None:
    assert events.KINDS["MESSAGE_CREATE"] is events.MessageCreate
    assert events.KINDS["GUILD_MEMBER_ADD"] is events.GuildMemberAdd
    assert events.name_of(events.VoiceServerUpdate) == "VOICE_SERVER_UPDATE"


def all_groups() -> list[type[events.Event]]:
    return [
        kind
        for _, kind in inspect.getmembers(events, inspect.isclass)
        if issubclass(kind, events.Event)
        and not issubclass(kind, msgspec.Struct)
    ]


@pytest.mark.parametrize("group", all_groups())
def test_every_member_keeps_the_promise_of_its_group(group) -> None:
    # A group is a plain class, so no type checker compares its fields
    # with those of the events below it.
    promised = set(typing.get_type_hints(group))
    for kind in events.KINDS.values():
        if issubclass(kind, group):
            missing = promised - set(kind.__struct_fields__)
            assert not missing, f"{kind.__name__} lacks {missing}"


def test_every_public_event_can_arrive() -> None:
    public = {
        kind
        for _, kind in inspect.getmembers(events, inspect.isclass)
        if issubclass(kind, events.Event) and issubclass(kind, msgspec.Struct)
    }
    assert public - set(events.KINDS.values()) == {events.UnknownEvent}
