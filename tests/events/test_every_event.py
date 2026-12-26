"""Each of Discord's 79 events has a class that loses nothing."""

from collections.abc import Iterator
import datetime
import inspect
import json

import msgspec
import pytest

from phobos import errors
from phobos import events
from phobos import listeners
from phobos import models

# The table "Receive Events" in Discord's documentation, without Hello,
# Reconnect and Invalid Session. Those belong to the connection.
NAMES = frozenset(
    """
    READY RESUMED RATE_LIMITED
    APPLICATION_COMMAND_PERMISSIONS_UPDATE
    AUTO_MODERATION_RULE_CREATE AUTO_MODERATION_RULE_UPDATE
    AUTO_MODERATION_RULE_DELETE AUTO_MODERATION_ACTION_EXECUTION
    CHANNEL_CREATE CHANNEL_UPDATE CHANNEL_DELETE CHANNEL_INFO
    CHANNEL_PINS_UPDATE
    VOICE_CHANNEL_STATUS_UPDATE VOICE_CHANNEL_START_TIME_UPDATE
    THREAD_CREATE THREAD_UPDATE THREAD_DELETE THREAD_LIST_SYNC
    THREAD_MEMBER_UPDATE THREAD_MEMBERS_UPDATE
    ENTITLEMENT_CREATE ENTITLEMENT_UPDATE ENTITLEMENT_DELETE
    GUILD_CREATE GUILD_UPDATE GUILD_DELETE
    GUILD_AUDIT_LOG_ENTRY_CREATE GUILD_BAN_ADD GUILD_BAN_REMOVE
    GUILD_EMOJIS_UPDATE GUILD_STICKERS_UPDATE GUILD_INTEGRATIONS_UPDATE
    GUILD_MEMBER_ADD GUILD_MEMBER_REMOVE GUILD_MEMBER_UPDATE
    GUILD_MEMBERS_CHUNK
    GUILD_ROLE_CREATE GUILD_ROLE_UPDATE GUILD_ROLE_DELETE
    GUILD_SCHEDULED_EVENT_CREATE GUILD_SCHEDULED_EVENT_UPDATE
    GUILD_SCHEDULED_EVENT_DELETE GUILD_SCHEDULED_EVENT_USER_ADD
    GUILD_SCHEDULED_EVENT_USER_REMOVE
    GUILD_SOUNDBOARD_SOUND_CREATE GUILD_SOUNDBOARD_SOUND_UPDATE
    GUILD_SOUNDBOARD_SOUND_DELETE GUILD_SOUNDBOARD_SOUNDS_UPDATE
    SOUNDBOARD_SOUNDS
    INTEGRATION_CREATE INTEGRATION_UPDATE INTEGRATION_DELETE
    INTERACTION_CREATE INVITE_CREATE INVITE_DELETE
    MESSAGE_CREATE MESSAGE_UPDATE MESSAGE_DELETE MESSAGE_DELETE_BULK
    MESSAGE_REACTION_ADD MESSAGE_REACTION_REMOVE
    MESSAGE_REACTION_REMOVE_ALL MESSAGE_REACTION_REMOVE_EMOJI
    PRESENCE_UPDATE
    STAGE_INSTANCE_CREATE STAGE_INSTANCE_UPDATE STAGE_INSTANCE_DELETE
    SUBSCRIPTION_CREATE SUBSCRIPTION_UPDATE SUBSCRIPTION_DELETE
    TYPING_START USER_UPDATE
    VOICE_CHANNEL_EFFECT_SEND VOICE_STATE_UPDATE VOICE_SERVER_UPDATE
    WEBHOOKS_UPDATE
    MESSAGE_POLL_VOTE_ADD MESSAGE_POLL_VOTE_REMOVE
    """.split()
)

