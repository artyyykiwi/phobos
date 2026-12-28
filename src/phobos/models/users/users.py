"""People and bots, and what they show on their profile."""

import enum
from typing import Any, override

import msgspec

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import locales
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.users import user_actions

# How many default pictures there are, for new and for old names.
_DEFAULT_AVATARS = 6
_OLD_DEFAULT_AVATARS = 5


class UserFlags(enum.IntFlag):
    """Badges and other marks of an account."""

    STAFF = 1 << 0
    """Works for Discord."""

    PARTNER = 1 << 1
    """Owns a server that is a partner of Discord."""

    HYPESQUAD = 1 << 2
    """Helped with events of HypeSquad, Discord's old fan club."""

    BUG_HUNTER_LEVEL_1 = 1 << 3
    HYPESQUAD_ONLINE_HOUSE_1 = 1 << 6
    """Chose the house Bravery in HypeSquad."""

    HYPESQUAD_ONLINE_HOUSE_2 = 1 << 7
    """Chose the house Brilliance in HypeSquad."""

    HYPESQUAD_ONLINE_HOUSE_3 = 1 << 8
    """Chose the house Balance in HypeSquad."""

    PREMIUM_EARLY_SUPPORTER = 1 << 9
    """Paid for Nitro when it was new."""

    TEAM_PSEUDO_USER = 1 << 10
    """Not a person, but a team of developers."""

    BUG_HUNTER_LEVEL_2 = 1 << 14
    VERIFIED_BOT = 1 << 16
    VERIFIED_DEVELOPER = 1 << 17
    """Had a verified bot early on."""

    CERTIFIED_MODERATOR = 1 << 18
    """Was in one of Discord's programs for moderators."""

    BOT_HTTP_INTERACTIONS = 1 << 19
    """A bot without a gateway connection that still looks online."""


class PremiumType(enums.OpenEnum):
    """Which Nitro someone pays for."""

    NONE = 0
    NITRO_CLASSIC = 1
    NITRO = 2
    NITRO_BASIC = 3


class NameplatePalette(enums.OpenTextEnum):
    """Which color someone picked for their nameplate."""

    CRIMSON = "crimson"
    BERRY = "berry"
    SKY = "sky"
    TEAL = "teal"
    FOREST = "forest"
    BUBBLE_GUM = "bubble_gum"
    VIOLET = "violet"
    COBALT = "cobalt"
    CLOVER = "clover"
    LEMON = "lemon"
    WHITE = "white"
    BLACK = "black"


class AvatarDecorationData(base.Model, frozen=True, kw_only=True):
    """A frame around someone's picture."""

    asset: str = ""
    """The name of the file. `url` is the whole address."""

    sku_id: snowflakes.Snowflake | None = None
    """What people buy to get it."""

    @property
    def url(self) -> str:
        """The frame alone, to put on top of the picture."""
        # Many names start with `a_`, but unlike avatars, Discord does
        # not offer these as animated WebP.
        folder = "avatar-decoration-presets"
        return f"{images.HOST}/{folder}/{self.asset}.png"


class Nameplate(base.Model, frozen=True, kw_only=True):
    """A background behind someone's name in the list of members."""

    asset: str = ""
    """A part of an address. Discord does not document the rest."""

    sku_id: snowflakes.Snowflake | None = None
    """What people buy to get it."""

    label: str = ""
    """Discord does not use it yet."""

    palette: NameplatePalette | None = None


class Collectibles(base.Model, frozen=True, kw_only=True):
    """Things that someone collected and shows to others.

    The frame around the picture is not here, but beside it.
    """

    nameplate: Nameplate | None = None


class UserPrimaryGuild(base.Model, frozen=True, kw_only=True):
    """The server whose tag someone wears next to their name."""

    identity_guild_id: snowflakes.Snowflake | None = None
    identity_enabled: bool | None = None
    """Whether the tag is visible.

    False when the person took it off, and None when Discord did, such
    as when the server lost its tags.
    """

    tag: str | None = None
    """Up to 4 characters."""

    badge: str | None = None
    """The name of the picture. `badge_url` is the whole address."""

    @property
    def badge_url(self) -> str | None:
        """The small picture in the tag."""
        if self.identity_guild_id is None or self.badge is None:
            return None
        folder = f"guild-tag-badges/{int(self.identity_guild_id)}"
        return images.find_image(folder, self.badge)


