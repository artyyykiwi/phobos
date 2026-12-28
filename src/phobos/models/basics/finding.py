"""How to find one thing among several by what is in it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import inspect
from typing import TypeGuard

from phobos import errors
from phobos.models.basics import fitting


def find[T](things: Iterable[T], /, **fields: object) -> T | None:
    """Returns the first one that fits, or None if there is none.

    ```python
    role = models.find(await guild.fetch_roles(), name="Helper")
    if role is None:
        role = await guild.create_role(name="Helper")
    ```

    All fields must fit. An object with an ID fits its bare ID too, so
    `owner_id=user` and `owner_id=user.id` are the same. A member stands
    for the person. An emoji can be a text, such as `emoji="👍"` or
    `emoji="<:name:id>"`.

    Args:
        things: Where to look, such as a list of roles.
        **fields: What it must have, by the names of its fields.

    Raises:
        ValueError: None of the things has such a field, or the value
            can never fit, such as a text for an ID. An empty list
            cannot tell.
    """
    if not fields:
        raise ValueError(
            "Say what to look for, such as models.find(roles, name='Helper')."
        )
    if _is_mapping(things):
        raise ValueError(
            "models.find looks at the values of a list. For a mapping, "
            "write models.find(things.values(), ...)."
        )
    wrong = set(fields)
    samples: dict[type, T] = {}
    for thing in things:
        missing = {name for name in fields if not _has(thing, name)}
        if not missing and all(
            fitting.fits(getattr(thing, name), wanted)
            for name, wanted in fields.items()
        ):
            return thing
        wrong &= missing
        samples.setdefault(type(thing), thing)
    for name, wanted in fields.items():
        if samples and name in wrong:
            raise ValueError(_explain(next(iter(samples)), name))
        misfits = [
            _find_misfit(thing, name, wanted)
            for thing in samples.values()
            if _has(thing, name)
        ]
        if misfits and all(misfits):
            raise ValueError(misfits[0])
    return None


def _has(thing: object, name: str) -> bool:
    """Whether it has such a field, and not a method."""
    kind = type(thing)
    if name.startswith("_") or inspect.isroutine(getattr(kind, name, None)):
        return False
    # What a class of your own sets in `__init__` is only in the object.
    return hasattr(kind, name) or hasattr(thing, name)


def _find_misfit(thing: object, name: str, wanted: object) -> str:
    """Says why nothing of this kind can ever fit."""
    return fitting.find_misfit(
        type(thing),
        name,
        wanted,
        instead="a loop",
        example=getattr(thing, name),
    )


def _explain(kind: type, name: str) -> str:
    """Says that there is no such field, and what was meant."""
    known = [
        each
        for each in dir(kind)
        if not each.startswith("_")
        and not inspect.isroutine(getattr(kind, each))
    ]
    return (
        f"{kind.__name__} has no field {name!r}."
        f"{errors.did_you_mean(name, known)}"
    )


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    """Whether it is one, in a form that all type checkers accept."""
    return isinstance(value, Mapping)