ADA = {"id": "100", "username": "ada"}
MEMBER = {"user": ADA, "nick": "boss", "roles": ["5"]}
WHERE = {"channel_id": "10", "guild_id": "1"}
CHANNEL = {"id": "10", "type": 0, "name": "general", "guild_id": "1"}
THREAD = {"id": "17", "type": 12, "parent_id": "10", "guild_id": "1"}
EMOJI = {"id": "41771983429993937", "name": "LUL"}
SOUND = {
    "sound_id": "1106714396018884649",
    "name": "Yay",
    "volume": 0.5,
    "emoji_id": "989193655938064464",
    "emoji_name": None,
    "guild_id": "1",
    "available": True,
    "user": ADA,
}
PRESENCE = {
    "user": {"id": "100"},
    "guild_id": "1",
    "status": "idle",
    "activities": [{"name": "chess", "type": 0, "created_at": 1}],
    "client_status": {"mobile": "idle"},
}
MESSAGE = {
    **WHERE,
    "id": "300",
    "author": ADA,
    "content": "hi",
    "timestamp": "2026-05-04T20:00:00+00:00",
    "type": 0,
}
RULE = {
    "id": "969707018069872670",
    "guild_id": "1",
    "name": "No swearing",
    "creator_id": "100",
    "event_type": 1,
    "trigger_type": 1,
    "trigger_metadata": {"keyword_filter": ["cat*"]},
    "actions": [{"type": 1, "metadata": {"custom_message": "Please"}}],
    "enabled": True,
    "exempt_roles": ["5"],
    "exempt_channels": ["10"],
}
ENTITLEMENT = {
    "id": "1019653849998299136",
    "sku_id": "1019475255913222144",
    "application_id": "9",
    "user_id": "100",
    "type": 8,
    "deleted": False,
    "starts_at": "2026-09-14T17:00:18.704163+00:00",
    "ends_at": None,
    "guild_id": "1",
    "consumed": False,
}
SUBSCRIPTION = {
    "id": "1278078770116427839",
    "user_id": "100",
    "sku_ids": ["1158857122189168803"],
    "entitlement_ids": [],
    "renewal_sku_ids": None,
    "current_period_start": "2026-08-27T19:48:44.406602+00:00",
    "current_period_end": "2026-09-27T19:48:44.406602+00:00",
    "status": 0,
    "canceled_at": None,
}
SCHEDULE = {
    "id": "770",
    "guild_id": "1",
    "channel_id": "11",
    "creator_id": "100",
    "name": "Quiz",
    "scheduled_start_time": "2026-05-04T20:00:00+00:00",
    "scheduled_end_time": None,
    "privacy_level": 2,
    "status": 1,
    "entity_type": 2,
    "entity_id": None,
    "entity_metadata": None,
}
STAGE = {
    "id": "840647391636226060",
    "guild_id": "1",
    "channel_id": "11",
    "topic": "Testing",
    "privacy_level": 1,
    "discoverable_disabled": False,
    "guild_scheduled_event_id": "770",
}
INTEGRATION = {
    "id": "33590653072239123",
    "guild_id": "1",
    "name": "A Name",
    "type": "twitch",
    "enabled": True,
    "account": {"id": "123", "name": "ada"},
    "expire_behavior": 0,
    "synced_at": "2026-03-20T00:00:00+00:00",
}
INVITE = {
    **WHERE,
    "code": "0vCdhLbwjZZTWZLD",
    "created_at": "2026-05-04T20:00:00+00:00",
    "inviter": ADA,
    "max_age": 3600,
    "max_uses": 5,
    "target_type": 1,
    "target_user": ADA,
    "target_application": {"id": "9", "name": "Chess"},
    "temporary": True,
    "uses": 0,
    "expires_at": "2026-05-04T21:00:00+00:00",
    "role_ids": ["5"],
}
REACTION = {
    **WHERE,
    "user_id": "100",
    "message_id": "300",
    "emoji": {"id": None, "name": "🔥"},
    "burst": True,
    "type": 1,
}
VOTE = {**WHERE, "user_id": "100", "message_id": "300", "answer_id": 2}
PLANNED = {
    "guild_scheduled_event_id": "770",
    "user_id": "100",
    "guild_id": "1",
}
SOUNDS = {"soundboard_sounds": [SOUND], "guild_id": "1"}
BAN = {"guild_id": "1", "user": ADA}
ROLE = {"guild_id": "1", "role": {"id": "5", "name": "Mod"}}