class _WithEmail(base.Model, frozen=True, kw_only=True):
    """The base of a person whose email address may be known.

    `repr` leaves the address out, so that it is in no log by accident.
    """

    @override
    def __repr__(self) -> str:
        fields = [f"{name}={value!r}" for name, value in self.__rich_repr__()]
        return f"{type(self).__name__}({', '.join(fields)})"

    @override
    def __rich_repr__(self) -> list[tuple[str, Any]]:
        fields = msgspec.structs.asdict(self).items()
        return [(name, value) for name, value in fields if name != "email"]


class User(
    user_actions.UserActions,
    mentions.Mentionable,
    _WithEmail,
    unique.Unique,
    frozen=True,
    kw_only=True,
):
    """A person or a bot.

    Discord tells the last five fields only about the bot itself, and
    about people who signed in to the app with OAuth2.
    """

    username: str = ""
    discriminator: str = ""
    """Four digits after the name of a bot. People have only `0`."""

    global_name: str | None = None
    """The name that they chose to show. `display_name` knows both."""

    avatar: str | None = None
    """The name of their picture. `avatar_url` is the whole address."""

    bot: bool = False
    system: bool = False
    """Whether this is Discord itself, with an important message."""

    banner: str | None = None
    """The name of the wide picture. `banner_url` is the whole address.

    Discord sends it only when a bot asks for this one user, and for
    people who signed in to the app.
    """

    accent_color: int | None = None
    """The color of their profile, such as `0xFF0000` for red.

    Discord sends it only where it also sends `banner`.
    """

    flags: UserFlags = UserFlags(0)
    """Often empty, because Discord sends mostly `public_flags`."""

    public_flags: UserFlags = UserFlags(0)
    avatar_decoration_data: AvatarDecorationData | None = None
    collectibles: Collectibles | None = None
    primary_guild: UserPrimaryGuild | None = None
    locale: locales.Locale | None = None
    mfa_enabled: bool | None = None
    """Whether they need a second factor to log in."""

    premium_type: PremiumType | None = None
    """`NONE` for everyone, unless the app is a partner of Discord.

    Only partners get the scope `identify.premium`.
    """

    email: str | None = None
    """Needs the scope `email`, like `verified`. `repr` hides it."""

    verified: bool | None = None
    """Whether the email address was confirmed."""

    @property
    def display_name(self) -> str:
        """The name that Discord shows outside a server."""
        return self.global_name or self.username

    @property
    @override
    def mention(self) -> str:
        """Text that becomes a link to this person in a message."""
        return f"<@{int(self.id)}>"

    @property
    def avatar_url(self) -> str:
        """Their picture. Without one, it is `default_avatar_url`."""
        if self.avatar is None:
            return self.default_avatar_url
        return images.find_image(f"avatars/{int(self.id)}", self.avatar)

    @property
    def default_avatar_url(self) -> str:
        """The picture that Discord gives to people without one."""
        digits = self.discriminator
        if digits.isdecimal() and int(digits):
            number = int(digits) % _OLD_DEFAULT_AVATARS
        else:  # Everyone with a new name, and webhooks with `0000`.
            number = (int(self.id) >> 22) % _DEFAULT_AVATARS
        return f"{images.HOST}/embed/avatars/{number}.png"

    @property
    def banner_url(self) -> str | None:
        """The wide picture on their profile.

        Also None when Discord did not send `banner`.
        """
        if self.banner is None:
            return None
        return images.find_image(f"banners/{int(self.id)}", self.banner)


class OpenIDUserInformation(_WithEmail, frozen=True, kw_only=True):
    """Someone who signed in, in the words of OpenID Connect.

    Other websites use this standard too. `User` says more.
    """

    id: snowflakes.Snowflake = msgspec.field(name="sub")
    preferred_username: str = ""
    nickname: str | None = None
    """The name that they chose to show."""

    picture: str = ""
    """The address of their picture."""

    locale: locales.Locale | None = None
    email: str | None = None
    """Needs the scope `email`. `repr` hides it."""

    email_verified: bool | None = None
    """Whether the email address was confirmed."""
