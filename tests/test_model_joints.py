"""What the models and events add where Discord leaves something out."""

import json

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import models


def decode(name: str, data: object) -> events.Event:
    return events.decode(name, msgspec.json.encode(data))


def test_the_member_of_a_message_knows_who_it_is():
    message = {
        "id": "1",
        "channel_id": "2",
        "guild_id": "3",
        "author": {"id": "4", "username": "ada", "global_name": "Ada"},
        "member": {"roles": ["5"]},  # Discord leaves out the person here.
    }
    for name in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
        event = decode(name, message)
        assert isinstance(event, events.MessageCreate | events.MessageUpdate)
        assert event.member is not None
        assert event.member.user is event.author
        assert event.member.display_name == "Ada"
        assert event.member.mention == "<@4>"
        assert event.member.roles == (5,)


def test_a_message_without_a_member_has_none():
    message = models.decode(
        b'{"id": "1", "channel_id": "2", "author": {"id": "4"}}',
        models.Message,
    )
    assert message.member is None


def test_picked_members_know_who_they_are():
    raw = {
        "users": {"4": {"id": "4", "username": "ada"}},
        "members": {"4": {"nick": None}, "6": {"nick": "nobody else"}},
    }
    resolved = models.convert(raw, models.Resolved)
    assert resolved.members[models.Snowflake(4)].display_name == "ada"
    lonely = resolved.members[models.Snowflake(6)]
    assert (lonely.user, lonely.display_name) == (None, "nobody else")


GUILD = {
    "id": "1",
    "name": "Test",
    "joined_at": "2026-12-26T10:00:00+00:00",
    "large": False,
    "member_count": 2,
    "members": [{"user": {"id": "9"}}],
    "channels": [{"id": "2", "type": 2}],
    "threads": [{"id": "3", "type": 11, "parent_id": "2"}],
    "voice_states": [{"channel_id": "2", "user_id": "9"}],
    "presences": [{"user": {"id": "9"}, "status": "online"}],
    "stage_instances": [],
    "guild_scheduled_events": [{"id": "7"}],
    "soundboard_sounds": [{"sound_id": "8"}],
}


def test_a_new_server_brings_everything_in_it():
    event = decode("GUILD_CREATE", GUILD)
    assert isinstance(event, events.GuildCreate)
    assert event.joined_at is not None
    assert (event.large, event.member_count) == (False, 2)
    assert event.threads[0].parent_id == 2
    assert event.voice_states[0].user_id == 9
    assert event.presences[0].status is models.Status.ONLINE
    assert event.guild_scheduled_events[0].id == 7
    assert event.soundboard_sounds[0].sound_id == 8


def test_a_server_from_a_call_does_not_claim_to_be_empty():
    names = models.Guild.__struct_fields__
    extra = {"members", "member_count", "presences", "voice_states", "threads"}
    assert not extra & set(names)


# Discord does not check what games write into a presence.
STRANGE = {
    "party": {"size": [1]},
    "buttons": None,
    "timestamps": {"start": 1.5},
    "flags": "none",
    "name": {"no": "text"},
}


@pytest.mark.parametrize("field", STRANGE)
def test_a_strange_activity_does_not_hide_a_server(field, caplog):
    strange = {"name": "Odd", "type": 0, field: STRANGE[field]}
    good = {"name": "Chess", "type": 0}
    person = {"user": {"id": "9"}, "activities": [strange, good]}
    quiet = {"user": {"id": "10"}, "status": "idle"}
    event = decode("GUILD_CREATE", {**GUILD, "presences": [person, quiet]})
    assert isinstance(event, events.GuildCreate)
    assert event.name == "Test"
    assert [each.name for each in event.presences[0].activities] == ["Chess"]
    assert event.presences[1].status is models.Status.IDLE
    assert "Odd" not in caplog.text


def test_a_presence_of_nonsense_is_left_out():
    presences = [5, {"status": "online"}, {"user": {"id": "9", "bot": "?"}}]
    event = decode("GUILD_CREATE", {**GUILD, "presences": presences})
    assert isinstance(event, events.GuildCreate)
    # The last one has an ID, and the rest of its person is unreadable.
    assert [each.user.id for each in event.presences] == [9]


def test_a_mistake_elsewhere_still_raises():
    with pytest.raises(errors.DecodeError, match="name"):
        decode("GUILD_CREATE", {**GUILD, "name": 5, "presences": [5]})


def test_a_voice_state_event_is_a_voice_state():
    event = decode(
        "VOICE_STATE_UPDATE",
        {"user_id": "1", "session_id": "a", "channel_id": None, "deaf": True},
    )
    assert isinstance(event, models.VoiceState)
    assert isinstance(event, events.VoiceStateUpdate)
    assert (event.session_id, event.channel_id) == ("a", None)
    assert event.is_deafened


def test_ready_tells_the_version_the_shard_and_the_app():
    event = decode(
        "READY",
        {
            "v": 10,
            "user": {"id": "1"},
            "session_id": "a",
            "shard": [1, 4],
            "application": {"id": "5", "flags": 0},
        },
    )
    assert isinstance(event, events.Ready)
    assert (event.version, event.shard) == (10, (1, 4))
    assert event.application is not None
    assert event.application.id == 5


def test_an_interaction_says_where_and_for_whom_it_was_installed():
    event = decode(
        "INTERACTION_CREATE",
        {
            "id": "1",
            "application_id": "2",
            "type": 2,
            "token": "hidden",
            "version": 1,
            "user": {"id": "3"},
            "locale": "de",
            "guild_locale": "en-US",
            "context": 1,
            "authorizing_integration_owners": {"0": "0", "1": "3"},
            "entitlements": [{"id": "4"}],
            "attachment_size_limit": 524288000,
        },
    )
    assert isinstance(event, events.InteractionCreate)
    assert event.locale is models.Locale.GERMAN
    assert event.guild_locale is models.Locale.ENGLISH_US
    assert event.context is models.InteractionContextType.BOT_DM
    owners = event.authorizing_integration_owners
    assert owners[models.ApplicationIntegrationType.USER_INSTALL] == 3
    assert event.entitlements[0].id == 4
    assert event.attachment_size_limit == 524_288_000
    assert "hidden" not in json.dumps(repr(event))
