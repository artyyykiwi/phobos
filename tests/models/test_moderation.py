"""Rules of Auto Moderation, and the audit log."""

import msgspec
import pytest

from phobos import errors
from phobos import models
from phobos import permissions


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def write_entry(**fields: object) -> models.AuditLogEntry:
    return read({"id": "1", **fields}, models.AuditLogEntry)


def test_an_action_may_come_without_details() -> None:
    raw = b'{"id":"1","actions":[%s]}' % b",".join(
        [
            b'{"type":1}',
            b'{"type":1,"metadata":{}}',
            b'{"type":1,"metadata":{"custom_message":null}}',
        ]
    )

    first, *others = models.decode(raw, models.AutoModerationRule).actions

    assert first.metadata.custom_message is None
    assert others == [first, first]


def test_numbers_that_discord_writes_as_text_are_numbers() -> None:
    prune = write_entry(
        action_type=21,
        options={"delete_member_days": "7", "members_removed": "34"},
    ).options
    overwrite = write_entry(
        action_type=13, options={"id": "9", "type": "0", "role_name": "Mods"}
    ).options
    blocked = write_entry(
        action_type=143,
        options={
            "auto_moderation_rule_name": "Bad words",
            "auto_moderation_rule_trigger_type": "4",
            "channel_id": "5",
        },
    ).options

    assert (prune.delete_member_days, prune.members_removed) == (7, 34)
    assert overwrite.id == 9
    assert overwrite.type is models.PermissionOverwriteType.ROLE
    assert blocked.auto_moderation_rule_trigger_type is (
        models.AutoModerationTriggerType.KEYWORD_PRESET
    )
    assert blocked.channel_id == models.Snowflake(5)


@pytest.mark.parametrize(
    "options", [{}, {"channel_id": ""}, {"channel_id": None}]
)
def test_an_entry_without_a_channel_does_not_hide_the_whole_log(
    options: dict[str, str | None],
) -> None:
    # Discord sometimes sends empty text where it means nothing.
    log = read(
        {"audit_log_entries": [{"id": "1", "options": options}]},
        models.AuditLog,
    )

    assert log.audit_log_entries[0].options.channel_id is None


@pytest.mark.parametrize("channel", ["5", 5])
def test_an_entry_may_name_its_channel_as_text_or_number(
    channel: str | int,
) -> None:
    options = write_entry(options={"channel_id": channel}).options

    assert isinstance(options.channel_id, models.Snowflake)
    assert options.channel_id == 5


def test_what_discord_adds_tomorrow_is_kept() -> None:
    entry = write_entry(
        action_type=999,
        changes=[{"key": "brand_new", "new_value": {"a": [1]}}],
        options={"brand_new": "1"},
    )

    assert entry.action_type == 999
    change = entry.find_change("brand_new")
    assert change is not None
    assert change.new_value == {"a": [1]}


def test_a_change_tells_new_and_gone_values_apart() -> None:
    entry = write_entry(
        action_type=24,
        changes=[
            {"key": "nick", "old_value": "Bob"},
            {"key": "mute", "new_value": False, "old_value": True},
        ],
    )

    nick = entry.find_change("nick")
    mute = entry.find_change("mute")
    assert nick is not None
    assert mute is not None
    assert (nick.old_value, nick.new_value) == ("Bob", None)
    assert mute.new_value is False
    assert entry.find_change("deaf") is None


def test_a_value_becomes_the_type_that_it_stands_for() -> None:
    change = read({"key": "deny", "old_value": "2048"}, models.AuditLogChange)

    assert change.old_value == "2048"
    assert change.old_value_as(permissions.Permissions) is (
        permissions.Permissions.SEND_MESSAGES
    )
    assert change.new_value_as(permissions.Permissions) is None


def test_a_value_of_another_type_says_which_field_it_was() -> None:
    change = read(
        {"key": "owner_id", "new_value": "secret text"}, models.AuditLogChange
    )

    with pytest.raises(errors.DecodeError, match="owner_id") as caught:
        change.new_value_as(models.Snowflake)

    assert "Snowflake" in str(caught.value)
    assert "secret text" not in str(caught.value)


def test_an_entry_knows_which_roles_a_member_got_and_lost() -> None:
    entry = write_entry(
        action_type=25,
        changes=[
            {"key": "$add", "new_value": [{"id": "5", "name": "Mods"}]},
            {"key": "$remove", "new_value": [{"id": "6"}, {"id": "7"}]},
        ],
    )

    assert [role.name for role in entry.added_roles] == ["Mods"]
    assert [role.id for role in entry.removed_roles] == [6, 7]
    assert write_entry(action_type=20).added_roles == ()


LOG = read(
    {
        "users": [
            {"id": "1", "username": "ann"},
            {"id": "2", "username": "bob"},
            {"id": "3", "username": "the author of a webhook"},
        ],
        "webhooks": [{"id": "3"}],
        "threads": [{"id": "4"}],
        "integrations": [{"id": "5"}],
        "guild_scheduled_events": [{"id": "6"}],
        "auto_moderation_rules": [None, {"id": "7"}],
        "application_commands": [{"id": "8", "type": 1, "name": "ban"}],
    },
    models.AuditLog,
)


@pytest.mark.parametrize(
    ("action", "target", "kind"),
    [
        ("MEMBER_KICK", "2", models.User),
        ("MEMBER_BAN_REMOVE", "2", models.User),
        ("MESSAGE_DELETE", "3", models.User),
        ("AUTO_MODERATION_BLOCK_MESSAGE", "2", models.User),
        ("WEBHOOK_UPDATE", "3", models.Webhook),
        ("THREAD_CREATE", "4", models.Channel),
        ("INTEGRATION_CREATE", "5", models.Integration),
        ("GUILD_SCHEDULED_EVENT_UPDATE", "6", models.GuildScheduledEvent),
        ("AUTO_MODERATION_RULE_UPDATE", "7", models.AutoModerationRule),
        (
            "APPLICATION_COMMAND_PERMISSION_UPDATE",
            "8",
            models.ApplicationCommand,
        ),
    ],
)
def test_the_log_finds_what_an_entry_is_about(
    action: str, target: str, kind: type
) -> None:
    entry = write_entry(
        action_type=models.AuditLogEvent[action],
        user_id="1",
        target_id=target,
    )

    found = LOG.find_target(entry)

    assert found is not None
    assert type(found) is kind
    assert found.id == int(target)
    author = LOG.find_user(entry)
    assert author is not None
    assert author.username == "ann"


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"action_type": 21, "target_id": None},
        {"action_type": 20, "target_id": "99"},
        {"action_type": 31, "target_id": "8"},
        {"action_type": 999, "target_id": "4"},
        {"action_type": 142, "target_id": None},
    ],
)
def test_the_log_says_when_it_does_not_know_more(
    fields: dict[str, object],
) -> None:
    entry = write_entry(**fields)

    assert LOG.find_target(entry) is None
    assert LOG.find_user(entry) is None
