"""Accounts on other services that people link to Discord."""

from collections.abc import Mapping

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import locales
from phobos.models.guilds import integrations as integrations_lib


class ConnectionService(enums.OpenTextEnum):
    """A service that people can link to Discord."""

    AMAZON_MUSIC = "amazon-music"
    BATTLENET = "battlenet"
    """Discord stopped sending it in September 2026."""

    BLUESKY = "bluesky"
    BUNGIE = "bungie"
    CRUNCHYROLL = "crunchyroll"
    DOMAIN = "domain"
    """A website of their own."""

    EBAY = "ebay"
    EPIC_GAMES = "epicgames"
    FACEBOOK = "facebook"
    GITHUB = "github"
    INSTAGRAM = "instagram"
    """Only old ones. Nobody can add it any more."""

    LEAGUE_OF_LEGENDS = "leagueoflegends"
    """Discord stopped sending it in July 2026."""

    LETTERBOXD = "letterboxd"
    MASTODON = "mastodon"
    PAYPAL = "paypal"
    PLAYSTATION = "playstation"
    REDDIT = "reddit"
    RIOT_GAMES = "riotgames"
    """Discord stopped sending it in July 2026."""

    ROBLOX = "roblox"
    SKYPE = "skype"
    """Only old ones. Nobody can add it any more."""

    SPOTIFY = "spotify"
    STEAM = "steam"
    TIKTOK = "tiktok"
    TWITCH = "twitch"
    TWITTER = "twitter"
    """Now called X."""

    XBOX = "xbox"
    YOUTUBE = "youtube"


class ConnectionVisibility(enums.OpenEnum):
    """Who can see a linked account."""

    NONE = 0
    """Only the person who linked it."""

    EVERYONE = 1


class Connection(base.Model, frozen=True, kw_only=True):
    """An account on another service that someone linked to Discord.

    A bot sees it only after the person signed in with the OAuth2 scope
    `connections`.
    """

    id: str
    """The ID on the other service, so it can be any text."""

    name: str | None = None
    type: ConnectionService | None = None
    revoked: bool = False
    """Whether the other service no longer lets Discord in."""

    integrations: tuple[integrations_lib.Integration, ...] = ()
    """Where servers use this account, such as for its subscribers."""

    verified: bool = False
    friend_sync: bool = False
    """Whether Discord looks for the person's friends there."""

    show_activity: bool = False
    """Whether others see what the person does there."""

    two_way_link: bool = False
    """Whether an OAuth2 token of the other service belongs to it."""

    visibility: ConnectionVisibility = ConnectionVisibility.NONE


class ApplicationRoleConnectionMetadataType(enums.OpenEnum):
    """How a server compares a value of a person with its own one.

    A value about someone always stands on the left: with
    `INTEGER_GREATER_THAN_OR_EQUAL`, they need at least as much as the
    server asks for. A date is compared with a number of days ago.
    """

    INTEGER_LESS_THAN_OR_EQUAL = 1
    INTEGER_GREATER_THAN_OR_EQUAL = 2
    INTEGER_EQUAL = 3
    INTEGER_NOT_EQUAL = 4
    DATETIME_LESS_THAN_OR_EQUAL = 5
    """The date is at least as long ago as the server asks for."""

    DATETIME_GREATER_THAN_OR_EQUAL = 6
    """The date is not longer ago than the server asks for."""

    BOOLEAN_EQUAL = 7
    """The value is 1, which means yes."""

    BOOLEAN_NOT_EQUAL = 8
    """The value is not 1."""


class ApplicationRoleConnectionMetadata(base.Model, frozen=True, kw_only=True):
    """One thing that a server can ask for before it gives a role.

    An app has up to 5 of them, such as the level in a game. People get
    the role when the app knows enough about them.
    """

    type: ApplicationRoleConnectionMetadataType
    key: str
    """The key in `ApplicationRoleConnection.metadata`.

    Up to 50 characters: `a` to `z`, digits and `_`.
    """

    name: str
    """Up to 100 characters."""

    name_localizations: Mapping[locales.Locale, str] | None = None
    description: str
    """Up to 200 characters."""

    description_localizations: Mapping[locales.Locale, str] | None = None


class ApplicationRoleConnection(base.Model, frozen=True, kw_only=True):
    """What an app knows about someone, so that servers give a role.

    It needs the OAuth2 scope `role_connections.write` from the person.
    """

    platform_name: str | None = None
    """The game or website of the app, with up to 50 characters."""

    platform_username: str | None = None
    """The name of the person there, with up to 100 characters."""

    metadata: Mapping[str, str] = {}
    """The values, all as text with up to 100 characters.

    The keys are those of `ApplicationRoleConnectionMetadata`.
    """
