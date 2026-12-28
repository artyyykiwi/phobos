"""What a bot can do with an emoji, a sticker or a sound."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec

from phobos.models.basics import connected
from phobos.models.basics import files
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.expressions import sounds as sounds_lib
    from phobos.models.expressions import stickers as stickers_lib
    from phobos.models.sending import inputs


class EmojiActions(connected.Connected):
    """The methods of an emoji."""

    __slots__ = ()

    @property
    def url(self) -> str | None:
        """The picture."""
        raise NotImplementedError

    async def read(self, *, most: int = files.MOST) -> bytes:
        """Loads the picture of this emoji, such as for another server.

            copy = await emoji.read()
            await guild.create_emoji(name="cat", image=copy)

        Args:
            most: How many bytes it may have. It is 25 MiB without this.

        Raises:
            errors.NotConnectedError: This is a normal emoji, which has
                no picture. Or it has no client.
            errors.NotFoundError: Somebody has deleted it.
            errors.PayloadTooLargeError: It is larger than `most`.
        """
        if self.url is None:
            raise self._cannot_act(
                "is a normal emoji",
                "Only emojis that somebody has uploaded have a picture.",
            )
        return await self._client.download(self.url, most=most)


class StickerActions(connected.Connected):
    """The methods of a sticker that a server made."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        description: inputs.Maybe[str | None] = msgspec.UNSET,
        tags: inputs.Maybe[str] = msgspec.UNSET,
        reason: str | None = None,
    ) -> stickers_lib.Sticker:
        """Changes this sticker. Its picture stays the same.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sticker that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            name: From 2 to 30 characters.
            description: What it shows, for people who cannot see it.
                From 2 to 100 characters.
            tags: Words that find it, or the name of a normal emoji that
                fits. Up to 200 characters.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild_sticker(
            self._server,
            self.id,
            name=name,
            description=description,
            tags=tags,
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Deletes this sticker for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sticker that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_guild_sticker(
            self._server, self.id, reason=reason
        )


class SoundActions(connected.Connected):
    """The methods of a sound that a server made."""

    __slots__ = ()

    sound_id: snowflakes.Snowflake

    async def edit(
        self,
        *,
        name: inputs.Maybe[str] = msgspec.UNSET,
        volume: inputs.Maybe[float | None] = msgspec.UNSET,
        emoji_id: inputs.Maybe[int | None] = msgspec.UNSET,
        emoji_name: inputs.Maybe[str | None] = msgspec.UNSET,
        reason: str | None = None,
    ) -> sounds_lib.SoundboardSound:
        """Changes this sound, but not what people hear.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sound that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            name: From 2 to 32 characters.
            volume: From 0 to 1.
            emoji_id: An emoji of a server to show with it.
            emoji_name: A normal emoji to show with it, as text.
            reason: The text for the server's audit log.
        """
        return await self._client.modify_guild_soundboard_sound(
            self._server,
            self.sound_id,
            name=name,
            volume=volume,
            emoji_id=emoji_id,
            emoji_name=emoji_name,
            reason=reason,
        )

    async def delete(self, *, reason: str | None = None) -> None:
        """Deletes this sound for good.

        The bot needs the permission MANAGE_GUILD_EXPRESSIONS. For a
        sound that it made itself, CREATE_GUILD_EXPRESSIONS is enough.

        Args:
            reason: The text for the server's audit log.
        """
        await self._client.delete_guild_soundboard_sound(
            self._server, self.sound_id, reason=reason
        )