# One full example of each event.
FULL: dict[str, dict] = {
    "READY": {"v": 10, "user": ADA, "session_id": "s", "guilds": []},
    "RESUMED": {},
    "RATE_LIMITED": {
        "opcode": 8,
        "retry_after": 12.5,
        "meta": {"guild_id": "1", "nonce": "a"},
    },
    "APPLICATION_COMMAND_PERMISSIONS_UPDATE": {
        "id": "7",
        "application_id": "9",
        "guild_id": "1",
        "permissions": [{"id": "5", "type": 1, "permission": True}],
    },
    "AUTO_MODERATION_RULE_CREATE": RULE,
    "AUTO_MODERATION_RULE_UPDATE": RULE,
    "AUTO_MODERATION_RULE_DELETE": RULE,
    "AUTO_MODERATION_ACTION_EXECUTION": {
        **WHERE,
        "action": {"type": 2, "metadata": {"channel_id": "12"}},
        "rule_id": "969707018069872670",
        "rule_trigger_type": 1,
        "user_id": "100",
        "message_id": "300",
        "alert_system_message_id": "301",
        "content": "a cat",
        "matched_keyword": "cat*",
        "matched_content": "cat",
    },
    "CHANNEL_CREATE": CHANNEL,
    "CHANNEL_UPDATE": CHANNEL,
    "CHANNEL_DELETE": CHANNEL,
    "CHANNEL_INFO": {
        "guild_id": "1",
        "channels": [
            {"id": "11", "status": "Chess", "voice_start_time": 1_777_900_000},
            {"id": "12", "status": None, "voice_start_time": None},
            {"id": "13"},
        ],
    },
    "CHANNEL_PINS_UPDATE": {
        **WHERE,
        "last_pin_timestamp": "2026-05-04T20:00:00+00:00",
    },
    "VOICE_CHANNEL_STATUS_UPDATE": {
        "id": "11",
        "guild_id": "1",
        "status": "Chess",
    },
    "VOICE_CHANNEL_START_TIME_UPDATE": {
        "id": "11",
        "guild_id": "1",
        "voice_start_time": 1_777_900_000,
    },
    "THREAD_CREATE": THREAD | {"newly_created": True},
    "THREAD_UPDATE": THREAD,
    "THREAD_DELETE": THREAD,
    "THREAD_LIST_SYNC": {"guild_id": "1", "threads": [THREAD]},
    "THREAD_MEMBER_UPDATE": {
        "id": "17",
        "guild_id": "1",
        "user_id": "9",
        "join_timestamp": "2026-05-04T20:00:00+00:00",
        "flags": 1,
    },
    "THREAD_MEMBERS_UPDATE": {
        "id": "17",
        "guild_id": "1",
        "member_count": 3,
        "added_members": [
            {
                "id": "17",
                "user_id": "100",
                "join_timestamp": "2026-05-04T20:00:00+00:00",
                "flags": 1,
                "member": MEMBER,
                "presence": PRESENCE,
            }
        ],
        "removed_member_ids": ["101", "102"],
    },
    "ENTITLEMENT_CREATE": ENTITLEMENT,
    "ENTITLEMENT_UPDATE": ENTITLEMENT,
    "ENTITLEMENT_DELETE": ENTITLEMENT,
    "GUILD_CREATE": {"id": "1", "name": "a", "presences": [PRESENCE]},
    "GUILD_UPDATE": {"id": "1", "name": "a"},
    "GUILD_DELETE": {"id": "1", "unavailable": True},
    "GUILD_AUDIT_LOG_ENTRY_CREATE": {
        "id": "888",
        "guild_id": "1",
        "user_id": "100",
        "target_id": "5",
        "action_type": 31,
        "changes": [{"key": "name", "old_value": "a", "new_value": "b"}],
        "reason": "tidy",
    },
    "GUILD_BAN_ADD": BAN,
    "GUILD_BAN_REMOVE": BAN,
    "GUILD_EMOJIS_UPDATE": {"guild_id": "1", "emojis": [EMOJI]},
    "GUILD_STICKERS_UPDATE": {
        "guild_id": "1",
        "stickers": [{"id": "749", "name": "Wave", "type": 2}],
    },
    "GUILD_INTEGRATIONS_UPDATE": {"guild_id": "1"},
    "GUILD_MEMBER_ADD": MEMBER | {"guild_id": "1"},
    "GUILD_MEMBER_REMOVE": BAN,
    "GUILD_MEMBER_UPDATE": MEMBER | {"guild_id": "1"},
    "GUILD_MEMBERS_CHUNK": {
        "guild_id": "1",
        "members": [MEMBER],
        "chunk_index": 1,
        "chunk_count": 3,
        "not_found": ["404", 405],
        "presences": [PRESENCE],
        "nonce": "a",
    },
    "GUILD_ROLE_CREATE": ROLE,
    "GUILD_ROLE_UPDATE": ROLE,
    "GUILD_ROLE_DELETE": {"guild_id": "1", "role_id": "5"},
    "GUILD_SCHEDULED_EVENT_CREATE": SCHEDULE,
    "GUILD_SCHEDULED_EVENT_UPDATE": SCHEDULE,
    "GUILD_SCHEDULED_EVENT_DELETE": SCHEDULE,
    "GUILD_SCHEDULED_EVENT_USER_ADD": PLANNED,
    "GUILD_SCHEDULED_EVENT_USER_REMOVE": PLANNED,
    "GUILD_SOUNDBOARD_SOUND_CREATE": SOUND,
    "GUILD_SOUNDBOARD_SOUND_UPDATE": SOUND,
    "GUILD_SOUNDBOARD_SOUND_DELETE": {
        "sound_id": "1106714396018884649",
        "guild_id": "1",
    },
    "GUILD_SOUNDBOARD_SOUNDS_UPDATE": SOUNDS,
    "SOUNDBOARD_SOUNDS": SOUNDS,
    "INTEGRATION_CREATE": INTEGRATION,
    "INTEGRATION_UPDATE": INTEGRATION,
    "INTEGRATION_DELETE": {
        "id": "33590653072239123",
        "guild_id": "1",
        "application_id": "9",
    },
    "INTERACTION_CREATE": {
        "id": "1",
        "application_id": "9",
        "type": 2,
        "token": "t",
    },
    "INVITE_CREATE": INVITE,
    "INVITE_DELETE": {**WHERE, "code": "0vCdhLbwjZZTWZLD"},
    "MESSAGE_CREATE": MESSAGE,
    "MESSAGE_UPDATE": MESSAGE,
    "MESSAGE_DELETE": {**WHERE, "id": "300"},
    "MESSAGE_DELETE_BULK": {**WHERE, "ids": ["300", "301"]},
    "MESSAGE_REACTION_ADD": REACTION
    | {
        "member": MEMBER,
        "message_author_id": "101",
        "burst_colors": ["#5865f2"],
    },
    "MESSAGE_REACTION_REMOVE": REACTION,
    "MESSAGE_REACTION_REMOVE_ALL": {**WHERE, "message_id": "300"},
    "MESSAGE_REACTION_REMOVE_EMOJI": {
        **WHERE,
        "message_id": "300",
        "emoji": EMOJI,
    },
    "PRESENCE_UPDATE": PRESENCE,
    "STAGE_INSTANCE_CREATE": STAGE,
    "STAGE_INSTANCE_UPDATE": STAGE,
    "STAGE_INSTANCE_DELETE": STAGE,
    "SUBSCRIPTION_CREATE": SUBSCRIPTION,
    "SUBSCRIPTION_UPDATE": SUBSCRIPTION,
    "SUBSCRIPTION_DELETE": SUBSCRIPTION,
    "TYPING_START": {
        **WHERE,
        "user_id": "100",
        "timestamp": 1_777_900_000,
        "member": MEMBER,
    },
    "USER_UPDATE": ADA | {"global_name": "Ada", "avatar": "abc"},
    "VOICE_CHANNEL_EFFECT_SEND": {
        **WHERE,
        "user_id": "100",
        "emoji": {"id": None, "name": "🦆"},
        "animation_type": 1,
        "animation_id": 3,
        "sound_id": 1,
        "sound_volume": 0.5,
    },
    "VOICE_STATE_UPDATE": {**WHERE, "user_id": "100", "session_id": "s"},
    "VOICE_SERVER_UPDATE": {
        "guild_id": "1",
        "token": "t",
        "endpoint": "example.com",
    },
    "WEBHOOKS_UPDATE": WHERE,
    "MESSAGE_POLL_VOTE_ADD": VOTE,
    "MESSAGE_POLL_VOTE_REMOVE": VOTE,
}

