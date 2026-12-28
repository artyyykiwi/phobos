"""Decides what happens when the work for a person fails."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
import logging
import time
from typing import Any, Final

from phobos import errors
from phobos.interactions import contexts

_log = logging.getLogger(__name__)

type ErrorHandler = Callable[
    [contexts.Context, Exception], Coroutine[Any, Any, object]
]
"""Deals with an error, or raises it again for the next one."""

_REFUSALS: Final = (errors.CheckFailedError, errors.BadValueError)
"""Errors with a text for the person. They are messages, not crashes."""

_FAILED: Final = "Something went wrong."

_NOT_ALLOWED: Final = (
    "I am not allowed to do this. I need a permission or a higher role."
)
"""Nobody reads which permission. The log says what Discord refused."""

_MISSING_RIGHTS: Final = (50_001, 50_013)
"""Discord's codes for a bot without access or without a permission."""


class Supervisor:
    """Does the work for people, and tells them when it fails.

    Commands, buttons and forms of a bot can share one. An error goes to
    the nearest place that wants it:

    1. The person reads a refusal as it is.
    2. The command's own handler comes next, if there is one.
    3. `error_handler` gets the rest. Without one, or if it fails too,
       the log gets the error, and the person reads one short sentence.
       It says if the bot lacks a permission, and else nothing.
    """

    def __init__(self) -> None:
        """Starts without a handler."""
        self.error_handler: ErrorHandler | None = None
        """The handler of the whole bot."""

    async def run(
        self,
        work: Callable[[], Coroutine[Any, Any, object]],
        context: contexts.Context,
        *,
        name: str,
        on_error: ErrorHandler | None = None,
    ) -> None:
        """Does the work. No error gets out, only a cancel.

        Args:
            work: What to do.
            context: Who waits for it.
            name: What the log calls it, such as `/play`.
            on_error: The handler that belongs to this work.
        """
        started = time.monotonic()
        async with context.watch():
            try:
                await perform(work())
            except Exception as error:  # Any code can be in there.
                await self._settle(error, context, name, on_error)
            else:
                if not context.is_answered:
                    await context.finish(name)
        milliseconds = (time.monotonic() - started) * 1000
        _log.debug("%s took %.0f ms", name, milliseconds)

    async def tell(self, context: contexts.Context, text: str) -> None:
        """Tells the person why something did not work.

        If the text cannot be sent, they read one short sentence.
        """
        for sentence in dict.fromkeys((text, _FAILED)):
            try:
                await context.explain(sentence)
            except Exception as error:  # Any kind of context can fail.
                _log.warning("Phobos could not tell the person. %s", error)
            else:
                return

    async def _settle(
        self,
        error: Exception,
        context: contexts.Context,
        name: str,
        on_error: ErrorHandler | None,
    ) -> None:
        """Finds the place that wants this error."""
        first = error
        sentence = _find_sentence(error)
        for handler in (on_error, self.error_handler):
            if handler is None or isinstance(error, _REFUSALS):
                continue
            try:
                await perform(handler(context, error))
            except Exception as passed_on:
                error = passed_on
                continue
            if not context.is_answered:
                await self.tell(context, sentence)
            return
        if isinstance(error, _REFUSALS):
            await self.tell(context, str(error))
            return
        # What people entered stays out, because it may be private.
        _log.error("%s failed", name, exc_info=first)
        if error is not first:
            _log.error(
                "A handler for the errors of %s failed", name, exc_info=error
            )
        await self.tell(context, sentence)


def _find_sentence(error: Exception) -> str:
    """Returns what a person may read about an error that is no text."""
    if isinstance(error, errors.HTTPError) and error.code in _MISSING_RIGHTS:
        return _NOT_ALLOWED
    return _FAILED


async def perform[T](work: Awaitable[T]) -> T:
    """Waits for code that can do anything.

    If it waited for another task, and somebody cancelled that one, then
    the code failed. Without this, it would look like a cancel of the
    current task, and nobody would hear about it.

    Args:
        work: What the code returned, for example a coroutine.

    Raises:
        errors.TaskCancelledError: The code waited for a cancelled task.
    """
    try:
        return await work
    except asyncio.CancelledError as error:
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            raise
        raise errors.TaskCancelledError(
            "The code waited for a task that somebody cancelled."
        ) from error
