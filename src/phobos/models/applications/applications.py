"""Apps. Every bot belongs to one."""

from collections.abc import Mapping
import enum
from typing import Final

import msgspec

from phobos import permissions as permissions_lib
from phobos.models.applications import scopes as scopes_lib
from phobos.models.applications import teams
from phobos.models.basics import base
from phobos.models.basics import connected
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.guilds import guilds
from phobos.models.users import users


class ApplicationIntegrationType(enums.OpenEnum):
    """Where an app is installed."""

    GUILD_INSTALL = 0
    """In a server. Everyone there can see it."""

    USER_INSTALL = 1
    """With one person. Only they see it, but in all their chats."""


class ApplicationEventWebhookStatus(enums.OpenEnum):
    """Whether Discord sends events to the web server of an app."""

    DISABLED = 1
    ENABLED = 2
    DISABLED_BY_DISCORD = 3
    """Mostly because the app did not react to them."""


class WebhookEventType(enums.OpenTextEnum):
    """An event that Discord can send to the web server of an app."""

    APPLICATION_AUTHORIZED = "APPLICATION_AUTHORIZED"
    """Someone installed the app, or signed in with it."""

    APPLICATION_DEAUTHORIZED = "APPLICATION_DEAUTHORIZED"
    """Someone removed the app from their account."""

    ENTITLEMENT_CREATE = "ENTITLEMENT_CREATE"
    ENTITLEMENT_UPDATE = "ENTITLEMENT_UPDATE"
    ENTITLEMENT_DELETE = "ENTITLEMENT_DELETE"
    QUEST_USER_ENROLLMENT = "QUEST_USER_ENROLLMENT"
    """Someone started a quest. Discord does not send it yet."""

    LOBBY_MESSAGE_CREATE = "LOBBY_MESSAGE_CREATE"
    LOBBY_MESSAGE_UPDATE = "LOBBY_MESSAGE_UPDATE"
    LOBBY_MESSAGE_DELETE = "LOBBY_MESSAGE_DELETE"
    GAME_DIRECT_MESSAGE_CREATE = "GAME_DIRECT_MESSAGE_CREATE"
    """Someone wrote a DM while one of the two was in the game."""

    GAME_DIRECT_MESSAGE_UPDATE = "GAME_DIRECT_MESSAGE_UPDATE"
    GAME_DIRECT_MESSAGE_DELETE = "GAME_DIRECT_MESSAGE_DELETE"


class ApplicationFlags(enum.IntFlag):
    """What Discord says about an app, such as its intents.

    A bot in fewer than 100 servers has the ones that end in `LIMITED`.
    Properties such as `Application.has_members_intent` look at both.
    """

    APPLICATION_AUTO_MODERATION_RULE_CREATE_BADGE = 1 << 6
    """The app makes rules for AutoMod."""

    GATEWAY_PRESENCE = 1 << 12
    GATEWAY_PRESENCE_LIMITED = 1 << 13
    GATEWAY_GUILD_MEMBERS = 1 << 14
    GATEWAY_GUILD_MEMBERS_LIMITED = 1 << 15
    VERIFICATION_PENDING_GUILD_LIMIT = 1 << 16
    """The app grew in a strange way, so Discord does not verify it."""

    EMBEDDED = 1 << 17
    """The app runs inside Discord, as an activity."""

    GATEWAY_MESSAGE_CONTENT = 1 << 18
    GATEWAY_MESSAGE_CONTENT_LIMITED = 1 << 19
    APPLICATION_COMMAND_BADGE = 1 << 23
    """The app has commands that work in every server."""


class ApplicationType(enums.OpenEnum):
    """What Discord made an app for. A normal app has no type."""

    GUILD_ROLE_SUBSCRIPTIONS = 4
    """Selling roles in one server."""


class ApplicationExplicitContentFilter(enums.OpenEnum):
    """When Discord looks for adult pictures in what an app sends."""

    INHERIT = 0
    """As the server wants it."""

    ALWAYS = 1


class InstallParameters(base.Model, frozen=True, kw_only=True):
    """What an app asks for when someone installs it."""

    scopes: tuple[scopes_lib.OAuth2Scope, ...] = ()
    permissions: permissions_lib.Permissions = permissions_lib.Permissions(0)
    """What the bot may do in the server."""


class ApplicationIntegrationTypeConfiguration(
    base.Model, frozen=True, kw_only=True
):
    """How an app is installed in one of the two places."""

    oauth2_install_parameters: InstallParameters | None = msgspec.field(
        name="oauth2_install_params", default=None
    )


# Large and small bots have different flags for the same intent.
_PRESENCES: Final = (
    ApplicationFlags.GATEWAY_PRESENCE
    | ApplicationFlags.GATEWAY_PRESENCE_LIMITED
)
_MEMBERS: Final = (
    ApplicationFlags.GATEWAY_GUILD_MEMBERS
    | ApplicationFlags.GATEWAY_GUILD_MEMBERS_LIMITED
)
_MESSAGE_CONTENT: Final = (
    ApplicationFlags.GATEWAY_MESSAGE_CONTENT
    | ApplicationFlags.GATEWAY_MESSAGE_CONTENT_LIMITED
)


