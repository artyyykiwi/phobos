"""The calls about servers and their settings."""

from collections.abc import Sequence

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import values


class GuildMethods(base.Caller):
    """The calls about servers and their settings."""

    async def get_guild(
        self, guild_id: int, *, with_counts: models.Maybe[bool] = msgspec.UNSET
    ) -> models.Guild:
        """Returns a server that the bot is in.

        It has the roles and emojis, but no channels and no members.

        Args:
            guild_id: The server.
            with_counts: Whether to tell about how many members there
                are and how many are online.
        """
        return await self._ask(
            models.Guild,
            "GET",
            f"/guilds/{values.number(guild_id)}",
            query=values.given(with_counts=with_counts),
        )

    async def get_guild_preview(self, guild_id: int) -> models.GuildPreview:
        """Returns what people see before they join.

        It also works for a server without the bot, if everyone can find
        it.
        """
        return await self._ask(
            models.GuildPreview,
            "GET",
            f"/guilds/{values.number(guild_id)}/preview",
        )

    async def modify_guild(
        self,
        guild_id: int,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        description: models.Maybe[str | None] = msgspec.UNSET,
        icon: models.Maybe[bytes | None] = msgspec.UNSET,
        banner: models.Maybe[bytes | None] = msgspec.UNSET,
        splash: models.Maybe[bytes | None] = msgspec.UNSET,
        discovery_splash: models.Maybe[bytes | None] = msgspec.UNSET,
        verification_level: models.Maybe[
            models.VerificationLevel | None
        ] = msgspec.UNSET,
        default_message_notifications: models.Maybe[
            models.DefaultMessageNotificationLevel | None
        ] = msgspec.UNSET,
        explicit_content_filter: models.Maybe[
            models.ExplicitContentFilterLevel | None
        ] = msgspec.UNSET,
        afk_channel_id: models.Maybe[int | None] = msgspec.UNSET,
        afk_timeout: models.Maybe[int] = msgspec.UNSET,
        system_channel_id: models.Maybe[int | None] = msgspec.UNSET,
        system_channel_flags: models.Maybe[
            models.SystemChannelFlags
        ] = msgspec.UNSET,
        rules_channel_id: models.Maybe[int | None] = msgspec.UNSET,
        public_updates_channel_id: models.Maybe[int | None] = msgspec.UNSET,
        safety_alerts_channel_id: models.Maybe[int | None] = msgspec.UNSET,
        preferred_locale: models.Maybe[models.Locale | None] = msgspec.UNSET,
        features: models.Maybe[Sequence[models.GuildFeature]] = msgspec.UNSET,
        premium_progress_bar_enabled: models.Maybe[bool] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Guild:
        """Changes the settings of a server.

        What you leave out stays as it is. To turn `COMMUNITY` on or off
        in `features`, the bot needs ADMINISTRATOR.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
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
        return await self._ask(
            models.Guild,
            "PATCH",
            f"/guilds/{values.number(guild_id)}",
            json=values.given(
                name=name,
                description=description,
                icon=values.picture(icon),
                banner=values.picture(banner),
                splash=values.picture(splash),
                discovery_splash=values.picture(discovery_splash),
                verification_level=verification_level,
                default_message_notifications=default_message_notifications,
                explicit_content_filter=explicit_content_filter,
                afk_channel_id=values.snowflake(afk_channel_id),
                afk_timeout=afk_timeout,
                system_channel_id=values.snowflake(system_channel_id),
                system_channel_flags=system_channel_flags,
                rules_channel_id=values.snowflake(rules_channel_id),
                public_updates_channel_id=values.snowflake(
                    public_updates_channel_id
                ),
                safety_alerts_channel_id=values.snowflake(
                    safety_alerts_channel_id
                ),
                preferred_locale=preferred_locale,
                features=features,
                premium_progress_bar_enabled=premium_progress_bar_enabled,
            ),
            reason=reason,
        )

    async def get_guild_vanity_url(self, guild_id: int) -> models.VanityURL:
        """Returns the server's own invite, and how often it was used.

        Its `code` is None if the server has none.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.VanityURL,
            "GET",
            f"/guilds/{values.number(guild_id)}/vanity-url",
        )

    async def get_guild_voice_regions(
        self, guild_id: int
    ) -> list[models.VoiceRegion]:
        """Returns where the calls of a server can run.

        A few servers have more places than `list_voice_regions`
        returns.
        """
        return await self._ask(
            list[models.VoiceRegion],
            "GET",
            f"/guilds/{values.number(guild_id)}/regions",
        )

    async def get_guild_integrations(
        self, guild_id: int
    ) -> list[models.Integration]:
        """Returns the apps and services of a server, up to 50.

        Discord does not tell about the others.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            list[models.Integration],
            "GET",
            f"/guilds/{values.number(guild_id)}/integrations",
        )

    async def delete_guild_integration(
        self, guild_id: int, integration_id: int, *, reason: str | None = None
    ) -> None:
        """Removes an app or a service from a server.

        Its bot has to leave, and its webhooks are deleted.

        The bot needs the permission MANAGE_GUILD.
        """
        await self.request(
            "DELETE",
            f"/guilds/{values.number(guild_id)}"
            f"/integrations/{values.number(integration_id)}",
            reason=reason,
        )

    async def get_guild_widget_settings(
        self, guild_id: int
    ) -> models.GuildWidgetSettings:
        """Returns whether a server has a widget for websites.

        The bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.GuildWidgetSettings,
            "GET",
            f"/guilds/{values.number(guild_id)}/widget",
        )

    async def modify_guild_widget(
        self,
        guild_id: int,
        *,
        enabled: models.Maybe[bool | None] = msgspec.UNSET,
        channel_id: models.Maybe[int | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.GuildWidgetSettings:
        """Turns the widget for websites on or off.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            enabled: Whether websites can show it.
            channel_id: Where its invite leads to. None means that it
                has no invite.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.GuildWidgetSettings,
            "PATCH",
            f"/guilds/{values.number(guild_id)}/widget",
            json=values.given(
                enabled=enabled, channel_id=values.snowflake(channel_id)
            ),
            reason=reason,
        )

    async def get_guild_widget(self, guild_id: int) -> models.GuildWidget:
        """Returns what the widget shows: who is online, and more.

        It works only while the widget is on, and it can make a new
        invite.
        """
        return await self._ask(
            models.GuildWidget,
            "GET",
            f"/guilds/{values.number(guild_id)}/widget.json",
        )

    async def get_guild_widget_image(
        self,
        guild_id: int,
        *,
        style: models.Maybe[models.GuildWidgetStyle] = msgspec.UNSET,
    ) -> bytes:
        """Returns a PNG picture of the server for a website.

        Args:
            guild_id: The server.
            style: How it looks. Without this, the small `SHIELD`.
        """
        return await self.request(
            "GET",
            f"/guilds/{values.number(guild_id)}/widget.png",
            query=values.given(style=style),
        )

    async def get_guild_welcome_screen(
        self, guild_id: int
    ) -> models.WelcomeScreen:
        """Returns what new members of a community see first.

        While it is off, the bot needs the permission MANAGE_GUILD.
        """
        return await self._ask(
            models.WelcomeScreen,
            "GET",
            f"/guilds/{values.number(guild_id)}/welcome-screen",
        )

    async def modify_guild_welcome_screen(
        self,
        guild_id: int,
        *,
        enabled: models.Maybe[bool | None] = msgspec.UNSET,
        description: models.Maybe[str | None] = msgspec.UNSET,
        welcome_channels: models.Maybe[
            Sequence[models.WelcomeScreenChannel] | None
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.WelcomeScreen:
        """Changes what new members of a community see first.

        The bot needs the permission MANAGE_GUILD.

        Args:
            guild_id: The server.
            enabled: Whether people see it.
            description: What the server is about.
            welcome_channels: The channels to look at first, up to five.
                Write each ID as `models.Snowflake(5)`.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.WelcomeScreen,
            "PATCH",
            f"/guilds/{values.number(guild_id)}/welcome-screen",
            json=values.given(
                enabled=enabled,
                description=description,
                welcome_channels=welcome_channels,
            ),
            reason=reason,
        )

    async def get_guild_onboarding(
        self, guild_id: int
    ) -> models.GuildOnboarding:
        """Returns the questions that new members answer."""
        return await self._ask(
            models.GuildOnboarding,
            "GET",
            f"/guilds/{values.number(guild_id)}/onboarding",
        )

    async def modify_guild_onboarding(
        self,
        guild_id: int,
        *,
        prompts: models.Maybe[
            Sequence[models.OnboardingPrompt]
        ] = msgspec.UNSET,
        default_channel_ids: models.Maybe[Sequence[int]] = msgspec.UNSET,
        enabled: models.Maybe[bool] = msgspec.UNSET,
        mode: models.Maybe[models.OnboardingMode] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.GuildOnboarding:
        """Changes the questions that new members answer.

        To be on, it needs at least seven channels for everyone, and
        people must be able to write in five of them.

        The bot needs the permissions MANAGE_GUILD and MANAGE_ROLES.

        Args:
            guild_id: The server.
            prompts: All questions together, also the old ones. A new
                question or answer gets any `id` that no other one has,
                such as `models.Snowflake(1)`.
            default_channel_ids: The channels that everyone gets, all
                together.
            enabled: Whether people see the questions.
            mode: Whether channels behind a question count for the
                seven.
            reason: The text for the server's audit log.
        """
        return await self._ask(
            models.GuildOnboarding,
            "PUT",
            f"/guilds/{values.number(guild_id)}/onboarding",
            json=values.given(
                prompts=values.prompts(prompts),
                default_channel_ids=values.snowflakes(default_channel_ids),
                enabled=enabled,
                mode=mode,
            ),
            reason=reason,
        )

    async def get_guild_new_member_welcome(
        self, guild_id: int
    ) -> models.GuildHomeSettings | None:
        """Returns the guide for new members, or None without one.

        Discord does not explain this call in its documentation yet.
        """
        path = f"/guilds/{values.number(guild_id)}/new-member-welcome"
        raw = await self.request("GET", path)
        return self._read(raw, models.GuildHomeSettings, path) if raw else None