# What Discord may leave out.
MAY_BE_MISSING = {
    "AUTO_MODERATION_ACTION_EXECUTION": (
        "channel_id",
        "message_id",
        "alert_system_message_id",
        "content",
        "matched_content",
    ),
    "CHANNEL_PINS_UPDATE": ("guild_id", "last_pin_timestamp"),
    "VOICE_CHANNEL_START_TIME_UPDATE": ("voice_start_time",),
    "THREAD_MEMBERS_UPDATE": ("added_members", "removed_member_ids"),
    "GUILD_MEMBERS_CHUNK": ("not_found", "presences", "nonce"),
    "INTEGRATION_DELETE": ("application_id",),
    "INVITE_CREATE": (
        "guild_id",
        "inviter",
        "target_type",
        "target_user",
        "target_application",
        "role_ids",
    ),
    "INVITE_DELETE": ("guild_id",),
    "MESSAGE_REACTION_ADD": (
        "guild_id",
        "member",
        "message_author_id",
        "burst_colors",
    ),
    "MESSAGE_REACTION_REMOVE": ("guild_id",),
    "MESSAGE_REACTION_REMOVE_ALL": ("guild_id",),
    "MESSAGE_REACTION_REMOVE_EMOJI": ("guild_id",),
    "MESSAGE_POLL_VOTE_ADD": ("guild_id",),
    "MESSAGE_POLL_VOTE_REMOVE": ("guild_id",),
    "TYPING_START": ("guild_id", "member"),
    "VOICE_CHANNEL_EFFECT_SEND": (
        "emoji",
        "animation_type",
        "animation_id",
        "sound_id",
        "sound_volume",
    ),
}
MAY_BE_NULL = {
    "AUTO_MODERATION_ACTION_EXECUTION": ("matched_keyword", "matched_content"),
    "CHANNEL_PINS_UPDATE": ("last_pin_timestamp",),
    "VOICE_CHANNEL_STATUS_UPDATE": ("status",),
    "VOICE_CHANNEL_START_TIME_UPDATE": ("voice_start_time",),
    "INVITE_CREATE": ("expires_at",),
    "VOICE_CHANNEL_EFFECT_SEND": ("emoji", "animation_type"),
}


