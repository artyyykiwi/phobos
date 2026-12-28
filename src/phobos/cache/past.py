"""What was there before a change."""

from typing import Final
import weakref

from phobos import events

UNKNOWN: Final = object()
"""Stands for a past that nobody can know any more."""


class Past:
    """Keeps something for an event, as long as somebody has the event.

    So a handler finds it whenever it looks, and it goes away with the
    last handler. A number of changes could not do both: it is too small
    for a slow handler, and it keeps a deleted message in a quiet bot
    for days.
    """

    def __init__(self) -> None:
        """Starts empty."""
        # Two events about one message are equal. So this goes by the
        # number of the object, which is free again only after its end.
        self._known: dict[
            int, tuple[weakref.ref[events.Event], object | None]
        ] = {}

    def keep(self, event: events.Event, thing: object | None) -> None:
        """Notes what was there before this event.

        Only the first time counts. Somebody may add the cache to the
        dispatcher twice, and then the second one finds the new state.
        """
        number = id(event)
        if number not in self._known:
            self._known[number] = (
                weakref.ref(event, lambda _: self._known.pop(number, None)),
                thing,
            )

    def find(self, event: events.Event, default: object | None) -> object:
        """Returns what was there before, or the default."""
        _, thing = self._known.get(id(event), (None, default))
        return thing
