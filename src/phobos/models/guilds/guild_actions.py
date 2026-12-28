"""What a bot can do with a server."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
import datetime
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import unique
from phobos.models.guilds import guild_expressions
from phobos.models.guilds import guild_people
from phobos.models.guilds import guild_places
from phobos.models.guilds import guild_ranks

if TYPE_CHECKING:
    from phobos.models.basics import locales
    from phobos.models.channels import channels as channels_lib
    from phobos.models.channels import webhooks
    from phobos.models.guilds import features
    from phobos.models.guilds import guilds
    from phobos.models.guilds import invites
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.guilds import schedules
    from phobos.models.guilds import templates
    from phobos.models.moderation import audit_logs
    from phobos.models.moderation import auto_moderation
    from phobos.models.sending import inputs


class GuildActions(
    guild_people.GuildPeopleActions,
    guild_places.GuildPlaceActions,
    guild_expressions.GuildExpressionActions,
    guild_ranks.GuildRankActions,
):
    """The methods of a server."""

    __slots__ = ()

    async def fetch(
        self, *, with_counts: inputs.Maybe[bool] = msgspec.UNSET
    ) -> guilds.Guild:
        """Asks Discord for this server as it is now.

        Its channels and its people are not in the answer.

        Args:
            with_counts: Whether to tell about how many members there
                are and how many are online.
        """
        return await self._client.get_guild(self.id, with_counts=with_counts)

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        description: inputs.Maybe[str | None] = msgspec.UNSET,
        icon: inputs.Maybe[bytes | None] = msgspec.UNSET,
        banner: inputs.Maybe[bytes | None] = msgspec.UNSET,
        splash: inputs.Maybe[bytes | None] = msgspec.UNSET,
        discovery_splash: inputs.Maybe[bytes | None] = msgspec.UNSET,
        verification_level: inputs.Maybe[
            guilds.VerificationLevel | None
        ] = msgspec.UNSET,
        default_message_notifications: inputs.Maybe[
            guilds.DefaultMessageNotificationLevel | None
        ] = msgspec.UNSET,
        explicit_content_filter: inputs.Maybe[
            guilds.ExplicitContentFilterLevel | None
        ] = msgspec.UNSET,
        afk_channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        afk_timeout: inputs.Maybe[int] = msgspec.UNSET,
        system_channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        system_channel_flags: inputs.Maybe[
            guilds.SystemChannelFlags
        ] = msgspec.UNSET,
        rules_channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        public_updates_channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        safety_alerts_channel_id: inputs.Maybe[int | None] = msgspec.UNSET,
        preferred_locale: inputs.Maybe[locales.Locale | None] = msgspec.UNSET,
        features: inputs.Maybe[
            Sequence[features.GuildFeature]
        ] = msgspec.UNSET,
        premium_progress_bar_enabled: inputs.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> guilds.Guild:
        """Changes the settings of this server.

        What you leave out stays as it is. To turn `COMMUNITY` on or off
        in `features`, the bot needs ADMINISTRATOR.

        The bot needs the permission MANAGE_GUILD.

        Args:
            name: From 2 to 100 characters.
            description: What it is about.
            icon: The bytes of its picture. None removes it.
            banner: The bytes of the wide picture above the channels.
                Needs the feature `BANNER`.
            splash: The bytes of the picture behind an invite. Needs the
                feature `INVITE_SPLASH`.
            discovery_splash: The bytes of the picture for people who
                look for servers. Needs the feature `DISCOVERABLE`.
            verification_level: What people must have before they can
                write.
            default_message_notifications: Whether people hear about
                every message or only about mentions.
            explicit_content_filter: Whose pictures Discord checks.
            afk_channel_id: Where people go who say nothing in a call.
                None turns it off.
            afk_timeout: After how many seconds that happens: 60, 300,
                900, 1800 or 3600.
            system_channel_id: Where Discord greets new members. None
                turns it off.
            system_channel_flags: Which of these messages are off, all
                together.
            rules_channel_id: Where the rules are. Only for a community.
            public_updates_channel_id: Where Discord writes to the
                moderators. Only for a community.
            safety_alerts_channel_id: Where Discord warns the
                moderators. Only for a community.
            preferred_locale: The language of a community.
            features: What is turned on, all together. Only a few of
                them can change.
            premium_progress_bar_enabled: Whether everyone sees how many
                boosts are missing.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild(
            self.id,
            name=name,
            description=description,
            icon=icon,
            banner=banner,
            splash=splash,
            discovery_splash=discovery_splash,
            verification_level=verification_level,
            default_message_notifications=default_message_notifications,
            explicit_content_filter=explicit_content_filter,
            afk_channel_id=afk_channel_id,
            afk_timeout=afk_timeout,
            system_channel_id=system_channel_id,
            system_channel_flags=system_channel_flags,
            rules_channel_id=rules_channel_id,
            public_updates_channel_id=public_updates_channel_id,
            safety_alerts_channel_id=safety_alerts_channel_id,
            preferred_locale=preferred_locale,
            features=features,
            premium_progress_bar_enabled=premium_progress_bar_enabled,
            reason=reason,
        )

    async def leave(self) -> None:
        """Takes the bot out of this server.

        Only a person can bring it back.
        """
        await self._client.leave_guild(self.id)

    async def create_scheduled_event(
        self,
        *,
        name: str,
        entity_type: schedules.GuildScheduledEventEntityType,
        scheduled_start_time: datetime.datetime,
        privacy_level: schedules.GuildScheduledEventPrivacyLevel,
        channel_id: inputs.Maybe[int] = msgspec.UNSET,
        entity_metadata: inputs.Maybe[
            schedules.GuildScheduledEventEntityMetadata
        ] = msgspec.UNSET,
        scheduled_end_time: inputs.Maybe[datetime.datetime] = msgspec.UNSET,
        description: inputs.Maybe[str] = msgspec.UNSET,
        image: inputs.Maybe[bytes] = msgspec.UNSET,
        recurrence_rule: inputs.Maybe[
            schedules.RecurrenceRule
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> schedules.GuildScheduledEvent:
        """Plans an event. A server can have 100 of them.

        In a call, the bot also needs VIEW_CHANNEL and CONNECT there. On
        a stage it needs MANAGE_CHANNELS, MUTE_MEMBERS and MOVE_MEMBERS.

        The bot needs the permission CREATE_EVENTS.

        Args:
            name: Up to 100 characters.
            entity_type: Whether it is on a stage, in a call or
                somewhere else.
            scheduled_start_time: When it starts.
            privacy_level: Who can see it. There is only `GUILD_ONLY`.
            channel_id: The stage or the call. `EXTERNAL` has none.
            entity_metadata: The place. Only `EXTERNAL` has one, and it
                must.
            scheduled_end_time: When it ends. `EXTERNAL` must have this.
            description: What happens there, up to 1,000 characters.
            image: The bytes of a wide picture.
            recurrence_rule: How it comes back, such as every week.
            reason: The text for the server's audit log.
        """
        return await self._client.create_guild_scheduled_event(
            self.id,
            name=name,
            entity_type=entity_type,
            scheduled_start_time=scheduled_start_time,
            privacy_level=privacy_level,
            channel_id=channel_id,
            entity_metadata=entity_metadata,
            scheduled_end_time=scheduled_end_time,
            description=description,
            image=image,
            recurrence_rule=recurrence_rule,
            reason=reason,
        )

    async def fetch_scheduled_events(
        self, *, with_user_count: inputs.Maybe[bool] = msgspec.UNSET
    ) -> list[schedules.GuildScheduledEvent]:
        """Returns the planned events of this server.

        Events in a channel that the bot cannot see are missing.

        Args:
            with_user_count: Whether to tell how many people want to
                hear about each.
        """
        return await self._client.list_scheduled_events_for_guild(
            self.id, with_user_count=with_user_count
        )

    async def create_auto_moderation_rule(
        self,
        *,
        name: str,
        event_type: auto_moderation.AutoModerationEventType,
        trigger_type: auto_moderation.AutoModerationTriggerType,
        actions: Sequence[auto_moderation.AutoModerationAction],
        trigger_metadata: inputs.Maybe[
            auto_moderation.AutoModerationTriggerMetadata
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
        """Makes a rule for Discord's AutoMod.

        The bot needs the permission MANAGE_GUILD.

        Args:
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
        return await self._client.create_auto_moderation_rule(
            self.id,
            name=name,
            event_type=event_type,
            trigger_type=trigger_type,
            actions=actions,
            trigger_metadata=trigger_metadata,
            enabled=enabled,
            exempt_roles=unique.find_ids(exempt_roles),
            exempt_channels=unique.find_ids(exempt_channels),
            reason=reason,
        )

    async def fetch_auto_moderation_rules(
        self,
    ) -> list[auto_moderation.AutoModerationRule]:
        """Returns what Discord's AutoMod forbids in this server.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._client.list_auto_moderation_rules_for_guild(self.id)

    async def create_template(
        self,
        *,
        name: str,
        description: inputs.Maybe[str | None] = msgspec.UNSET,
    ) -> templates.GuildTemplate:
        """Makes a template of this server: its channels and its roles.

        Anyone with its code can start a new server like this one. A
        server can have only one template.

        The bot needs the permission MANAGE_GUILD.

        Args:
            name: Up to 100 characters.
            description: What it is for, up to 120 characters.
        """
        return await self._client.create_guild_template(
            self.id, name=name, description=description
        )

    async def fetch_invites(self) -> list[invites.Invite]:
        """Returns all invites of this server.

        The bot needs the permission MANAGE_GUILD or VIEW_AUDIT_LOG.
        Only with the first one it learns how often each was used.
        """
        return await self._client.get_guild_invites(self.id)

    async def fetch_webhooks(self) -> list[webhooks.Webhook]:
        """Returns the webhooks of this server.

        The bot needs the permission MANAGE_WEBHOOKS.
        """
        return await self._client.get_guild_webhooks(self.id)

    def fetch_audit_log(
        self,
        *,
        user_id: inputs.Maybe[int] = msgspec.UNSET,
        target_id: inputs.Maybe[int] = msgspec.UNSET,
        action_type: inputs.Maybe[audit_logs.AuditLogEvent] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[audit_logs.AuditLogEntry]:
        """Reads who changed what in this server, the newest first.

        The bot needs the permission VIEW_AUDIT_LOG.

        Args:
            user_id: Only what this person did.
            target_id: Only what happened to this person, channel or
                other thing.
            action_type: Only one kind of change.
            most: How many to read. Without it, all of them.
        """
        return self._client.guild_audit_log(
            self.id,
            user_id=user_id,
            target_id=target_id,
            action_type=action_type,
            most=most,
        )
