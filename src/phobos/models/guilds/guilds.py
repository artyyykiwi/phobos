"""Servers. Discord calls a server a guild."""

import datetime
import enum
from typing import override

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import links
from phobos.models.basics import locales
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.channels import channels as channels_lib
from phobos.models.expressions import emojis as emojis_lib
from phobos.models.expressions import stickers as stickers_lib
from phobos.models.guilds import features as features_lib
from phobos.models.guilds import guild_actions
from phobos.models.guilds import onboarding
from phobos.models.guilds import roles as roles_lib


class VerificationLevel(enums.OpenEnum):
    """What people need before they can talk in a server."""

    NONE = 0
    LOW = 1
    """An email address that they confirmed."""

    MEDIUM = 2
    """An account that is older than 5 minutes."""

    HIGH = 3
    """More than 10 minutes in this server."""

    VERY_HIGH = 4
    """A phone number that they confirmed."""


class DefaultMessageNotificationLevel(enums.OpenEnum):
    """What notifies the people who did not choose it themselves."""

    ALL_MESSAGES = 0
    ONLY_MENTIONS = 1


class ExplicitContentFilterLevel(enums.OpenEnum):
    """Whose pictures and videos Discord checks for explicit content."""

    DISABLED = 0
    """Nobody's."""

    MEMBERS_WITHOUT_ROLES = 1
    ALL_MEMBERS = 2


class GuildMFALevel(enums.OpenEnum):
    """Whether moderators need a second step when they log in."""

    NONE = 0
    ELEVATED = 1
    """They cannot moderate without it."""


class GuildAgeRestrictionLevel(enums.OpenEnum):
    """Whether a server is only for adults."""

    DEFAULT = 0
    EXPLICIT = 1
    SAFE = 2
    AGE_RESTRICTED = 3


class GuildPremiumTier(enums.OpenEnum):
    """What a server has unlocked with its boosts."""

    NONE = 0
    TIER_1 = 1
    TIER_2 = 2
    TIER_3 = 3


class SystemChannelFlags(enum.IntFlag):
    """What Discord does not write into the system channel."""

    SUPPRESS_JOIN_NOTIFICATIONS = 1 << 0
    """No message when someone joins."""

    SUPPRESS_PREMIUM_SUBSCRIPTIONS = 1 << 1
    """No message when someone boosts the server."""

    SUPPRESS_GUILD_REMINDER_NOTIFICATIONS = 1 << 2
    """No tips for setting up the server."""

    SUPPRESS_JOIN_NOTIFICATION_REPLIES = 1 << 3
    """No button that greets a new member with a sticker."""

    SUPPRESS_ROLE_SUBSCRIPTION_PURCHASE_NOTIFICATIONS = 1 << 4
    """No message when someone buys or renews a role subscription."""

    SUPPRESS_ROLE_SUBSCRIPTION_PURCHASE_NOTIFICATION_REPLIES = 1 << 5
    """No button that answers a role subscription with a sticker."""


class IncidentsData(base.Model, frozen=True, kw_only=True):
    """What a server has paused, because of a raid or spam."""

    invites_disabled_until: datetime.datetime | None = None
    """Nobody can join before this. At most 24 hours ahead."""

    dms_disabled_until: datetime.datetime | None = None
    """Direct messages between members are off before this. At most 24
    hours ahead.
    """

    dm_spam_detected_at: datetime.datetime | None = None
    raid_detected_at: datetime.datetime | None = None


class GuildPreview(unique.Unique, frozen=True, kw_only=True):
    """What a public server shows to people who are not in it."""

    name: str = ""
    """From 2 to 100 characters."""

    icon: str | None = None
    """The name of the picture. `icon_url` is the whole address."""

    splash: str | None = None
    """The name of the picture. `splash_url` is the whole address."""

    discovery_splash: str | None = None
    """The name of the picture. `discovery_splash_url` is the whole
    address.
    """

    home_header: str | None = None
    """The name of the picture above the Server Guide. Discord does not
    say where it keeps the file.
    """

    description: str | None = None
    features: tuple[features_lib.GuildFeature, ...] = ()
    """What the server has unlocked or switched on."""

    emojis: tuple[emojis_lib.Emoji, ...] = ()
    stickers: tuple[stickers_lib.Sticker, ...] = ()
    approximate_member_count: int | None = None
    """About how many people are in it. A `Guild` has this only when the
    request asked for counts.
    """

    approximate_presence_count: int | None = None
    """About how many of them are not offline."""

    @override
    def __str__(self) -> str:
        """Returns the name. An `unavailable` server has only an ID."""
        return self.name or f"{type(self).__name__} {int(self.id)}"

    @property
    def icon_url(self) -> str | None:
        """The round picture of the server."""
        if self.icon is None:
            return None
        return images.find_image(f"icons/{int(self.id)}", self.icon)

    @property
    def splash_url(self) -> str | None:
        """The picture behind an invite."""
        if self.splash is None:
            return None
        return images.find_image(f"splashes/{int(self.id)}", self.splash)

    @property
    def discovery_splash_url(self) -> str | None:
        """The picture in Discord's list of public servers."""
        if self.discovery_splash is None:
            return None
        return images.find_image(
            f"discovery-splashes/{int(self.id)}", self.discovery_splash
        )


