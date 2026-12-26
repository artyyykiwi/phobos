"""What a bot can do with the emojis and sounds of a server."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import snowflakes
from phobos.models.basics import unique

if TYPE_CHECKING:
    from phobos.models.expressions import emojis as emojis_lib
    from phobos.models.expressions import sounds as sounds_lib
    from phobos.models.expressions import stickers as stickers_lib
    from phobos.models.guilds import roles as roles_lib
    from phobos.models.sending import drafts
    from phobos.models.sending import inputs


class GuildExpressionActions(connected.Server):
    """The methods of a server about emojis, stickers and sounds."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def create_emoji(
        self,
        *,
        name: str,
        image: bytes,
        roles: inputs.Maybe[Sequence[roles_lib.Role | int]] = msgspec.UNSET,
        reason: str | None = None,
    ) -> emojis_lib.Emoji:
        """Adds an emoji to this server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            name: What people type between the colons.
            image: The bytes of a PNG, JPEG, GIF, WebP or AVIF file, up
                to 256 KiB. 128 x 128 pixels look best.
            roles: Only people with one of these roles can use it.
            reason: The text for the server's audit log.
        """
        return await self._client.create_guild_emoji(
            self.id,
            name=name,
            image=image,
            roles=unique.find_ids(roles),
            reason=reason,
        )

    async def edit_emoji(
        self,
        emoji: emojis_lib.PartialEmoji | int,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        roles: inputs.Maybe[
            Sequence[roles_lib.Role | int] | None
        ] = msgspec.UNSET,
        reason: str | None = None,
    ) -> emojis_lib.Emoji:
        """Changes an emoji of this server. Its picture stays the same.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For an
        emoji that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            emoji: The emoji, or its ID.
            name: What people type between the colons.
            roles: Only people with one of these roles can use it. None
                is for everyone.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild_emoji(
            self.id,
            _find_emoji(emoji),
            name=name,
            roles=unique.find_ids(roles),
            reason=reason,
        )

    async def delete_emoji(
        self,
        emoji: emojis_lib.PartialEmoji | int,
        *,
        reason: str | None = None,
    ) -> None:
        """Deletes an emoji of this server for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For an
        emoji that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            emoji: The emoji, or its ID.
            reason: The text for the server's audit log.
        """
        await self._client.delete_guild_emoji(
            self.id, _find_emoji(emoji), reason=reason
        )

    async def fetch_emojis(self) -> list[emojis_lib.Emoji]:
        """Returns the emojis of this server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return await self._client.list_guild_emojis(self.id)

    async def create_sticker(
        self,
        *,
        name: str,
        description: str,
        tags: str,
        file: drafts.Upload,
        reason: str | None = None,
    ) -> stickers_lib.Sticker:
        """Adds a sticker to this server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            name: From 2 to 30 characters.
            description: What it shows, for people who cannot see it.
                Empty, or from 2 to 100 characters.
            tags: Words that find it, or the name of a normal emoji that
                fits. Up to 200 characters.
            file: A `layouts.File`: a PNG or GIF, up to 512 KiB, 320 x
                320 pixels and 5 seconds. Some servers can also use
                Lottie.
            reason: The text for the server's audit log.
        """
        return await self._client.create_guild_sticker(
            self.id,
            name=name,
            description=description,
            tags=tags,
            file=file,
            reason=reason,
        )

    async def fetch_stickers(self) -> list[stickers_lib.Sticker]:
        """Returns the stickers of this server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return await self._client.list_guild_stickers(self.id)

    async def create_sound(
        self,
        *,
        name: str,
        sound: bytes,
        volume: inputs.Maybe[float | None] = msgspec.UNSET,
        emoji_id: inputs.Maybe[int | None] = msgspec.UNSET,
        emoji_name: inputs.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> sounds_lib.SoundboardSound:
        """Adds a sound to this server.

        The bot needs the permission CREATE_GUILD_EXPRESSIONS.

        Args:
            name: From 2 to 32 characters.
            sound: The bytes of an MP3 or Ogg file, up to 512 KB and 5.2
                seconds.
            volume: From 0 to 1. It is 1 without this.
            emoji_id: An emoji of a server to show with it.
            emoji_name: A normal emoji to show with it, as text.
            reason: The text for the server's audit log.
        """
        return await self._client.create_guild_soundboard_sound(
            self.id,
            name=name,
            sound=sound,
            volume=volume,
            emoji_id=emoji_id,
            emoji_name=emoji_name,
            reason=reason,
        )

    async def fetch_sounds(self) -> list[sounds_lib.SoundboardSound]:
        """Returns the sounds of this server.

        With the permission CREATE_GUILD_EXPRESSIONS or
        MANAGE_GUILD_EXPRESSIONS, the bot also sees who made them.
        """
        return await self._client.list_guild_soundboard_sounds(self.id)


def _find_emoji(emoji: emojis_lib.PartialEmoji | int) -> int:
    """Returns the ID of an emoji that a server made."""
    number = emoji if isinstance(emoji, int) else emoji.id
    if number is None:
        raise ValueError(
            "This is a normal emoji. Only one that a server made has an ID."
        )
    return number
