"""Finds out who speaks."""

import collections
from typing import Final

from phobos import models
from phobos.voice.sound import packets

_MOST_HELD: Final = 500


class Speakers:
    """Knows which person has which number (SSRC).

    Discord sends the names over another connection than the sound, so a
    sound can arrive before its name. It waits here.
    """

    def __init__(self) -> None:
        """Starts without knowing anybody."""
        self._names: dict[int, models.Snowflake] = {}
        # A number may never get a name, so the oldest sounds must go.
        self._held = collections.deque[packets.Received](maxlen=_MOST_HELD)

    def find(self, received: packets.Received) -> models.Snowflake | None:
        """Returns who said this. Without a name, it keeps the sound."""
        name = self._names.get(received.ssrc)
        if name is None:
            self._held.append(received)
        return name

    def name(
        self, ssrc: int, user_id: models.Snowflake
    ) -> list[packets.Received]:
        """Learns a name, and returns the sounds that waited for it."""
        self._names[ssrc] = user_id
        waited = [each for each in self._held if each.ssrc == ssrc]
        for received in waited:
            self._held.remove(received)
        return waited

    def forget(self, user_id: models.Snowflake) -> None:
        """Removes a person who left. Discord can reuse the number."""
        self._names = {
            ssrc: name for ssrc, name in self._names.items() if name != user_id
        }