def read(name: str, value: object) -> events.Event:
    return events.decode(name, msgspec.json.encode(value))


def full(name: str) -> events.Event:
    return read(name, FULL[name])


# Every event


def test_all_79_gateway_events_have_a_class():
    assert len(NAMES) == 79
    assert set(events.KINDS) == NAMES
    for name in NAMES:
        kind = events.KINDS[name]
        assert events.name_of(kind) == name
        # Discord's name in CapWords, and nothing else.
        assert kind.__name__ == name.title().replace("_", "")
        assert getattr(events, kind.__name__) is kind


def find_losses(raw: object, written: object, way: str = "") -> Iterator[str]:
    """Names every value that did not come out again."""
    if isinstance(raw, dict) and isinstance(written, dict):
        for key, value in raw.items():
            yield from find_losses(value, written.get(key), f"{way}.{key}")
    elif isinstance(raw, list) and isinstance(written, list):
        for number, value in enumerate(raw):
            again = written[number] if number < len(written) else None
            yield from find_losses(value, again, f"{way}[{number}]")
    elif str(raw) != str(written) and read_time(raw) != read_time(written):
        yield f"{way}: {raw!r} became {written!r}"


def read_time(value: object) -> object:
    """Reads a time, which JSON can write in more than one way."""
    if isinstance(value, str) and "T" in value:
        return datetime.datetime.fromisoformat(value)
    return value


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_full_event_loses_nothing(name):
    event = full(name)

    assert type(event) is events.KINDS[name]
    written = json.loads(models.encode(event))
    assert list(find_losses(FULL[name], written)) == []


