"""What models ask about emojis, stickers and sounds."""

# ruff: noqa: ANN401
# For type checkers, `*_: Any, **options: Any` means any options.

from typing import Any, Protocol

from phobos.models.expressions import emojis as emojis_lib
from phobos.models.expressions import sounds as sounds_lib
from phobos.models.expressions import stickers as stickers_lib


class ExpressionCalls(Protocol):
    """What models ask of Discord about emojis, stickers and sounds."""

    async def list_guild_emojis(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[emojis_lib.Emoji]:
        """Returns the emojis of a server."""
        ...

    async def create_guild_emoji(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> emojis_lib.Emoji:
        """Adds an emoji to a server."""
        ...

    async def modify_guild_emoji(
        self, guild_id: int, emoji_id: int, /, *_: Any, **options: Any
    ) -> emojis_lib.Emoji:
        """Changes an emoji of a server."""
        ...

    async def delete_guild_emoji(
        self, guild_id: int, emoji_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes an emoji of a server for good."""
        ...

    async def list_guild_stickers(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[stickers_lib.Sticker]:
        """Returns the stickers of a server."""
        ...

    async def create_guild_sticker(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> stickers_lib.Sticker:
        """Adds a sticker to a server."""
        ...

    async def modify_guild_sticker(
        self, guild_id: int, sticker_id: int, /, *_: Any, **options: Any
    ) -> stickers_lib.Sticker:
        """Changes a sticker of a server."""
        ...

    async def delete_guild_sticker(
        self, guild_id: int, sticker_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a sticker of a server for good."""
        ...

    async def list_guild_soundboard_sounds(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[sounds_lib.SoundboardSound]:
        """Returns the sounds of a server."""
        ...

    async def create_guild_soundboard_sound(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> sounds_lib.SoundboardSound:
        """Adds a sound to a server."""
        ...

    async def modify_guild_soundboard_sound(
        self, guild_id: int, sound_id: int, /, *_: Any, **options: Any
    ) -> sounds_lib.SoundboardSound:
        """Changes a sound of a server, but not what people hear."""
        ...

    async def delete_guild_soundboard_sound(
        self, guild_id: int, sound_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a sound of a server for good."""
        ...
