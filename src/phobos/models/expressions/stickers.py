"""Stickers, and the packs that they come in."""

from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.expressions import expression_actions
from phobos.models.users import users

# Every pack has its banner in the folder of this one application.
_BANNERS = "app-assets/710982414301790216/store"


class StickerType(enums.OpenEnum):
    """Who made a sticker."""

    STANDARD = 1
    """Discord. It belongs to a pack."""

    GUILD = 2
    """The members of a server."""


class StickerFormatType(enums.OpenEnum):
    """What kind of file a sticker is."""

    PNG = 1
    APNG = 2
    LOTTIE = 3
    """A drawing as JSON, not a picture."""

    GIF = 4


class StickerItem(unique.Unique, frozen=True, kw_only=True):
    """What is needed to show a sticker. Messages have it."""

    name: str = ""
    format_type: StickerFormatType | None = None

    @property
    def url(self) -> str:
        """The file. Discord ignores a size for stickers."""
        number = int(self.id)
        if self.format_type is StickerFormatType.GIF:
            # Only these are not where every other picture is.
            return f"https://media.discordapp.net/stickers/{number}.gif"
        if self.format_type is StickerFormatType.LOTTIE:
            return f"{images.HOST}/stickers/{number}.json"
        return f"{images.HOST}/stickers/{number}.png"


class Sticker(
    expression_actions.StickerActions, StickerItem, frozen=True, kw_only=True
):
    """A sticker with everything that Discord knows about it."""

    type: StickerType | None = None
    description: str | None = None
    tags: str = ""
    """Words that help people to find it, with commas between them.

    A sticker of a server often has only the name of an emoji.
    """

    available: bool = True
    """False when the server lost the boosts that it needs."""

    guild_id: snowflakes.Snowflake | None = None
    user: users.User | None = None
    """Who uploaded it. Only bots that may change stickers see it."""

    pack_id: snowflakes.Snowflake | None = None
    sort_value: int | None = None
    """Its place in the pack."""


class StickerPack(unique.Unique, frozen=True, kw_only=True):
    """Stickers from Discord that belong together."""

    name: str = ""
    description: str | None = None
    stickers: tuple[Sticker, ...] = ()
    sku_id: snowflakes.Snowflake | None = None
    cover_sticker_id: snowflakes.Snowflake | None = None
    """The sticker that stands for the whole pack."""

    banner_asset_id: snowflakes.Snowflake | None = None

    @property
    def banner_url(self) -> str | None:
        """The wide picture above the pack."""
        if self.banner_asset_id is None:
            return None
        return images.find_image(_BANNERS, str(int(self.banner_asset_id)))