@pytest.mark.parametrize("name", MAY_BE_MISSING)
def test_an_event_loads_without_what_discord_may_leave_out(name):
    gone = MAY_BE_MISSING[name]
    left = {key: each for key, each in FULL[name].items() if key not in gone}

    assert len(left) + len(gone) == len(FULL[name])
    event = read(name, left)
    assert type(event) is events.KINDS[name]
    for key in gone:  # Nothing is made up in its place.
        assert getattr(event, key) in (None, (), "")


@pytest.mark.parametrize("name", MAY_BE_NULL)
def test_an_event_loads_with_null_where_discord_may_send_it(name):
    event = read(name, FULL[name] | dict.fromkeys(MAY_BE_NULL[name]))

    for key in MAY_BE_NULL[name]:
        assert getattr(event, key) is None


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("AUTO_MODERATION_ACTION_EXECUTION", {"rule_trigger_type": 99}),
        ("AUTO_MODERATION_ACTION_EXECUTION", {"action": {"type": 99}}),
        ("INVITE_CREATE", {"target_type": 99}),
        ("MESSAGE_REACTION_ADD", {"type": 99}),
        ("VOICE_CHANNEL_EFFECT_SEND", {"animation_type": 99}),
        ("RATE_LIMITED", {"opcode": 99, "meta": {"new": [1]}}),
        ("RATE_LIMITED", {"opcode": 99, "meta": None}),
        ("PRESENCE_UPDATE", {"status": "asleep"}),
        ("INTEGRATION_CREATE", {"type": "new"}),
        ("SUBSCRIPTION_UPDATE", {"status": 99}),
        ("GUILD_AUDIT_LOG_ENTRY_CREATE", {"action_type": 9999}),
    ],
)
def test_new_numbers_and_words_do_not_raise(name, change):
    event = read(name, FULL[name] | change)

    assert type(event) is events.KINDS[name]


@pytest.mark.parametrize("name", sorted(NAMES))
def test_every_event_has_a_text_of_its_own(name):
    text = inspect.getdoc(events.KINDS[name])

    assert text
    assert text != inspect.getdoc(events.KINDS[name].__mro__[1])


async def test_a_method_can_hear_each_of_the_79_events():
    heard = []

    def method(name):
        async def hear(self, event) -> None:
            heard.append((name, type(event)))

        return hear

    methods = {f"on_{name.lower()}": method(name) for name in NAMES}
    everything = type("Everything", (listeners.NamedListener,), methods)
    dispatcher = listeners.Dispatcher()
    dispatcher.add_listener(everything())
    for name in NAMES:
        dispatcher.dispatch(full(name))
    await dispatcher.finish(seconds=5)

    assert sorted(heard, key=str) == sorted(events.KINDS.items(), key=str)


@pytest.mark.parametrize(
    ("group", "start", "missing"),
    [
        (events.AutoModerationRuleEvent, "AUTO_MODERATION_RULE_", ()),
        (events.EntitlementEvent, "ENTITLEMENT_", ()),
        (events.IntegrationEvent, "INTEGRATION_", ()),
        (events.InviteEvent, "INVITE_", ()),
        (events.PollVoteEvent, "MESSAGE_POLL_VOTE_", ()),
        (events.ReactionEvent, "MESSAGE_REACTION_", ()),
        (
            events.ScheduledEventEvent,
            "GUILD_SCHEDULED_EVENT_",
            # These are about a person, and have no ID of their own.
            (
                "GUILD_SCHEDULED_EVENT_USER_ADD",
                "GUILD_SCHEDULED_EVENT_USER_REMOVE",
            ),
        ),
        (events.StageInstanceEvent, "STAGE_INSTANCE_", ()),
        (events.SubscriptionEvent, "SUBSCRIPTION_", ()),
    ],
)
async def test_a_group_hears_all_of_its_events(group, start, missing):
    heard = []
    dispatcher = listeners.Dispatcher()

    @dispatcher.listen(group)
    async def hear(event) -> None:
        heard.append(events.name_of(type(event)))

    for name in sorted(NAMES):
        dispatcher.dispatch(full(name))
    await dispatcher.finish(seconds=5)

    wanted = {name for name in NAMES if name.startswith(start)}
    assert set(heard) == wanted - set(missing)
    assert len(heard) >= 2


