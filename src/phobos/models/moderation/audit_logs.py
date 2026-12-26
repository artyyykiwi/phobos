"""Who changed what in a server."""

from collections.abc import Mapping, Sequence
from typing import Any

import msgspec

from phobos import errors
from phobos.models.applications import commands
from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels
from phobos.models.channels import overwrites
from phobos.models.channels import webhooks as webhooks_lib
from phobos.models.guilds import integrations as integrations_lib
from phobos.models.guilds import roles
from phobos.models.guilds import schedules
from phobos.models.moderation import auto_moderation
from phobos.models.users import users as users_lib

type AuditLogTarget = (
    auto_moderation.AutoModerationRule
    | channels.Channel
    | commands.ApplicationCommand
    | integrations_lib.Integration
    | schedules.GuildScheduledEvent
    | users_lib.User
    | webhooks_lib.Webhook
)
"""What an `AuditLog` can say more about than its ID."""


class AuditLogEvent(enums.OpenEnum):
    """What someone did.

    `CHANNEL_OVERWRITE` is about the rights that one role or member has
    in one channel.
    """

    GUILD_UPDATE = 1
    CHANNEL_CREATE = 10
    CHANNEL_UPDATE = 11
    CHANNEL_DELETE = 12
    CHANNEL_OVERWRITE_CREATE = 13
    CHANNEL_OVERWRITE_UPDATE = 14
    CHANNEL_OVERWRITE_DELETE = 15
    CHANNEL_POSITION_UPDATE = 16
    """Channels have a new order."""

    MEMBER_KICK = 20
    MEMBER_PRUNE = 21
    """Everyone who was away for some days was removed."""

    MEMBER_BAN_ADD = 22
    MEMBER_BAN_REMOVE = 23
    MEMBER_UPDATE = 24
    """Someone has a new nickname, a timeout or something like it."""

    MEMBER_ROLE_UPDATE = 25
    """See `AuditLogEntry.added_roles` and `removed_roles`."""

    MEMBER_MOVE = 26
    """Someone was moved to another voice channel."""

    MEMBER_DISCONNECT = 27
    """Someone was thrown out of a voice channel."""

    BOT_ADD = 28
    ROLE_CREATE = 30
    ROLE_UPDATE = 31
    ROLE_DELETE = 32
    ROLE_POSITION_UPDATE = 33
    """Roles have a new order."""

    INVITE_CREATE = 40
    INVITE_UPDATE = 41
    INVITE_DELETE = 42
    WEBHOOK_CREATE = 50
    WEBHOOK_UPDATE = 51
    WEBHOOK_DELETE = 52
    EMOJI_CREATE = 60
    EMOJI_UPDATE = 61
    EMOJI_DELETE = 62
    MESSAGE_DELETE = 72
    """Someone deleted messages of another person."""

    MESSAGE_BULK_DELETE = 73
    """Many messages were deleted with one call."""

    MESSAGE_PIN = 74
    MESSAGE_UNPIN = 75
    INTEGRATION_CREATE = 80
    """The server has a new app, or a service such as Twitch."""

    INTEGRATION_UPDATE = 81
    INTEGRATION_DELETE = 82
    STAGE_INSTANCE_CREATE = 83
    """A stage channel went live."""

    STAGE_INSTANCE_UPDATE = 84
    STAGE_INSTANCE_DELETE = 85
    STICKER_CREATE = 90
    STICKER_UPDATE = 91
    STICKER_DELETE = 92
    GUILD_SCHEDULED_EVENT_CREATE = 100
    GUILD_SCHEDULED_EVENT_UPDATE = 101
    GUILD_SCHEDULED_EVENT_DELETE = 102
    THREAD_CREATE = 110
    THREAD_UPDATE = 111
    THREAD_DELETE = 112
    APPLICATION_COMMAND_PERMISSION_UPDATE = 121
    """Someone decided who may use the commands of an app."""

    SOUNDBOARD_SOUND_CREATE = 130
    SOUNDBOARD_SOUND_UPDATE = 131
    SOUNDBOARD_SOUND_DELETE = 132
    AUTO_MODERATION_RULE_CREATE = 140
    AUTO_MODERATION_RULE_UPDATE = 141
    AUTO_MODERATION_RULE_DELETE = 142
    AUTO_MODERATION_BLOCK_MESSAGE = 143
    """A rule stopped a message."""

    AUTO_MODERATION_FLAG_TO_CHANNEL = 144
    """A rule sent a copy of a message to the moderators."""

    AUTO_MODERATION_USER_COMMUNICATION_DISABLED = 145
    """A rule gave someone a timeout."""

    AUTO_MODERATION_QUARANTINE_USER = 146
    """A rule stopped someone from doing anything in the server."""

    CREATOR_MONETIZATION_REQUEST_CREATED = 150
    CREATOR_MONETIZATION_TERMS_ACCEPTED = 151
    ONBOARDING_PROMPT_CREATE = 163
    """New members get one more question."""

    ONBOARDING_PROMPT_UPDATE = 164
    ONBOARDING_PROMPT_DELETE = 165
    ONBOARDING_CREATE = 166
    ONBOARDING_UPDATE = 167
    GUILD_HOME_FEATURE_ITEM = 171
    GUILD_HOME_REMOVE_ITEM = 172
    HARMFUL_LINKS_BLOCKED_MESSAGE = 180
    HOME_SETTINGS_CREATE = 190
    """The server has a Server Guide now."""

    HOME_SETTINGS_UPDATE = 191
    VOICE_CHANNEL_STATUS_CREATE = 192
    """Someone wrote what a voice channel is about at the moment."""

    VOICE_CHANNEL_STATUS_DELETE = 193
    GUILD_SCHEDULED_EVENT_EXCEPTION_CREATE = 200
    """An event that repeats is different on one day."""

    GUILD_SCHEDULED_EVENT_EXCEPTION_UPDATE = 201
    GUILD_SCHEDULED_EVENT_EXCEPTION_DELETE = 202
    GUILD_PROFILE_UPDATE = 211


