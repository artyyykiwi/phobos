"""What a bot can do with a rule of AutoMod."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos.models.channels import channels as channels_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.moderation import auto_moderation
    from phobos.models.sending import inputs


class AutoModerationRuleActions(connected.Connected):
    """The methods of a rule."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        event_type: inputs.Maybe[
            auto_moderation.AutoModerationEventType
        ] = msgspec.UNSET,
        trigger_metadata: inputs.Maybe[
            auto_moderation.AutoModerationTriggerMetadata
        ] = msgspec.UNSET,
        actions: inputs.Maybe[
            Sequence[auto_moderation.AutoModerationAction]
        ] = msgspec.UNSET,
        enabled: inputs.Maybe[bool] = msgspec.UNSET,
        exempt_roles: inputs.Maybe[
            Sequence[roles_lib.Role | int]
        ] = msgspec.UNSET,
        exempt_channels: inputs.Maybe[
            Sequence[channels_lib.Channel | int]
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> auto_moderation.AutoModerationRule:
        """Changes this rule.

        What you leave out stays as it is. Each list replaces the old
        one.

        The bot needs the permission MANAGE_GUILD.

        Args:
            name: What people call the rule.
            event_type: Whether to look at messages or at profiles.
            trigger_metadata: The words and other details.
            actions: What happens when the rule finds something. Write
                each ID as `models.Snowflake(5)`.
            enabled: Whether it works now.
            exempt_roles: People with one of these roles are free of it.
                Up to 20.
            exempt_channels: Where it does not count. Up to 50.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_auto_moderation_rule(
            self._server,
            self.id,
            name=name,
            event_type=event_type,
            trigger_metadata=trigger_metadata,
            actions=actions,
            enabled=enabled,
            exempt_roles=unique.find_ids(exempt_roles),
            exempt_channels=unique.find_ids(exempt_channels),
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Deletes this rule for good.

        The bot needs the permission MANAGE_GUILD.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_auto_moderation_rule(
            self._server, self.id, reason=reason
        )
