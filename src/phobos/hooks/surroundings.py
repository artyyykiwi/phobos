"""Everything that runs around one use of a command or a button."""

from collections.abc import Callable, Coroutine, Sequence
import contextlib
import inspect
import logging
from typing import Any, Final, Protocol

import msgspec

from phobos import callables
from phobos import errors
from phobos import interactions
from phobos.hooks import around
from phobos.hooks import checks as checks_lib
from phobos.hooks import limits

_log = logging.getLogger(__name__)

_REFUSAL: Final = "You may not use this."
"""What people read when a check only returned `False`."""

_noted: Final[set[str]] = set()
"""The names of the checks about which the log has its line."""


class Tracker(Protocol):
    """Knows what people use at this moment, for example of a plugin.

    So a plugin can wait for the last ones before it closes anything.
    """

    def track(
        self, context: interactions.Context, /
    ) -> contextlib.AbstractAsyncContextManager[object]:
        """Goes around the work itself, or around the suggestions.

        Args:
            context: Who wants it.
        """
        ...

    def hold(self) -> contextlib.AbstractAsyncContextManager[object]:
        """Goes around a whole use.

        That is the work with all its hooks, then its error function,
        and then the answer about the error.
        """
        ...


class Surroundings(msgspec.Struct, frozen=True, kw_only=True, eq=False):
    """Who may use something, where, and what runs around it."""

    checks: Sequence[checks_lib.Check] = ()
    hooks: Sequence[around.Hook] = ()
    is_enabled: Callable[[int], bool] | None = None
    """Whether it works in a server. Without it, it works everywhere."""

    tracker: Tracker | None = None
    """What counts the uses. Without it, nobody does."""

    def hold(self) -> contextlib.AbstractAsyncContextManager[object]:
        """Goes around a whole use, with its error function."""
        if self.tracker is None:
            return contextlib.nullcontext()
        return self.tracker.hold()

    def track_suggestions(
        self, context: interactions.Context
    ) -> contextlib.AbstractAsyncContextManager[object]:
        """Goes around checks before a use, because hooks do not.

        They run for suggestions, and before somebody reads in chat how
        to write a command.

        Args:
            context: Who types something.
        """
        if self.tracker is None:
            return contextlib.nullcontext()
        return self.tracker.track(context)

    def check_server(self, context: interactions.Context) -> None:
        """Looks whether it works in this server.

        Raises:
            errors.CheckFailedError: It is turned off here.
        """
        server = context.guild_id
        if self.is_enabled and server and not self.is_enabled(server):
            raise errors.CheckFailedError("This is turned off in this server.")

    async def check(
        self, context: interactions.Context, *, is_use: bool = True
    ) -> None:
        """Asks everything that can refuse the person.

        Args:
            context: Who wants to use it.
            is_use: Whether someone uses it now. Suggestions are no use,
                and neither is a mistake in chat, so they do not start a
                cooldown.

        Raises:
            errors.CheckFailedError: The person may not use it.
        """
        for check in self.checks:
            if is_use or not isinstance(check, limits.Cooldown):
                result = await check(context)
                if _is_no_answer(result):
                    _log_mistake(callables.get_name(check), result)
                    raise errors.CheckFailedError(_REFUSAL)
                # A check without `return` gives `None`. That is a yes.
                if result is not None and not result:
                    _note_once(callables.get_name(check))
                    raise errors.CheckFailedError(_REFUSAL)

    async def surround(
        self,
        context: interactions.Context,
        work: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        """Enters the hooks, checks the person, and does the work.

        If it is turned off in this server, not even its hooks run.

        Raises:
            errors.CheckFailedError: The person may not use it.
        """
        self.check_server(context)
        failure: BaseException | None = None
        async with contextlib.AsyncExitStack() as stack:
            try:
                for hook in self.hooks:
                    await stack.enter_async_context(hook(context))
                await self.check(context)
                await work()
            except BaseException as error:
                failure = error
                raise
        if failure is not None:
            # A hook that catches the error would hide the failed work.
            raise failure


def _is_no_answer(result: object) -> bool:
    """Whether a check forgot to wait for its answer, or to ask for it.

    Python counts all such objects as true, so they would let everybody
    in.
    """
    return inspect.isawaitable(result) or callable(result)


def _log_mistake(name: str, result: object) -> None:
    """Says what a check has to write instead.

    Args:
        name: The name of the check.
        result: What it returned. Nobody waits for it any more.
    """
    if callable(result):
        _log.error(
            "The check %s refused somebody, because it returned %s and did "
            "not call it. Return the answer of the call, or put it into "
            "checks=[...] beside this one.",
            name,
            callables.get_name(result),
        )
        return
    forgotten = getattr(result, "__name__", "")
    _log.error(
        "The check %s refused somebody, because it did not wait for its "
        "answer. Write await, such as return await %s.",
        name,
        f"{forgotten}(...)" if forgotten else "...",
    )
    if inspect.iscoroutine(result):
        result.close()  # Or Python complains that nobody waited for it.


def _note_once(name: str) -> None:
    """Says once that a check refuses by what it returns.

    Before 0.0.4, such a check let everybody in, so an old bot can
    suddenly refuse people. One line for each check says why.
    """
    if name not in _noted:
        _noted.add(name)
        _log.info(
            "The check %s returned a false value, so it refused somebody. "
            "To say why, let it raise errors.CheckFailedError(...).",
            name,
        )
