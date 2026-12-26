"""Reads what Discord sends back when it is not simply one object."""

from phobos import models


class Items[Item](models.Model, frozen=True, kw_only=True):
    """A list in a box."""

    items: list[Item]


class StickerPacks(models.Model, frozen=True, kw_only=True):
    """Another list in a box."""

    sticker_packs: list[models.StickerPack]
