"""Cleans presences, because Discord does not check them.

Games write into them what they like. One strange activity must not hide
a whole server.
"""

from typing import Any, TypeGuard

import msgspec

from phobos import models

type _Json = dict[str, Any]


def drop_strange(raw: bytes) -> bytes:
    """Leaves out what no presence can have, and keeps all the rest.

    Args:
        raw: The JSON of an event with a list of `presences`.

    Raises:
        errors.DecodeError: This is not a JSON object.
    """
    data = models.decode(raw, dict[str, Any])
    listed = data.get("presences")
    if _is_list(listed):
        cleaned = [_clean(each) for each in listed if _is_object(each)]
        data["presences"] = [each for each in cleaned if each]
    return models.encode(data)


def _clean(presence: _Json) -> _Json | None:
    """Keeps every field that fits, or returns None without an ID."""
    if _fits(presence, models.Presence):
        return presence
    user = presence.get("user")
    if not _is_object(user):
        return None
    if not _fits(user, models.User):
        user = {"id": user.get("id")}
    found: _Json = {"user": user}
    if not _fits(found, models.Presence):
        return None
    activities = presence.get("activities")
    if _is_list(activities):
        good = [each for each in activities if _fits(each, models.Activity)]
        presence = {**presence, "activities": good}
    for name, value in presence.items():
        if name != "user" and _fits({**found, name: value}, models.Presence):
            found[name] = value
    return found


def _fits(value: object, kind: type[models.Model]) -> bool:
    try:
        models.convert(value, kind)
    except msgspec.ValidationError:
        return False
    return True


def _is_object(value: object) -> TypeGuard[_Json]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)