class AuditLogChange(
    connected.Connected, base.Model, frozen=True, kw_only=True
):
    """What happened to one field."""

    key: str | None = None
    """Mostly the name of the field, such as `nick`. Exceptions are:

    - Pictures end in `_hash`, such as `avatar_hash` of a webhook.
    - An invite has `channel_id`, not `channel`.
    - `$add` and `$remove` are the roles of a member. The property
      `AuditLogEntry.added_roles` reads them. A rule of AutoMod has
      similar keys for its lists, such as `$add_keyword_filter`.
    - For the permissions of a command it is the ID of a role, a person
      or a channel. The values are whole objects then.
    """

    old_value: Any = None
    """Plain JSON as Discord sent it. None if there was no value."""

    new_value: Any = None
    """Plain JSON as Discord sent it. None if the value is gone."""

    def old_value_as[T](self, kind: type[T]) -> T | None:
        """Returns the old value as a type, such as `Snowflake`.

        Raises:
            errors.DecodeError: The value does not fit the type.
        """
        return self._read(self.old_value, kind)

    def new_value_as[T](self, kind: type[T]) -> T | None:
        """Returns the new value as a type, such as `Snowflake`.

        Raises:
            errors.DecodeError: The value does not fit the type.
        """
        return self._read(self.new_value, kind)

    def _read[T](self, value: object, kind: type[T]) -> T | None:
        if value is None:
            return None
        origin = connected.find_origin(self)
        try:
            return base.decode(
                base.encode(value),
                kind,
                client=origin.client,
                guild_id=origin.guild_id,
            )
        except errors.DecodeError as error:
            raise errors.DecodeError(
                f"The change of {self.key} does not fit. {error}"
            ) from None


class AuditLogEntryInformation(base.Model, frozen=True, kw_only=True):
    """Details that only some kinds of entries have."""

    count: int | None = None
    """How many messages, people, channels or roles it was about.

    If someone soon does the same again, Discord only makes this number
    larger. There is no new entry and no new event.
    """

    message_id: snowflakes.Snowflake | None = None
    """The message that was pinned or unpinned."""

    id: snowflakes.Snowflake | None = None
    """The role or the member whose rights in a channel changed."""

    type: overwrites.PermissionOverwriteType | None = None
    """What `id` is, a role or a member."""

    role_name: str | None = None
    """The name of the role behind `id`, if it is one."""

    delete_member_days: int | None = None
    """How many days people were away before `MEMBER_PRUNE`."""

    members_removed: int | None = None
    """How many people `MEMBER_PRUNE` removed."""

    integration_type: integrations_lib.IntegrationType | None = None
    """Only if an integration removed someone or changed their roles."""

    application_id: snowflakes.Snowflake | None = None
    """The app whose commands have new permissions."""

    auto_moderation_rule_name: str | None = None
    """The rule that AutoMod followed."""

    auto_moderation_rule_trigger_type: (
        auto_moderation.AutoModerationTriggerType | None
    ) = None
    """What that rule looks for."""

    status: str | None = None
    """The new status of a voice channel."""

    _channel_id: int | str | None = msgspec.field(
        default=None, name="channel_id"
    )

    @property
    def channel_id(self) -> snowflakes.Snowflake | None:
        """Where it happened, or where `MEMBER_MOVE` moved people to."""
        # Discord sometimes sends "" where it means nothing. One entry
        # like that must not make the whole audit log unreadable.
        if not self._channel_id:
            return None
        return snowflakes.Snowflake(self._channel_id)