class Application(unique.Unique, frozen=True, kw_only=True):
    """An app.

    Only a bot that asks about itself gets every field. An app in a
    message or an invite has a few, and the one after connecting has
    nothing but its ID and its flags.
    """

    name: str = ""
    icon: str | None = None
    """The name of the picture. `icon_url` is the whole address."""

    description: str = ""
    type: ApplicationType | None = None
    """None for a normal app."""

    bot: users.User | None = None
    owner: users.User | None = None
    """For an app of a team, use `owner_id` or look into `team`."""

    team: teams.Team | None = None
    """None if one person owns the app, or if Discord left it out.

    Only a bot that asks about itself can be sure.
    """

    flags: ApplicationFlags = ApplicationFlags(0)
    """Only the first 31 of them. `all_flags` has the newer ones too."""

    flags_new: ApplicationFlags = ApplicationFlags(0)
    """All flags, but only where Discord sends this field."""

    verify_key: str = ""
    """The public key, in hex. It proves that a request is Discord's."""

    bot_public: bool | None = None
    """If False, only the owner can add the bot. None if not known."""

    bot_require_code_grant: bool | None = None
    """If True, the bot joins only after a full OAuth2 sign-in.

    None if not known.
    """

    guild_id: snowflakes.Snowflake | None = None
    """A server that belongs to the app, such as the one for support."""

    guild: guilds.Guild | None = None
    tags: tuple[str, ...] = ()
    """Up to 5 words that say what the app does."""

    cover_image: str | None = None
    """The name of the picture. `cover_image_url` is the whole
    address.
    """

    primary_sku_id: snowflakes.Snowflake | None = None
    """What people buy, if the app is a game that Discord sells."""

    slug: str | None = None
    """The end of the address in the store, for a game."""

    terms_of_service_url: str | None = None
    privacy_policy_url: str | None = None
    custom_install_url: str | None = None
    """Where the button "Add App" leads, if not to Discord's page."""

    install_parameters: InstallParameters | None = msgspec.field(
        name="install_params", default=None
    )
    integration_types_configuration: Mapping[
        ApplicationIntegrationType, ApplicationIntegrationTypeConfiguration
    ] = msgspec.field(name="integration_types_config", default={})
    """Where the app can be installed, and what it asks for there."""

    rpc_origins: tuple[str, ...] = ()
    """Websites that may talk to the Discord app on a computer."""

    redirect_uris: tuple[str, ...] = ()
    """Where people may land after they signed in with OAuth2."""

    interactions_endpoint_url: str | None = None
    """The web server that gets interactions.

    None if they come over the gateway.
    """

    role_connections_verification_url: str | None = None
    """The page where people get linked roles."""

    event_webhooks_url: str | None = None
    """The web server that gets events."""

    event_webhooks_status: ApplicationEventWebhookStatus | None = None
    event_webhooks_types: tuple[WebhookEventType, ...] = ()
    explicit_content_filter: ApplicationExplicitContentFilter | None = None
    eligible_oauth2_scopes: tuple[scopes_lib.OAuth2Scope, ...] = ()
    """What the app may ask people for."""

    approximate_guild_count: int | None = None
    approximate_user_install_count: int | None = None
    """How many people installed the app for themselves."""

    approximate_user_authorization_count: int | None = None
    """How many people signed in with OAuth2."""

    max_participants: int | None = None
    """How many people fit into the activity of this app. Discord does
    not explain -1.
    """

    conjure_project_id: snowflakes.Snowflake | None = None
    """Discord does not say what it is."""

    def __post_init__(self) -> None:
        """Says that an app can have a server of its own."""
        super().__post_init__()
        if self.guild is not None:
            connected.move(self.guild, self.guild.id)

    @property
    def icon_url(self) -> str | None:
        """The picture of the app."""
        if self.icon is None:
            return None
        return images.find_image(f"app-icons/{int(self.id)}", self.icon)

    @property
    def cover_image_url(self) -> str | None:
        """The picture on an invite to a game."""
        if self.cover_image is None:
            return None
        return images.find_image(f"app-icons/{int(self.id)}", self.cover_image)

    @property
    def install_url(self) -> str:
        """The page where people add the app."""
        return self.custom_install_url or (
            f"https://discord.com/oauth2/authorize?client_id={int(self.id)}"
        )

    @property
    def owner_id(self) -> snowflakes.Snowflake | None:
        """The person who owns the app, or the team that it is in."""
        if self.team is not None:
            return self.team.owner_user_id
        return None if self.owner is None else self.owner.id

    @property
    def all_flags(self) -> ApplicationFlags:
        """Every flag, whichever of the two fields Discord sent."""
        return self.flags | self.flags_new

    @property
    def has_presences_intent(self) -> bool:
        """Whether the bot may ask for `Intents.GUILD_PRESENCES`."""
        return bool(self.all_flags & _PRESENCES)

    @property
    def has_members_intent(self) -> bool:
        """Whether the bot may ask for `Intents.GUILD_MEMBERS`."""
        return bool(self.all_flags & _MEMBERS)

    @property
    def has_message_content_intent(self) -> bool:
        """Whether the bot may ask for `Intents.MESSAGE_CONTENT`."""
        return bool(self.all_flags & _MESSAGE_CONTENT)
