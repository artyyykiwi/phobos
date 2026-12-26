"""What moderators do."""

from phobos import models
from phobos.events import base


class GuildBanAdd(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone was banned.

    It needs the intent `GUILD_MODERATION`, and the bot needs the
    permission `BAN_MEMBERS` or `VIEW_AUDIT_LOG`. Who did it and why is
    in `GuildAuditLogEntryCreate`.
    """

    guild_id: models.Snowflake
    user: models.User


class GuildBanRemove(models.Model, base.Event, frozen=True, kw_only=True):
    """Someone is no longer banned, and may join again.

    It needs the same intent and permission as `GuildBanAdd`.
    """

    guild_id: models.Snowflake
    user: models.User


class GuildAuditLogEntryCreate(
    models.AuditLogEntry, base.Event, frozen=True, kw_only=True
):
    """Someone did something that stands in the audit log.

    When one person deletes many messages or moves many people, Discord
    counts them in one entry. Only the first one sends an event.

    It needs the intent `GUILD_MODERATION`, and the bot needs the
    permission `VIEW_AUDIT_LOG`.
    """

    guild_id: models.Snowflake
