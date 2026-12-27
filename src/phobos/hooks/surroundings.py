"""Everything that runs around one use of a command or a button."""

from collections.abc import Callable, Coroutine, Sequence
import contextlib
from typing import Any, Protocol

import msgspec

from phobos import errors
from phobos import interactions
from phobos.hooks import around
from phobos.hooks import checks as checks_lib
from phobos.hooks import limits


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
        """Goes around suggestions, because hooks do not.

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
                so they do not start a cooldown.

        Raises:
            errors.CheckFailedError: The person may not use it.
        """
        for check in self.checks:
            if is_use or not isinstance(check, limits.Cooldown):
                await check(context)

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
