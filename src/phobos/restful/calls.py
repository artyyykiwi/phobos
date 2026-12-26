"""One call to Discord, with everything that goes with it."""

from collections.abc import Mapping, Sequence
import datetime

import msgspec

from phobos.restful import routes
from phobos.restful import uploads

type Query = Mapping[str, str | int | datetime.datetime | Sequence[str | int]]
"""The part of a URL after `?`. `True` and `False` work too.

A list becomes the same name several times, as Discord wants it.
"""


class Call(msgspec.Struct, frozen=True, kw_only=True):
    """What to ask of Discord. It may take several tries."""

    route: routes.Route
    body: uploads.Body = uploads.Body()
    query: Query = {}
    reason: str | None = None
    """The text for the server's audit log."""

    is_idempotent: bool = False
    """Whether a second copy of this `POST` changes nothing."""

    done_code: int | None = None
    """Discord's number for "this was done before".

    When an earlier try may have arrived, it means that this one worked,
    and only its answer was lost.
    """

    def __post_init__(self) -> None:
        """Refuses what would get lost on the way.

        Raises:
            ValueError: A list in the query is empty.
        """
        for name, value in self.query.items():
            if value != "" and isinstance(value, Sequence) and not value:
                raise ValueError(
                    f"`{name}` is an empty list. Discord would not see it, "
                    "so a search would find everything. If you want that, "
                    "leave it out."
                )

    @property
    def can_repeat(self) -> bool:
        """Whether it does no harm when Discord gets it twice."""
        # Only a POST makes something new each time.
        return self.is_idempotent or self.route.method != "POST"