class AuditLogEntry(unique.Unique, frozen=True, kw_only=True):
    """Something that a person or an app did to a server.

    `entry.id.created_at` says when it was.
    """

    action_type: AuditLogEvent | None = None
    user_id: snowflakes.Snowflake | None = None
    """Who did it."""

    target_id: snowflakes.Snowflake | None = None
    """What it was done to: a member, a channel, a role and so on.

    For a deleted message it is the author, and for many of them it is
    the channel. For the permissions of a command it is the command, or
    the app if it is about all of them.

    None if there is nothing to name, as after `MEMBER_PRUNE`. An
    invite has no ID, so look for the change of `code`.
    """

    reason: str | None = None
    """What they wrote about it, up to 512 characters."""

    changes: tuple[AuditLogChange, ...] = ()
    options: AuditLogEntryInformation = AuditLogEntryInformation()

    @property
    def added_roles(self) -> tuple[roles.Role, ...]:
        """The roles that a member got. Only their IDs and names."""
        return self._find_roles("$add")

    @property
    def removed_roles(self) -> tuple[roles.Role, ...]:
        """The roles that a member lost. Only their IDs and names."""
        return self._find_roles("$remove")

    def find_change(self, key: str) -> AuditLogChange | None:
        """Finds what happened to one field.

        Args:
            key: The name of the field, such as `nick`.
        """
        return next(
            (change for change in self.changes if change.key == key), None
        )

    def _find_roles(self, key: str) -> tuple[roles.Role, ...]:
        change = self.find_change(key)
        if change is None:
            return ()
        return change.new_value_as(tuple[roles.Role, ...]) or ()


class AuditLog(base.Model, frozen=True, kw_only=True):
    """What happened in a server in the last 45 days, or a part of it.

    A bot needs the permission `VIEW_AUDIT_LOG` to see it.
    """

    audit_log_entries: tuple[AuditLogEntry, ...] = ()
    """The newest first, unless you asked for those after an ID."""

    application_commands: tuple[commands.ApplicationCommand, ...] = ()
    """This list and the next ones are what the entries talk about."""

    auto_moderation_rules: tuple[
        auto_moderation.AutoModerationRule | None, ...
    ] = ()
    """None can stand in this list too. Discord does not say why."""

    guild_scheduled_events: tuple[schedules.GuildScheduledEvent, ...] = ()
    integrations: tuple[integrations_lib.Integration, ...] = ()
    threads: tuple[channels.Channel, ...] = ()
    users: tuple[users_lib.User, ...] = ()
    webhooks: tuple[webhooks_lib.Webhook, ...] = ()

    def find_user(self, entry: AuditLogEntry) -> users_lib.User | None:
        """Finds who did it."""
        return next(
            (user for user in self.users if user.id == entry.user_id), None
        )

    def find_target(self, entry: AuditLogEntry) -> AuditLogTarget | None:
        """Finds what it was done to.

        Returns:
            The person, the thread, the webhook and so on. None if the
            log has no more than the ID, as for a role or a channel.
        """
        lists: Mapping[str, Sequence[AuditLogTarget | None]] = {
            "APPLICATION_COMMAND_PERMISSION": self.application_commands,
            "AUTO_MODERATION_RULE": self.auto_moderation_rules,
            "GUILD_SCHEDULED_EVENT": self.guild_scheduled_events,
            "INTEGRATION": self.integrations,
            "THREAD": self.threads,
            "WEBHOOK": self.webhooks,
        }
        # `WEBHOOK_CREATE` is about a `WEBHOOK`. The ID alone cannot say
        # it, because the author of its messages has the same one.
        action = entry.action_type.name if entry.action_type else ""
        subject = action.rpartition("_")[0]
        return next(
            (
                thing
                for thing in lists.get(subject, self.users)
                if thing and thing.id == entry.target_id
            ),
            None,
        )