class Guild(
    guild_actions.GuildActions, GuildPreview, frozen=True, kw_only=True
):
    """A server.

    Many places hold only a part of one. A server that is `unavailable`
    has nothing but its `id`. The people, threads and calls in it come
    with the event `GuildCreate`.
    """

    unavailable: bool = False
    """Whether Discord has a problem with it, or has not sent it yet."""

    banner: str | None = None
    """The name of the picture. `banner_url` is the whole address."""

    owner_id: snowflakes.Snowflake | None = None
    application_id: snowflakes.Snowflake | None = None
    """The app that made this server. None if a person did."""

    preferred_locale: locales.Locale | None = None
    """The language in which Discord writes to this server."""

    owner: bool | None = None
    """Whether the server belongs to whoever made the request. Only the
    list of someone's own servers says so.
    """

    permissions: permissions_lib.Permissions | None = None
    """What whoever made the request may do in the whole server. Only
    the list of someone's own servers says so.
    """

    roles: tuple[roles_lib.Role, ...] = ()

    verification_level: VerificationLevel | None = None
    default_message_notifications: DefaultMessageNotificationLevel | None = (
        None
    )
    explicit_content_filter: ExplicitContentFilterLevel | None = None
    mfa_level: GuildMFALevel | None = None
    nsfw_level: GuildAgeRestrictionLevel | None = None
    nsfw: bool | None = None
    """Older than `nsfw_level`, which says more."""

    incidents_data: IncidentsData | None = None

    system_channel_id: snowflakes.Snowflake | None = None
    """Where Discord tells that someone joined or boosted."""

    system_channel_flags: SystemChannelFlags = SystemChannelFlags(0)
    rules_channel_id: snowflakes.Snowflake | None = None
    """Only a community has it."""

    public_updates_channel_id: snowflakes.Snowflake | None = None
    """Where Discord writes to the moderators of a community."""

    safety_alerts_channel_id: snowflakes.Snowflake | None = None
    """Where Discord warns the moderators of a community."""

    afk_channel_id: snowflakes.Snowflake | None = None
    """Where people go who do nothing in a voice channel."""

    afk_timeout: int | None = None
    """After how many seconds that happens."""

    region: str | None = None
    """Old. Every voice channel has a region of its own now."""

    widget_enabled: bool | None = None
    """None when Discord sent only a part of the server."""

    widget_channel_id: snowflakes.Snowflake | None = None
    """Where an invite from the widget leads. None means no invite."""

    vanity_url_code: str | None = None
    """The end of the invite link that the server chose for itself."""

    welcome_screen: onboarding.WelcomeScreen | None = None
    """What a community shows to new members. Only the server of an
    invite has this.
    """

    premium_tier: GuildPremiumTier | None = None
    premium_subscription_count: int | None = None
    """How many boosts it has now."""

    premium_progress_bar_enabled: bool | None = None
    """Whether everyone sees how many boosts the next tier needs. None
    when Discord sent only a part of the server.
    """

    premium_progress_bar_enabled_user_updated_at: datetime.datetime | None = (
        None
    )
    """When someone last switched that bar."""

    max_presences: int | None = None
    """How many people can be online. Only the largest servers tell."""

    max_members: int | None = None
    max_video_channel_users: int | None = None
    max_stage_video_channel_users: int | None = None

    channels: tuple[channels_lib.Channel, ...] = ()
    """Only the event `GuildCreate` and the cache have them. In the
    answer to a REST call, this is always empty.

    Those that the bot may not see are `is_hidden`.
    """

    @property
    def banner_url(self) -> str | None:
        """The wide picture above the list of channels."""
        if self.banner is None:
            return None
        return images.find_image(f"banners/{int(self.id)}", self.banner)

    @property
    def vanity_url(self) -> str | None:
        """The invite link that the server chose for itself."""
        if self.vanity_url_code is None:
            return None
        return links.find_invite(self.vanity_url_code)


class VanityURLError(base.Model, frozen=True, kw_only=True):
    """Why Discord has a problem with a server's own invite link."""

    message: str = ""
    code: int | None = None


class VanityURL(base.Model, frozen=True, kw_only=True):
    """The invite link that a server chose for itself."""

    code: str | None = None
    """The end of the link. None when the server has no such link."""

    uses: int = 0
    """How many people joined with it."""

    error: VanityURLError | None = None
    """Discord does not document when this is there."""

    @property
    def url(self) -> str | None:
        """The whole link."""
        return None if self.code is None else links.find_invite(self.code)
