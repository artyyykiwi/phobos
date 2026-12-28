"""What the `custom_id` of a component carries, and for whom."""

from typing import Final

import msgspec

from phobos import errors
from phobos import models
from phobos.components import base
from phobos.components import states

type Owner = models.User | models.Member | int | msgspec.UnsetType
"""The only person who may use something. Left out, everybody may.

`None` is not the same as left out. `context.member` can be `None`, and
then the button would belong to everybody.
"""

_MOST_DATA: Final = 100
"""How long the `custom_id` of a component can be."""

_LARGEST_ID: Final = 2**64 - 1


def pack[S: models.Model](
    owner: type[base.Component],
    state: S | None,
    kind: type[S],
    *,
    only_for: Owner = msgspec.UNSET,
    what: str | None = None,
) -> str:
    """Returns the `custom_id` for a state.

    Args:
        owner: The button, menu or form.
        state: What the click brings back. `None` if somebody left it
            out.
        kind: The class that reads it again.
        only_for: The only person who may use it.
        what: What an error calls the data, if not by its class.

    Raises:
        errors.PayloadTooLargeError: The state is too large.
        errors.ComponentError: A value cannot travel in it, or the state
            is missing.
    """
    who = f"The {owner.type_name} {owner.name!r}"
    if state is None and kind is not states.Empty:
        raise errors.ComponentError(
            f"{who} carries a state. Give it to build, such as "
            f"build({kind.__name__}(...))."
        )
    data = b"" if state is None else write(owner, state, kind)
    owner_id = None
    if only_for is not msgspec.UNSET:
        owner_id = _find_person(who, only_for)
    custom_id = states.join(owner.name, data, owner_id)
    if len(custom_id) > _MOST_DATA:
        without = len(states.join("", data)) - 1
        more = "" if owner_id is None else " The rest is for only_for."
        raise errors.PayloadTooLargeError(
            f"{who} has a custom_id of {len(custom_id)} characters, but "
            f"Discord allows {_MOST_DATA}. The name takes "
            f"{len(owner.name)} of them, and the {what or kind.__name__} "
            f"{without}.{more} Store large data yourself, and put only its "
            "ID into the state."
        )
    return custom_id


def write[S: models.Model](
    owner: type[base.Component], state: S, kind: type[S]
) -> bytes:
    """Writes a state, and checks it before.

    Args:
        owner: The button, menu or form.
        state: The values.
        kind: The class that reads them again.

    Raises:
        errors.ComponentError: A value cannot travel in it, or this is
            another class.
    """
    who = f"The {owner.type_name} {owner.name!r}"
    if not isinstance(state, kind):
        raise errors.ComponentError(
            f"{who} takes the state {kind.__name__}, but got "
            f"{type(state).__name__}."
        )
    try:
        return states.write(state, kind)
    except ValueError as error:
        raise errors.ComponentError(
            f"{who} cannot carry {kind.__name__}. {error}"
        ) from None


def check_owner(
    component: base.Component, custom_id: str, person: models.User
) -> None:
    """Refuses everybody but the person that something was made for.

    Raises:
        errors.CheckFailedError: It is for somebody else.
        errors.BadValueError: Nobody can say who it is for.
    """
    whole = states.split(custom_id)
    if whole is None or whole.owner is None:
        return
    try:
        owner_id = states.read_owner(whole.owner)
    except ValueError:
        raise base.refuse(
            component, "Nobody can read who it is for."
        ) from None
    if owner_id != person.id:
        raise errors.CheckFailedError("This is not for you.")


def unpack[S: models.Model](
    component: base.Component, custom_id: str, kind: type[S]
) -> S:
    """Returns the state that a `custom_id` carries.

    Args:
        component: The button, menu or form with this name.
        custom_id: What Discord sent.
        kind: What to make of the data.

    Raises:
        errors.BadValueError: The data does not fit any more. The text
            is for the person.
    """
    whole = states.split(custom_id)
    return read(component, whole.data if whole else "", kind)


def read[S: models.Model](
    component: base.Component, data: str | bytes, kind: type[S]
) -> S:
    """Reads a state, or refuses it.

    Raises:
        errors.BadValueError: The data does not fit any more. The text
            is for the person.
    """
    try:
        return states.read(data, kind)
    except ValueError:  # Its text can show the data, which is private.
        raise base.refuse(
            component,
            f"Its data does not fit {kind.__name__} any more. Maybe a field "
            "was renamed or removed, or has another type.",
        ) from None


def _find_person(who: str, person: object) -> int:
    """Returns the ID of the only person who may use something.

    Raises:
        errors.ComponentError: This is no person.
    """
    if isinstance(person, models.Member):
        person = person.user  # It is `None` in some events.
    number = person.id if isinstance(person, models.User) else person
    if (
        not isinstance(number, int)
        or isinstance(number, bool)
        or not 0 < number <= _LARGEST_ID
    ):
        raise errors.ComponentError(
            f"{who}: only_for takes a models.User, a models.Member that has "
            "its user, or the ID of a person as a number. This is "
            f"{number if isinstance(number, int) else type(number).__name__}."
        )
    return number
