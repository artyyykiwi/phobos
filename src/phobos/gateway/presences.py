"""What people see of the bot in the list of members."""

import re
import time
from typing import Final

from phobos import models
from phobos.gateway import frames

_CHOICES: Final = ("name", "type", "state", "url")
_MILLISECONDS: Final = 1000
_STREAM: Final = re.compile(r"https://(www\.)?(twitch\.tv|youtube\.com)/.+")

_MOST_BYTES: Final = 3000
"""The greeting may have 4,096, and the token needs some of them."""


class Presence(models.Model, frozen=True, kw_only=True):
    """The colored dot beside the bot, and what it does.

    Most mistakes are a `ValueError`, because Discord does not explain
    why it shows nothing.

    Example:
        Presence(activity=models.Activity(name="chess"))

    People see "Playing chess". `type` changes the first word. The type
    `CUSTOM` has no such word. It shows only the text in `state`.
    """

    status: models.Status = models.Status.ONLINE
    activity: models.Activity | None = None
    """It can have a `name`, a `type`, a `state` and a `url`. Discord
    allows a bot nothing else.
    """

    def __post_init__(self) -> None:
        """Looks for mistakes before anything is sent.

        Raises:
            ValueError: Discord would not show this.
        """
        if self.status == models.Status.OFFLINE:
            raise ValueError(
                "A connected bot cannot be OFFLINE. Use "
                "models.Status.INVISIBLE, which looks the same to others."
            )
        if self.activity is not None:
            _check(self.activity)
        size = len(models.encode(describe(self)))
        if size > _MOST_BYTES:
            raise ValueError(
                f"The texts of this activity are too long. It has {size} "
                f"bytes, and {_MOST_BYTES} are allowed."
            )


def describe(presence: Presence) -> frames.UpdatePresence:
    """Writes a presence the way Discord wants it."""
    is_idle = presence.status == models.Status.IDLE
    shown = presence.activity
    return frames.UpdatePresence(
        since=round(time.time() * _MILLISECONDS) if is_idle else None,
        activities=()
        if shown is None
        else (
            frames.ShownActivity(
                # Discord wants a name here too, but shows it to nobody.
                name=shown.name or "Custom Status",
                type=shown.type,
                state=shown.state,
                url=shown.url,
            ),
        ),
        status=presence.status,
        afk=False,
    )


def _check(activity: models.Activity) -> None:
    """Finds what a bot cannot show.

    Raises:
        ValueError: The activity has too little or too much in it.
    """
    nothing = models.Activity()
    extra = [
        name
        for name in activity.__struct_fields__
        if name not in _CHOICES
        and getattr(activity, name) != getattr(nothing, name)
    ]
    if extra:
        raise ValueError(
            "A bot can choose only the name, type, state and url of its "
            f"activity. Leave out {', '.join(extra)}."
        )
    if activity.type == models.ActivityType.CUSTOM:
        if not (activity.state or "").strip():
            raise ValueError(
                "An activity of the type CUSTOM shows the text in `state`, "
                "but there is none."
            )
    elif not activity.name.strip():
        raise ValueError(
            'An activity needs a name, such as models.Activity(name="chess").'
        )
    if activity.type == models.ActivityType.STREAMING and (
        not _STREAM.fullmatch(activity.url or "")
    ):
        raise ValueError(
            "An activity of the type STREAMING needs a `url` that begins "
            "with https://twitch.tv/ or https://youtube.com/."
        )