# Single events


def test_an_event_is_the_object_that_it_carries():
    assert isinstance(full("USER_UPDATE"), models.User)
    assert isinstance(full("PRESENCE_UPDATE"), models.Presence)
    assert isinstance(full("ENTITLEMENT_CREATE"), models.Entitlement)
    assert isinstance(
        full("GUILD_AUDIT_LOG_ENTRY_CREATE"), models.AuditLogEntry
    )
    assert isinstance(full("THREAD_MEMBER_UPDATE"), models.ThreadMember)


@pytest.mark.parametrize(
    ("index", "count", "is_last"),
    [(0, 1, True), (0, 2, False), (1, 2, True), (1, 3, False)],
)
def test_the_last_part_of_the_members_says_so(index, count, is_last):
    event = read(
        "GUILD_MEMBERS_CHUNK",
        {
            "guild_id": "1",
            "members": [],
            "chunk_index": index,
            "chunk_count": count,
        },
    )

    assert isinstance(event, events.GuildMembersChunk)
    assert event.is_last is is_last


def test_times_in_seconds_are_also_dates():
    moment = datetime.datetime.fromtimestamp(1_777_900_000, datetime.UTC)
    typing = full("TYPING_START")
    start = full("VOICE_CHANNEL_START_TIME_UPDATE")
    end = read(
        "VOICE_CHANNEL_START_TIME_UPDATE", {"id": "11", "guild_id": "1"}
    )
    info = full("CHANNEL_INFO")

    assert isinstance(typing, events.TypingStart)
    assert typing.started_at == moment
    assert isinstance(start, events.VoiceChannelStartTimeUpdate)
    assert start.started_at == moment
    assert isinstance(end, events.VoiceChannelStartTimeUpdate)
    assert end.started_at is None
    assert isinstance(info, events.ChannelInfo)
    assert [each.started_at for each in info.channels] == [moment, None, None]


def test_an_effect_is_a_sound_or_an_emoji():
    event = full("VOICE_CHANNEL_EFFECT_SEND")

    assert isinstance(event, events.VoiceChannelEffectSend)
    assert event.animation_type is models.AnimationType.BASIC
    assert event.sound_id == 1  # Discord's own sounds have small numbers.
    assert event.emoji is not None
    assert event.emoji.name == "🦆"


def test_an_invite_that_says_nothing_about_limits_claims_none():
    event = read("INVITE_CREATE", {"channel_id": "10", "code": "x"})

    assert isinstance(event, events.InviteCreate)
    assert event.max_age is event.max_uses is event.expires_at is None


def test_the_limit_names_the_request_that_was_too_early():
    event = full("RATE_LIMITED")

    assert isinstance(event, events.RateLimited)
    assert event.metadata is not None
    assert (event.metadata.guild_id, event.metadata.nonce) == (1, "a")


# Presences. Discord warns that it does not check them.

STRANGE = {
    "user": {"id": "100", "username": 5},
    "guild_id": "1",
    "status": ["idle"],
    "activities": [
        {"name": "chess", "type": 0},
        {"name": None, "type": 0},
        {"name": "go", "type": "x"},
        "nothing",
        {"name": "shogi", "type": 0},
    ],
    "client_status": {"mobile": "idle"},
    "brand_new": 1,
}


