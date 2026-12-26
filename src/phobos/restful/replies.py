"""Reads what Discord sends back when it is not simply one object."""

from phobos import models


class Items[Item](models.Model, frozen=True, kw_only=True):
    """A list in a box."""

    items: list[Item]


class StickerPacks(models.Model, frozen=True, kw_only=True):
    """Another list in a box."""

    sticker_packs: list[models.StickerPack]


def read_if_any[Kind](raw: bytes, kind: type[Kind]) -> Kind | None:
    """Reads an answer that can also be empty."""
    return models.decode(raw, kind) if raw else None


def read_search[Kind](
    raw: bytes, kind: type[Kind]
) -> Kind | models.SearchIndexNotReady:
    """Reads the results of a search, if Discord can search already."""
    # Only the answer without results has a code.
    not_ready = models.decode(raw, models.SearchIndexNotReady)
    return not_ready if not_ready.code else models.decode(raw, kind)
