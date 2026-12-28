"""Which events somebody waits for."""

from collections.abc import Callable, Iterator, Mapping
import inspect

from phobos import callables
from phobos import errors
from phobos import events
from phobos import models


def make_filter[E: events.Event](
    event_type: type[E],
    check: Callable[[E], bool] | None,
    fields: Mapping[str, object],
) -> Callable[[E], bool]:
    """Joins the two ways to say which event is the right one.

    Args:
        event_type: The event, or a group.
        check: Says whether an event is the right one.
        fields: What the event must have, as in `models.find`. In a
            group, an event without one of them does not fit.

    Raises:
        ValueError: The check could not work, or no event of this kind
            has such a field or can ever have such a value in it.
    """
    if check is not None and (
        problem := callables.find_plain_problem(check, "event")
    ):
        raise ValueError(
            f"{callables.get_name(check)} cannot choose an event, because "
            f"{problem}"
        )
    kinds = tuple(_find_kinds(event_type))
    for name in fields:
        if not any(_has(kind, name) for kind in kinds):
            known = [
                each
                for kind in kinds
                for each in dir(kind)
                if _has(kind, each)
            ]
            raise ValueError(
                f"{event_type.__name__} has no field {name!r}."
                f"{errors.did_you_mean(name, known)}"
            )

    misfits = {
        kind: _find_misfit(kind, fields)
        for kind in kinds
        if all(_has(kind, name) for name in fields)
    }
    if misfits and all(misfits.values()):
        raise ValueError(next(iter(misfits.values())))

    def fits(event: E) -> bool:
        if fields and not (
            all(_has(type(event), name) for name in fields)
            and not misfits.get(type(event))
            and models.find([event], **fields) is not None
        ):
            return False
        return check is None or check(event)

    return fits


def only_first[E: events.Event](
    fits: Callable[[E], bool],
) -> Callable[[E], bool]:
    """Returns the same filter, but only for the first event that fits.

    Several events can come before the waiting code goes on. A check
    that counts must not hear of those after the right one.
    """
    is_over = False

    def fits_first(event: E) -> bool:
        nonlocal is_over
        if is_over:
            return False
        is_over = True  # An error ends the wait too.
        is_over = fits(event)
        return is_over

    return fits_first


def _find_misfit(kind: type[object], fields: Mapping[str, object]) -> str:
    """Says why no event of this class can ever fit, if that is so."""
    problems = (
        models.find_misfit(
            kind, name, wanted, instead="check=lambda event: ..."
        )
        for name, wanted in fields.items()
    )
    return next(filter(None, problems), "")


def _find_kinds(kind: type[object]) -> Iterator[type[object]]:
    """Yields a class and everything that extends it."""
    yield kind
    below: list[type[object]] = kind.__subclasses__()
    for each in below:
        yield from _find_kinds(each)


def _has(kind: type[object], name: str) -> bool:
    """Whether events of this class have such a field."""
    if name.startswith("_") or not hasattr(kind, name):
        return False
    return not inspect.isroutine(getattr(kind, name))
