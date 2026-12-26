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


# What people use. The data follows the examples in Discord's documentation.

USED = {
    "id": "786008729715212338",
    "application_id": "775799577604522054",
    "type": 2,
    "token": "A_UNIQUE_TOKEN",
    "data": {
        "id": "771825006014889984",
        "name": "permissions",
        "type": 1,
        "options": [
            {
                "name": "user",
                "type": 2,
                "options": [
                    {
                        "name": "get",
                        "type": 1,
                        "options": [
                            {"name": "user", "type": 6, "value": "53908232"},
                            {"name": "limit", "type": 4, "value": 1.0},
                        ],
                    }
                ],
            }
        ],
        "resolved": {
            "users": {"53908232": {"id": "53908232", "username": "Mason"}},
            "members": {"53908232": {"roles": [], "permissions": "8"}},
        },
    },
    "guild_id": "290926798626357999",
    "member": {
        "user": {"id": "53908232506183680", "username": "Mason"},
        "permissions": "2147483647",
    },
}


def used(**changes: object) -> events.InteractionCreate:
    event = read("INTERACTION_CREATE", USED | changes)
    assert isinstance(event, events.InteractionCreate)
    return event


def test_a_command_in_a_group_is_easy_to_read() -> None:
    event = used()

    assert event.type is models.InteractionType.APPLICATION_COMMAND
    assert event.data.path == ("permissions", "user", "get")
    assert [each.name for each in event.data.inputs] == ["user", "limit"]
    assert event.data.inputs[0].value == "53908232"
    assert event.data.resolved.users[models.Snowflake(53908232)].username == (
        "Mason"
    )
    assert event.person.username == "Mason"


def test_the_token_of_an_interaction_is_hidden() -> None:
    event = used()

    assert event.token.reveal() == "A_UNIQUE_TOKEN"
    assert "A_UNIQUE_TOKEN" not in repr(event)
    assert "A_UNIQUE_TOKEN" not in str(list(event.__rich_repr__()))


def test_the_person_is_there_in_a_direct_message_too() -> None:
    event = used(member=None, user={"id": "7", "username": "ada"})

    assert event.person.id == 7
    with pytest.raises(errors.DecodeError, match="names no person"):
        _ = used(member=None).person


def test_a_form_and_a_click_are_easy_to_read() -> None:
    form = used(
        type=5,
        data={
            "custom_id": "bug",
            "components": [
                {
                    "type": 18,
                    "id": 1,
                    "component": {
                        "type": 3,
                        "id": 2,
                        "custom_id": "kind",
                        "values": ["ant"],
                    },
                },
                {
                    "type": 1,
                    "components": [
                        {"type": 4, "custom_id": "text", "value": "It bit me"}
                    ],
                },
            ],
        },
    )
    click = used(type=3, data={"custom_id": "a", "component_type": 2})

    assert form.data.custom_id == "bug"
    assert form.data.fields["kind"].values == ("ant",)
    assert form.data.fields["text"].value == "It bit me"
    assert click.data.custom_id == "a"
    assert click.data.values == ()


def test_a_new_kind_of_interaction_does_not_raise() -> None:
    event = used(type=99, data={"options": [{"name": "x", "type": 99}]})

    assert event.type == 99
    assert event.data.inputs[0].type == 99
