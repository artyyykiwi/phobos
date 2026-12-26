"""Cleans presences, because Discord does not check them.

Games write into them what they like. One strange activity must not hide
a whole server, nor the people that somebody asked for.
"""

from typing import Any, TypeGuard

from phobos import errors
from phobos import models

type _Json = dict[str, Any]


def drop_strange(raw: bytes) -> bytes:
    """Leaves out what no presence can have, and keeps all the rest.

    Args:
        raw: The JSON of any event that is a presence or holds some.

    Raises:
        errors.DecodeError: This is not a JSON object.
    """
    data = models.decode(raw, dict[str, Any])
    if "user" in data:  # Only an event that is a presence has one.
        return models.encode(_clean(data) or data)
    if _is_list(listed := data.get("presences")):
        data["presences"] = [good for each in listed if (good := _clean(each))]
    if _is_list(added := data.get("added_members")):
        for member in filter(_is_object, added):
            member["presence"] = _clean(member.get("presence"))
    return models.encode(data)


def _clean(presence: object) -> _Json | None:
    """Keeps every field that fits, or returns None without an ID."""
    if not _is_object(presence):
        return None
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
    """Reads it as the whole event is read later.

    `models.convert` is not the same. It accepts larger numbers.
    """
    try:
        models.decode(models.encode(value), kind)
    except errors.DecodeError:
        return False
    return True


def _is_object(value: object) -> TypeGuard[_Json]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)
