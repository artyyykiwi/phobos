"""The calls about the rules of Discord's AutoMod."""

from collections.abc import Sequence

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import values


class AutoModerationMethods(base.Caller):
    """The calls about the rules of Discord's AutoMod."""

    async def list_auto_moderation_rules_for_guild(
        self, guild_id: int
    ) -> list[models.AutoModerationRule]:
        """Returns what Discord's AutoMod forbids in a server.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            list[models.AutoModerationRule],
            "GET",
            f"/guilds/{values.number(guild_id)}/auto-moderation/rules",
        )

    async def get_auto_moderation_rule(
        self, guild_id: int, rule_id: int
    ) -> models.AutoModerationRule:
        """Returns one rule of Discord's AutoMod.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.AutoModerationRule,
            "GET",
            f"/guilds/{values.number(guild_id)}"
            f"/auto-moderation/rules/{values.number(rule_id)}",
        )

    async def create_auto_moderation_rule(
        self,
        guild_id: int,
        *,
        name: str,
        event_type: models.AutoModerationEventType,
        trigger_type: models.AutoModerationTriggerType,
        actions: Sequence[models.AutoModerationAction],
        trigger_metadata: models.Maybe[
            models.AutoModerationTriggerMetadata
        ] = msgspec.UNSET,
        enabled: models.Maybe[bool] = msgspec.UNSET,
        exempt_roles: models.Maybe[Sequence[int]] = msgspec.UNSET,
        exempt_channels: models.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.AutoModerationRule:
        """Makes a rule for Discord's AutoMod.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            name: What people call the rule.
            event_type: Whether to look at messages or at profiles.
            trigger_type: What to look for. A rule keeps this forever.
            actions: What happens when the rule finds something. Write
                each ID as `models.Snowflake(5)`.
            trigger_metadata: The words and other details. Only `SPAM`
                needs none.
            enabled: Whether it works now. It is False without this.
            exempt_roles: People with one of these roles are free of it.
                Up to 20.
            exempt_channels: Where it does not count. Up to 50.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.AutoModerationRule,
            "POST",
            f"/guilds/{values.number(guild_id)}/auto-moderation/rules",
            json=values.given(
                name=name,
                event_type=event_type,
                trigger_type=trigger_type,
                actions=actions,
                trigger_metadata=values.trigger(trigger_metadata),
                enabled=enabled,
                exempt_roles=values.snowflakes(exempt_roles),
                exempt_channels=values.snowflakes(exempt_channels),
            ),
            reason=reason,
        )

    async def modify_auto_moderation_rule(
        self,
        guild_id: int,
        rule_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        event_type: models.Maybe[
            models.AutoModerationEventType
        ] = msgspec.UNSET,
        trigger_metadata: models.Maybe[
            models.AutoModerationTriggerMetadata
        ] = msgspec.UNSET,
        actions: models.Maybe[
            Sequence[models.AutoModerationAction]
        ] = msgspec.UNSET,
        enabled: models.Maybe[bool] = msgspec.UNSET,
        exempt_roles: models.Maybe[Sequence[int]] = msgspec.UNSET,
        exempt_channels: models.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.AutoModerationRule:
        """Changes a rule of Discord's AutoMod.

        What you leave out stays as it is. Each list replaces the old
        one.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            rule_id: The rule.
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
        return await self._ask(
            models.AutoModerationRule,
            "PATCH",
            f"/guilds/{values.number(guild_id)}"
            f"/auto-moderation/rules/{values.number(rule_id)}",
            json=values.given(
                name=name,
                event_type=event_type,
                trigger_metadata=values.trigger(trigger_metadata),
                actions=actions,
                enabled=enabled,
                exempt_roles=values.snowflakes(exempt_roles),
                exempt_channels=values.snowflakes(exempt_channels),
            ),
            reason=reason,
        )

    async def delete_auto_moderation_rule(
        self, guild_id: int, rule_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a rule of Discord's AutoMod for good.

        The bot needs the permission MANAGE_GUILD.
        """
        await self.request(
            "DELETE",
            f"/guilds/{values.number(guild_id)}"
            f"/auto-moderation/rules/{values.number(rule_id)}",
            reason=reason,
        )