def presence_in(event: events.Event) -> models.Presence | None:
    """Finds the one presence of an event."""
    if isinstance(event, models.Presence):
        return event
    if isinstance(event, events.ThreadMembersUpdate):
        return event.added_members[0].presence
    assert isinstance(event, events.GuildCreate | events.GuildMembersChunk)
    return event.presences[0] if event.presences else None


def with_presence(name: str, presence: object) -> dict:
    """Puts a presence where this event has it."""
    if name == "PRESENCE_UPDATE":
        assert isinstance(presence, dict)
        return presence
    if name == "THREAD_MEMBERS_UPDATE":
        added = FULL[name]["added_members"][0] | {"presence": presence}
        return FULL[name] | {"added_members": [added]}
    return FULL[name] | {"presences": [presence]}


CARRIERS = [
    "GUILD_CREATE",
    "GUILD_MEMBERS_CHUNK",
    "PRESENCE_UPDATE",
    "THREAD_MEMBERS_UPDATE",
]


@pytest.mark.parametrize("name", CARRIERS)
def test_a_strange_presence_costs_only_what_is_strange(name):
    event = read(name, with_presence(name, STRANGE))
    found = presence_in(event)

    assert found is not None
    assert found.user.id == 100
    assert found.user.username == ""
    assert found.guild_id == 1
    assert found.status is None
    assert [each.name for each in found.activities] == ["chess", "shogi"]
    assert found.client_status.mobile is models.Status.IDLE


@pytest.mark.parametrize("name", CARRIERS)
def test_a_strange_presence_hides_nothing_around_it(name):
    # All other fields must be as in the same event without it.
    event = read(name, with_presence(name, STRANGE))
    calm = {"user": {"id": "100"}, "guild_id": "1"}
    other = read(
        name,
        with_presence(
            name,
            calm
            | {
                "activities": [
                    {"name": "chess", "type": 0},
                    {"name": "shogi", "type": 0},
                ],
                "client_status": {"mobile": "idle"},
            },
        ),
    )

    assert repr(event) == repr(other)


@pytest.mark.parametrize("name", set(CARRIERS) - {"PRESENCE_UPDATE"})
@pytest.mark.parametrize(
    "presence", [{"status": 5}, {"user": {}}, {"user": 5}, 5, []]
)
def test_a_presence_of_nobody_is_left_out(name, presence):
    event = read(name, with_presence(name, presence))

    assert presence_in(event) is None


@pytest.mark.parametrize("user", [None, 5, {}, {"id": None}])
def test_news_about_nobody_are_a_decode_error(user):
    with pytest.raises(errors.DecodeError, match="PresenceUpdate"):
        read("PRESENCE_UPDATE", PRESENCE | {"user": user})


@pytest.mark.parametrize("name", CARRIERS)
@pytest.mark.parametrize(
    "key", ["status", "activities", "client_status", "guild_id"]
)
@pytest.mark.parametrize("value", [5, "x", [5], {"id": "100", "a": 5}, None])
def test_any_strange_field_is_survived(name, key, value):
    event = read(name, with_presence(name, PRESENCE | {key: value}))
    found = presence_in(event)

    assert found is not None
    assert found.user.id == 100


# For msgspec, a number that needs more than 64 bits is no `int`.
@pytest.mark.parametrize("name", CARRIERS)
@pytest.mark.parametrize(
    ("place", "key"),
    [
        ("activity", "type"),
        ("activity", "flags"),
        ("activity", "status_display_type"),
        ("user", "flags"),
        ("user", "public_flags"),
    ],
)
def test_a_giant_number_hides_nothing_else(name, place, key):
    strange = {key: 1 << 64}
    activity = {"name": "go", "type": 0}
    presence = PRESENCE | {
        "user": {"id": "100"} | (strange if place == "user" else {}),
        "activities": [
            activity | (strange if place == "activity" else {}),
            {"name": "chess", "type": 0},
        ],
    }
    found = presence_in(read(name, with_presence(name, presence)))

    assert found is not None
    assert found.user.id == 100
    assert found.activities[-1].name == "chess"
    assert found.status is models.Status.IDLE
