"""Emojis, stickers and sounds of a server.

What is new, changed or gone needs the intent `GUILD_EXPRESSIONS`.
"""

from phobos import models
from phobos.events import base


class GuildEmojisUpdate(
    models.Model, base.Event, frozen=True, kw_only=True, weakref=True
):
    """The emojis of a server changed.

    Discord does not say which one. Compare the list with an older one.
    It needs the intent `GUILD_EXPRESSIONS`.
    """

    guild_id: models.Snowflake
    emojis: tuple[models.Emoji, ...] = ()
    """All that the server has now."""


class GuildStickersUpdate(
    models.Model, base.Event, frozen=True, kw_only=True, weakref=True
):
    """The stickers of a server changed.

    Discord does not say which one. Compare the list with an older one.
    It needs the intent `GUILD_EXPRESSIONS`.
    """

    guild_id: models.Snowflake
    stickers: tuple[models.Sticker, ...] = ()
    """All that the server has now."""


class GuildSoundboardSoundCreate(
    models.SoundboardSound, base.Event, frozen=True, kw_only=True
):
    """A sound is new. It needs the intent `GUILD_EXPRESSIONS`."""


class GuildSoundboardSoundUpdate(
    models.SoundboardSound, base.Event, frozen=True, kw_only=True
):
    """One sound changed. It needs the intent `GUILD_EXPRESSIONS`."""


class GuildSoundboardSoundDelete(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """A sound is gone. Only its ID is left.

    It needs the intent `GUILD_EXPRESSIONS`.
    """

    sound_id: models.Snowflake
    guild_id: models.Snowflake


class GuildSoundboardSoundsUpdate(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Several sounds changed at once.

    It needs the intent `GUILD_EXPRESSIONS`.
    """

    guild_id: models.Snowflake
    soundboard_sounds: tuple[models.SoundboardSound, ...] = ()


class SoundboardSounds(models.Model, base.Event, frozen=True, kw_only=True):
    """All sounds of a server, because the bot asked for them.

    `request_soundboard_sounds` of a gateway does that. This is one
    event for each server.
    """

    guild_id: models.Snowflake
    soundboard_sounds: tuple[models.SoundboardSound, ...] = ()
