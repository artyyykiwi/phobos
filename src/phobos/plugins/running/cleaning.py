"""Remembers how to undo everything that a plugin has started."""

import asyncio
from collections.abc import Awaitable, Callable
import logging

from phobos import errors

_log = logging.getLogger(__name__)

type Remover = Callable[[], None]
"""Takes away a handler, a command or a timer. It never waits."""

type Ending = Callable[[BaseException | None], Awaitable[object]]
"""Closes something. It gets the error that stopped the loading."""


class Cleanup:
    """Undoes everything that one plugin has started, the newest first.

    One step that fails does not stop the others. Its error goes to the
    log.
    """

    def __init__(self, owner: str) -> None:
        """Starts with nothing to undo.

        Args:
            owner: The name of the plugin.
        """
        self._owner = owner
        self._is_open = True
        self._removers: list[Remover] = []
        self._endings: dict[object, tuple[str, Ending]] = {}

    def check_open(self) -> None:
        """Refuses new things that nobody would undo any more.

        Raises:
            errors.PluginError: The plugin has started to unload.
        """
        if not self._is_open:
            raise errors.PluginError(
                f"The plugin {self._owner!r} is not loaded any more, so its "
                "scope takes nothing new."
            )

    def add_remover(self, remove: Remover) -> Remover:
        """Keeps a remover until somebody calls it.

        Returns:
            A function that calls it early.
        """

        def remove_early() -> None:
            if remove_early in self._removers:
                self._removers.remove(remove_early)
                remove()

        self._removers.append(remove_early)
        return remove_early

    def add_ending(self, name: str, ending: Ending) -> Callable[[], None]:
        """Keeps what closes something at the end.

        Args:
            name: What the log calls it.
            ending: What closes it.

        Returns:
            A function that forgets it, because it closed by itself.
        """
        key = object()
        self._endings[key] = (name, ending)
        return lambda: self._endings.pop(key, None) and None

    def remove_all(self) -> None:
        """Takes away what lets people in. This happens at once."""
        self._is_open = False
        while self._removers:
            try:
                self._removers[-1]()
            except Exception:
                _log.exception(
                    "The plugin %r could not remove something", self._owner
                )

    async def end_all(self, failure: BaseException | None) -> None:
        """Closes everything else, one after the other.

        A cancel ends only the step that waits at that moment.

        Args:
            failure: What stopped the loading. A transaction can use it
                to undo its work.

        Raises:
            SystemExit: A step wants to end the program. It has to wait
                until everything is closed. `KeyboardInterrupt` too.
        """
        leaving: BaseException | None = None
        while self._endings:
            _, (name, ending) = self._endings.popitem()
            _log.debug("The plugin %r closes %s", self._owner, name)
            try:
                await ending(failure)
            except asyncio.CancelledError:
                _log.warning(
                    "The plugin %r did not wait for the end of %s, because "
                    "somebody cancelled that",
                    self._owner,
                    name,
                )
            except BaseException as error:
                _log.exception(
                    "The plugin %r could not close %s", self._owner, name
                )
                if isinstance(error, SystemExit | KeyboardInterrupt):
                    leaving = error
        if leaving is not None:
            raise leaving
