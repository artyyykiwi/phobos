"""What the registries of commands and of components share."""

from collections.abc import Callable, Coroutine, Sequence
import functools
from typing import Any, TypedDict

from phobos import interactions
from phobos import shared as shared_lib
from phobos import signatures
from phobos.hooks import around
from phobos.hooks import checks as checks_lib
from phobos.hooks import rules
from phobos.hooks import surroundings
from phobos.hooks import usable


class RegistrySettings(TypedDict, total=False):
    """What every registry can set."""

    shared: shared_lib.Values | None
    """What functions can ask for. Without it, there is a new one."""

    checks: Sequence[checks_lib.Check]
    """They run before the checks of everything in the registry."""

    hooks: Sequence[around.Hook]
    """They run around the hooks of everything in the registry."""

    supervisor: interactions.Supervisor | None
    """What deals with errors. Without it, there is a new one."""


class Registry:
    """Runs what people use, and deals with its errors."""

    def __init__(
        self,
        rest: interactions.AnswerCalls,
        *,
        shared: shared_lib.Values | None = None,
        checks: Sequence[checks_lib.Check] = (),
        hooks: Sequence[around.Hook] = (),
        supervisor: interactions.Supervisor | None = None,
    ) -> None:
        """Starts empty.

        Args:
            rest: What sends the answers, such as a `RESTClient`.
            shared: See `RegistrySettings`, also for the rest.
            checks: They run first.
            hooks: They run outside.
            supervisor: What deals with errors.

        Raises:
            errors.CommandError: A check or a hook could not work.
        """
        rules.check_surroundings(type(self).__name__, checks, hooks)
        self.shared: shared_lib.Values = (
            shared_lib.Values() if shared is None else shared
        )
        self._rest = rest
        self._checks = checks
        self._hooks = hooks
        self._supervisor = supervisor or interactions.Supervisor()
        self._error_handler: signatures.SharedFunction | None = None

    def handles_errors[F: usable.ErrorFunction](self, function: F) -> F:
        """Marks the function that gets every error nobody else handled.

        Without one, the log gets the error, and the person reads one
        short sentence. A later function replaces the first one.

        Args:
            function: An `async def`. After the context and the error,
                it can ask for shared values.

        Raises:
            errors.SignatureError: Phobos could not call the function.
        """
        handler = signatures.SharedFunction(
            function, given=(interactions.Context, Exception)
        )
        self._error_handler = handler
        self._supervisor.error_handler = functools.partial(
            handler.call, self.shared
        )
        return function

    def list_missing(self) -> list[str]:
        """Returns one sentence for each thing that is not there yet.

        Look at this before the bot connects.
        """
        if (handler := self._error_handler) is None:
            return []
        return self.shared.list_missing(handler.name, handler.needs)

    async def _supervise(
        self,
        use: usable.Usable,
        around_it: surroundings.Surroundings,
        context: interactions.Context,
        work: Callable[[], Coroutine[Any, Any, None]],
        *,
        name: str,
    ) -> None:
        """Does the work inside the hooks, and deals with its errors.

        Args:
            use: The copy for this use.
            around_it: Its checks and hooks, and those of its owners.
            context: Who wants it.
            work: What the copy itself does.
            name: What the log calls it, such as `/play`.
        """
        context.is_private = use.ephemeral
        async with around_it.hold():
            await self._supervisor.run(
                functools.partial(around_it.surround, context, work),
                context,
                name=name,
                on_error=use.on_error,
            )
