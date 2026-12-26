"""The calls about emojis, stickers and sounds."""

from collections.abc import Sequence

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import base
from phobos.restful import replies
from phobos.restful import values


class ExpressionMethods(base.Caller):
    """The calls about emojis, stickers and sounds."""

    async def list_guild_emojis(self, guild_id: int) -> list[models.Emoji]:
        """Returns the emojis of a server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/emojis"),
            list[models.Emoji],
        )

    async def get_guild_emoji(
        self, guild_id: int, emoji_id: int
    ) -> models.Emoji:
        """Returns one emoji of a server.

        With the permission MANAGE_GUILD_EXPRESSIONS, the bot also sees
        who made it. For an emoji that it made itself,
        CREATE_GUILD_EXPRESSIONS is enough.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/emojis/{emoji_id:d}"
            ),
            models.Emoji,
        )

    async def create_guild_emoji(
        self,
        guild_id: int,
        *,
        name: str,
        image: bytes,
        roles: values.Maybe[Sequence[int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Emoji:
        """Adds an emoji to a server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            guild_id: The server.
            name: What people type between the colons.
            image: The bytes of a PNG, JPEG, GIF, WebP or AVIF file, up
                to 256 KiB. 128 x 128 pixels look best.
            roles: Only people with one of these roles can use it.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/emojis",
                json=values.given(
                    name=name,
                    image=values.picture(image),
                    roles=values.snowflakes(roles),
                ),
                reason=reason,
            ),
            models.Emoji,
        )

    async def modify_guild_emoji(
        self,
        guild_id: int,
        emoji_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        roles: values.Maybe[Sequence[int] | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Emoji:
        """Changes an emoji of a server. Its picture stays the same.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For an
        emoji that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            guild_id: The server.
            emoji_id: The emoji.
            name: What people type between the colons.
            roles: Only people with one of these roles can use it. None
                is for everyone.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/emojis/{emoji_id:d}",
                json=values.given(name=name, roles=values.snowflakes(roles)),
                reason=reason,
            ),
            models.Emoji,
        )

    async def delete_guild_emoji(
        self, guild_id: int, emoji_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes an emoji of a server for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For an
        emoji that it made itself, CREATE_GUILD_EXPRESSIONS is enough.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/emojis/{emoji_id:d}",
            reason=reason,
        )

    async def get_sticker(self, sticker_id: int) -> models.Sticker:
        """Returns a sticker, of a server or of Discord."""
        return models.decode(
            await self.request("GET", f"/stickers/{sticker_id:d}"),
            models.Sticker,
        )

    async def list_sticker_packs(self) -> list[models.StickerPack]:
        """Returns the packs of stickers that Discord made."""
        return models.decode(
            await self.request("GET", "/sticker-packs"), replies.StickerPacks
        ).sticker_packs

    async def get_sticker_pack(self, pack_id: int) -> models.StickerPack:
        """Returns one pack of stickers that Discord made."""
        return models.decode(
            await self.request("GET", f"/sticker-packs/{pack_id:d}"),
            models.StickerPack,
        )

    async def list_guild_stickers(self, guild_id: int) -> list[models.Sticker]:
        """Returns the stickers of a server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return models.decode(
            await self.request("GET", f"/guilds/{guild_id:d}/stickers"),
            list[models.Sticker],
        )

    async def get_guild_sticker(
        self, guild_id: int, sticker_id: int
    ) -> models.Sticker:
        """Returns one sticker of a server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made it.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/stickers/{sticker_id:d}"
            ),
            models.Sticker,
        )

    async def create_guild_sticker(
        self,
        guild_id: int,
        *,
        name: str,
        description: str,
        tags: str,
        file: layouts.File,
        reason: str | None = None,
    ) -> models.Sticker:
        """Adds a sticker to a server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            guild_id: The server.
            name: From 2 to 30 characters.
            description: What it shows, for people who cannot see it.
                Empty, or from 2 to 100 characters.
            tags: Words that find it, or the name of a normal emoji that
                fits. Up to 200 characters.
            file: A PNG or GIF, up to 512 KiB, 320 x 320 pixels and 5
                seconds. Some servers can also use Lottie.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/stickers",
                fields=values.given(
                    name=name, description=description, tags=tags
                ),
                files=values.given(file=file),
                reason=reason,
            ),
            models.Sticker,
        )

    async def modify_guild_sticker(
        self,
        guild_id: int,
        sticker_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        description: values.Maybe[str | None] = msgspec.UNSET,
        tags: values.Maybe[str] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.Sticker:
        """Changes a sticker of a server. Its picture stays the same.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sticker that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            guild_id: The server.
            sticker_id: The sticker.
            name: From 2 to 30 characters.
            description: What it shows, for people who cannot see it.
                From 2 to 100 characters.
            tags: Words that find it, or the name of a normal emoji that
                fits. Up to 200 characters.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/stickers/{sticker_id:d}",
                json=values.given(
                    name=name, description=description, tags=tags
                ),
                reason=reason,
            ),
            models.Sticker,
        )

    async def delete_guild_sticker(
        self, guild_id: int, sticker_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a sticker of a server for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sticker that it made itself, CREATE_GUILD_EXPRESSIONS is enough.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/stickers/{sticker_id:d}",
            reason=reason,
        )

    async def send_soundboard_sound(
        self,
        channel_id: int,
        *,
        sound_id: int,
        source_guild_id: values.Maybe[int] = msgspec.UNSET,
    ) -> None:
        """Plays a sound of the soundboard in a call.

        The bot must be in the call, and nobody may have muted or
        deafened it. For a sound of another server it needs
        USE_EXTERNAL_SOUNDS too.

        The bot needs the permissions SPEAK and USE_SOUNDBOARD.

        Args:
            channel_id: The channel.
            sound_id: The sound.
            source_guild_id: The server that the sound belongs to, if it
                is another one.
        """
        await self.request(
            "POST",
            f"/channels/{channel_id:d}/send-soundboard-sound",
            json=values.given(
                sound_id=values.snowflake(sound_id),
                source_guild_id=values.snowflake(source_guild_id),
            ),
        )

    async def list_default_soundboard_sounds(
        self,
    ) -> list[models.SoundboardSound]:
        """Returns the sounds that everyone can use."""
        return models.decode(
            await self.request("GET", "/soundboard-default-sounds"),
            list[models.SoundboardSound],
        )

    async def list_guild_soundboard_sounds(
        self, guild_id: int
    ) -> list[models.SoundboardSound]:
        """Returns the sounds of a server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/soundboard-sounds"
            ),
            replies.Items[models.SoundboardSound],
        ).items

    async def get_guild_soundboard_sound(
        self, guild_id: int, sound_id: int
    ) -> models.SoundboardSound:
        """Returns one sound of a server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made it.
        """
        return models.decode(
            await self.request(
                "GET", f"/guilds/{guild_id:d}/soundboard-sounds/{sound_id:d}"
            ),
            models.SoundboardSound,
        )

    async def create_guild_soundboard_sound(
        self,
        guild_id: int,
        *,
        name: str,
        sound: bytes,
        volume: values.Maybe[float | None] = msgspec.UNSET,
        emoji_id: values.Maybe[int | None] = msgspec.UNSET,
        emoji_name: values.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.SoundboardSound:
        """Adds a sound to a server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            guild_id: The server.
            name: From 2 to 32 characters.
            sound: The bytes of an MP3 or Ogg file, up to 512 KB and 5.2
                seconds.
            volume: From 0 to 1. It is 1 without this.
            emoji_id: An emoji of a server to show with it.
            emoji_name: A normal emoji to show with it, as text.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "POST",
                f"/guilds/{guild_id:d}/soundboard-sounds",
                json=values.given(
                    name=name,
                    sound=values.sound(sound),
                    volume=volume,
                    emoji_id=values.snowflake(emoji_id),
                    emoji_name=emoji_name,
                ),
                reason=reason,
            ),
            models.SoundboardSound,
        )

    async def modify_guild_soundboard_sound(
        self,
        guild_id: int,
        sound_id: int,
        *,
        name: values.Maybe[str] = msgspec.UNSET,
        volume: values.Maybe[float | None] = msgspec.UNSET,
        emoji_id: values.Maybe[int | None] = msgspec.UNSET,
        emoji_name: values.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> models.SoundboardSound:
        """Changes a sound of a server, but not what people hear.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sound that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            guild_id: The server.
            sound_id: The sound.
            name: From 2 to 32 characters.
            volume: From 0 to 1.
            emoji_id: An emoji of a server to show with it.
            emoji_name: A normal emoji to show with it, as text.
            reason: The text for the server's audit log.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/guilds/{guild_id:d}/soundboard-sounds/{sound_id:d}",
                json=values.given(
                    name=name,
                    volume=volume,
                    emoji_id=values.snowflake(emoji_id),
                    emoji_name=emoji_name,
                ),
                reason=reason,
            ),
            models.SoundboardSound,
        )

    async def delete_guild_soundboard_sound(
        self, guild_id: int, sound_id: int, *, reason: str | None = None
    ) -> None:
        """Deletes a sound of a server for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sound that it made itself, CREATE_GUILD_EXPRESSIONS is enough.
        """
        await self.request(
            "DELETE",
            f"/guilds/{guild_id:d}/soundboard-sounds/{sound_id:d}",
            reason=reason,
        )
