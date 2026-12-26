"""What someone asked for, with everything that runs around it."""

from collections.abc import Callable, Coroutine
import contextlib
from typing import Any

import msgspec

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos.commands import base
from phobos.commands import shelves


class Found(msgspec.Struct, frozen=True, kw_only=True):
    """What someone asked for by its name."""

    path: tuple[str, ...]
    """The names of its groups, and its own. Never an alias."""

    is_enabled: Callable[[int], bool] | None = None
    """Whether it works in a server. Without it, it works everywhere."""

    def check_server(self, context: interactions.Context) -> None:
        """Looks whether it works in this server.

        Raises:
            errors.CheckFailedError: It is turned off here.
        """
        server = context.guild_id
        if self.is_enabled and server and not self.is_enabled(server):
            raise errors.CheckFailedError("This is turned off in this server.")


class FoundGroup(Found, frozen=True, kw_only=True):
    """A group that someone wrote without one of its commands."""

    names: tuple[str, ...]
    """The names that can follow in a chat message, without aliases."""


class FoundCommand[C: base.RunnableCommand](Found, frozen=True, kw_only=True):
    """A command that someone asked for.

    It joins the checks and the hooks of the bot, the plugin, the groups
    and the command itself, in this order.
    """

    command: C
    checks: tuple[hooks_lib.Check, ...] = ()
    hooks: tuple[hooks_lib.Hook, ...] = ()

    @property
    def name(self) -> str:
        """The whole name for the log, such as `/music play`."""
        return shelves.write_name(
            self.command.command_type, " ".join(self.path)
        )

    async def check(
        self, context: interactions.Context, *, is_use: bool = True
    ) -> None:
        """Asks everything that can refuse the person.

        Args:
            context: Who wants to use the command.
            is_use: Whether someone uses it now. Suggestions are no use,
                so they do not start a cooldown.

        Raises:
            errors.CheckFailedError: The person may not use it.
        """
        for check in self.checks:
            if is_use or not isinstance(check, hooks_lib.Cooldown):
                await check(context)

    async def surround(
        self,
        context: interactions.Context,
        work: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        """Enters the hooks, checks the person, and does the work.

        If the command is turned off in this server, not even its hooks
        run.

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
            # A hook that catches the error would hide a failed command.
            raise failure
