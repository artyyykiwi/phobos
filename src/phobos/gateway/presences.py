"""What people see of the bot in the list of members."""

import re
import time
from typing import Final

from phobos import callables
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

    People see "Playing chess". `playing("chess")` makes the same one.
    `type` changes the first word. The type `CUSTOM` has no such word.
    It shows only the text in `state`.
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
        _check_types(self.status, self.activity)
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


def playing(
    name: str, *, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence that says "Playing chess".

    Args:
        name: What the bot plays, such as `chess`.
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return _show(models.ActivityType.PLAYING, name, status)


def watching(
    name: str, *, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence that says "Watching the stars".

    Args:
        name: What the bot watches, such as `the stars`.
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return _show(models.ActivityType.WATCHING, name, status)


def listening(
    name: str, *, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence that says "Listening to the rain".

    Args:
        name: What the bot listens to, without "to", such as `the rain`.
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return _show(models.ActivityType.LISTENING, name, status)


def competing(
    name: str, *, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence that says "Competing in a chess cup".

    Args:
        name: Where the bot competes, without "in".
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return _show(models.ActivityType.COMPETING, name, status)


def streaming(
    name: str, *, url: str, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence with a button that opens a stream.

    Args:
        name: What the bot streams.
        url: The stream, on Twitch or YouTube.
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return _show(models.ActivityType.STREAMING, name, status, url=url)


def saying(
    text: str, *, status: models.Status = models.Status.ONLINE
) -> Presence:
    """Makes a presence that shows only a text, without a first word.

    Args:
        text: What people read.
        status: The colored dot.

    Raises:
        ValueError: Discord would not show this.
    """
    return Presence(
        status=status,
        activity=models.Activity(type=models.ActivityType.CUSTOM, state=text),
    )


def describe(presence: Presence) -> frames.UpdatePresence:
    """Writes a presence the way Discord wants it.

    Raises:
        ValueError: This is something else, such as a text.
    """
    if not _is_a(Presence, presence):
        raise ValueError(
            "A presence is what gateway.playing(...) returns, or a "
            f"gateway.Presence, but this is {callables.describe(presence)}."
        )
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


def _show(
    kind: models.ActivityType,
    name: str,
    status: models.Status,
    *,
    url: str | None = None,
) -> Presence:
    """Joins the parts of one presence."""
    return Presence(
        status=status, activity=models.Activity(name=name, type=kind, url=url)
    )


def _check_types(status: object, activity: object) -> None:
    """Finds what only a type checker would see.

    Raises:
        ValueError: One of them is something else, such as a text.
    """
    if activity is not None and not _is_a(models.Activity, activity):
        raise ValueError(
            "activity= must be a models.Activity, but it is "
            f"{callables.describe(activity)}. "
            'gateway.playing("chess") makes the whole presence.'
        )
    if status not in tuple(models.Status):
        raise ValueError(
            "status= must be a models.Status, such as models.Status.IDLE."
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
        if not _is_text(activity.state):
            raise ValueError(
                "An activity of the type CUSTOM shows the text in `state`, "
                "but there is none."
            )
    elif not _is_text(activity.name):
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


def _is_text(value: object) -> bool:
    """Whether people would see anything of it."""
    return isinstance(value, str) and bool(value.strip())


def _is_a(kind: type, value: object) -> bool:
    """Whether the type is right. Type checkers can miss a mistake."""
    return isinstance(value, kind)
