"""What models ask about a server and its plans."""

# ruff: noqa: ANN401
# For type checkers, `*_: Any, **options: Any` means any options.

from collections.abc import AsyncGenerator
from typing import Any, Protocol

from phobos.models.channels import webhooks
from phobos.models.guilds import guilds
from phobos.models.guilds import invites
from phobos.models.guilds import schedules
from phobos.models.guilds import templates
from phobos.models.moderation import audit_logs
from phobos.models.moderation import auto_moderation


class GuildCalls(Protocol):
    """What models ask of Discord about a server and its plans."""

    async def list_auto_moderation_rules_for_guild(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[auto_moderation.AutoModerationRule]:
        """Returns what Discord's AutoMod forbids in a server."""
        ...

    async def create_auto_moderation_rule(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> auto_moderation.AutoModerationRule:
        """Makes a rule for Discord's AutoMod."""
        ...

    async def modify_auto_moderation_rule(
        self, guild_id: int, rule_id: int, /, *_: Any, **options: Any
    ) -> auto_moderation.AutoModerationRule:
        """Changes a rule of Discord's AutoMod."""
        ...

    async def delete_auto_moderation_rule(
        self, guild_id: int, rule_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a rule of Discord's AutoMod for good."""
        ...

    async def get_guild(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> guilds.Guild:
        """Returns a server that the bot is in."""
        ...

    async def modify_guild(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> guilds.Guild:
        """Changes the settings of a server."""
        ...

    async def delete_guild_integration(
        self, guild_id: int, integration_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Removes an app or a service from a server."""
        ...

    async def get_guild_invites(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[invites.Invite]:
        """Returns all invites of a server."""
        ...

    def guild_audit_log(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[audit_logs.AuditLogEntry]:
        """Reads who changed what in a server, the newest first."""
        ...

    async def consume_entitlement(
        self,
        application_id: int,
        entitlement_id: int,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Marks something as used up, such as 100 coins."""
        ...

    async def list_scheduled_events_for_guild(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[schedules.GuildScheduledEvent]:
        """Returns the planned events of a server."""
        ...

    async def create_guild_scheduled_event(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> schedules.GuildScheduledEvent:
        """Plans an event."""
        ...

    async def modify_guild_scheduled_event(
        self, guild_id: int, event_id: int, /, *_: Any, **options: Any
    ) -> schedules.GuildScheduledEvent:
        """Changes a planned event."""
        ...

    async def delete_guild_scheduled_event(
        self, guild_id: int, event_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a planned event for good."""
        ...

    def guild_scheduled_event_users(
        self, guild_id: int, event_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[schedules.GuildScheduledEventUser]:
        """Reads everyone who wants to hear about a planned event."""
        ...

    async def create_guild_template(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> templates.GuildTemplate:
        """Makes a template of a server: its channels and its roles."""
        ...

    async def sync_guild_template(
        self, guild_id: int, template_code: str, /, *_: Any, **options: Any
    ) -> templates.GuildTemplate:
        """Makes a template look like the server does now."""
        ...

    async def modify_guild_template(
        self, guild_id: int, template_code: str, /, *_: Any, **options: Any
    ) -> templates.GuildTemplate:
        """Changes the name or the description of a template."""
        ...

    async def delete_guild_template(
        self, guild_id: int, template_code: str, /, *_: Any, **options: Any
    ) -> templates.GuildTemplate:
        """Deletes a template for good, and returns it once more."""
        ...

    async def leave_guild(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Takes the bot out of a server."""
        ...

    async def get_guild_webhooks(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[webhooks.Webhook]:
        """Returns the webhooks of a server."""
        ...
