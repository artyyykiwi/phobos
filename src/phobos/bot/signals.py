"""Ends a program calmly when somebody asks for it."""

import asyncio
from collections.abc import Callable, Coroutine, Generator
import contextlib
import logging
import math
import random
import signal
import sys
import threading
import time
from typing import Any, Final

_log = logging.getLogger(__name__)

if sys.platform == "win32":
    # There, nobody can send SIGTERM. A program that wants to end
    # another one sends Ctrl+Break.
    _SIGNALS: Final = (signal.SIGINT, signal.SIGTERM, signal.SIGBREAK)
else:
    _SIGNALS: Final = (signal.SIGINT, signal.SIGTERM)
    """Ctrl+C, and what servers and Docker send."""

_ONE_PRESS: Final = 1.0
"""The seconds in which all signals mean the same request.

A program can get one twice, because tools such as `uv run` pass on what
everybody has got already.
"""

_BEAT: Final = 0.05
"""The seconds between two looks at what still runs, on average."""

_BLOCKED: Final = 0.5
"""The seconds without a look after which something blocks the loop."""

_PATIENCE: Final = 5.0
"""The seconds that forgotten tasks get to end."""

_HURRY: Final = 2.0
"""The seconds that everything gets after a second Ctrl+C."""


class Stopper:
    """Ends a task after a signal, and everything after a second Ctrl+C.

    It uses `signal.signal`, because the loop of Windows has nothing
    else. The tests pass there with Ctrl+Break. No test presses Ctrl+C
    there, because Windows sends it to every program of the console.
    """

    def __init__(
        self, loop: asyncio.AbstractEventLoop, task: asyncio.Task[Any]
    ) -> None:
        """Remembers what to end."""
        self._loop = loop
        self._task = task
        self._asked = loop.create_future()
        self._is_cancelled = False
        self._must_hurry = False
        self._deadline = math.inf
        self._pressed_at: float | None = None
        self._looked_at = 0.0

    @contextlib.contextmanager
    def listening(self) -> Generator[None]:
        """Takes the signals. After that, the old handlers are back."""
        # Python has signals only in the main thread.
        if threading.current_thread() is not threading.main_thread():
            yield
            return
        before = {
            number: signal.signal(number, self._receive) for number in _SIGNALS
        }
        try:
            yield
        finally:
            for number, handler in before.items():
                signal.signal(number, handler or signal.SIG_DFL)

    def stop(self) -> None:
        """Asks for the calm end. A second call changes nothing."""
        if not self._asked.done():
            self._asked.set_result(None)

    async def wait_for_end(self) -> set[asyncio.Task[Any]]:
        """Waits for the task, and then for all that it leaves behind.

        Some programs end by cancelling all tasks, and this is one of
        them. It goes on then, because the others still need it.

        Returns:
            The tasks that go on after every cancel.
        """
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.wait(
                {self._task, self._asked}, return_when=asyncio.FIRST_COMPLETED
            )
        if self._asked.done() and not self._task.done():
            _log.info("The bot ends. Press Ctrl+C again to stop it at once")
        await self._outlast({self._task})
        self._deadline = min(self._deadline, time.monotonic() + _PATIENCE)
        return await self._outlast(_cancel_others())

    async def _outlast(
        self, tasks: set[asyncio.Task[Any]]
    ) -> set[asyncio.Task[Any]]:
        """Waits for some tasks, and returns those that still run."""
        while tasks and time.monotonic() < self._deadline:
            self._looked_at = time.monotonic()
            self._cancel_once()
            if self._must_hurry:
                # Each step of a goodbye can use up one cancel.
                _cancel_others()
            # The task may have a rhythm too. This must not share it.
            beat = _BEAT * random.uniform(0, 2)
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait(tasks, timeout=beat)
            tasks = {task for task in tasks if not task.done()}
        return tasks

    def _cancel_once(self) -> None:
        """Cancels the task. A second cancel would cut off its goodbye.

        A timeout that ends in the task looks like a cancel, but the
        task goes on after it. So this has to be called again and again.
        """
        if not (self._is_cancelled or self._task.cancelling()):
            self._is_cancelled = True
            self._task.cancel()

    def _receive(self, number: int, _: object) -> None:
        """Python calls this in the middle of any other code."""
        now = time.monotonic()
        if self._pressed_at is None:
            self._pressed_at = self._looked_at = now
            self._loop.call_soon_threadsafe(self.stop)
            return
        # Only a person is in a hurry. Servers send another signal then.
        if number != signal.SIGINT or now - self._pressed_at < _ONE_PRESS:
            return
        self._pressed_at = now
        if now - self._looked_at > _BLOCKED:
            self._looked_at = now
            raise KeyboardInterrupt  # Nothing else ends the code there.
        self._loop.call_soon_threadsafe(self._hurry)

    def _hurry(self) -> None:
        """Lets nothing take long any more."""
        _log.warning("The bot stops at once, so some work is not done")
        self._must_hurry = True
        self._deadline = min(self._deadline, time.monotonic() + _HURRY)


def run(work: Callable[[], Coroutine[Any, Any, None]]) -> None:
    """Runs an `async def` until it ends, or until a signal comes.

    Args:
        work: It is cancelled after Ctrl+C or SIGTERM. Then this waits
            until it has ended, and returns as if nothing went wrong.
    """
    runner = asyncio.Runner()
    loop = runner.get_loop()
    task = loop.create_task(work())
    stopper = Stopper(loop, task)
    ending = loop.create_task(stopper.wait_for_end())
    failure: BaseException | None = None
    with stopper.listening():
        while not ending.done():
            try:
                loop.run_until_complete(ending)
            except BaseException as stopped:
                # A handler may call `sys.exit`, which stops the loop in
                # the middle of everything. The end still comes first.
                failure = failure or stopped
                stopper.stop()
    if stubborn := ending.result():
        _log.error(
            "These tasks go on after every cancel, so the bot leaves them "
            "behind: %s. Does one catch every error with a bare `except`?",
            ", ".join(task.get_name() for task in stubborn),
        )
        _keep(runner, stubborn)
    else:
        runner.close()
    if task.done() and not task.cancelled():
        error = task.exception()
        failure = failure or error
    if failure is not None:
        raise failure


def _cancel_others() -> set[asyncio.Task[Any]]:
    """Cancels all tasks except this one, and returns them."""
    others = asyncio.all_tasks() - {asyncio.current_task()}
    for task in others:
        task.cancel()
    return others


def _keep(*things: object) -> None:
    """Keeps things until the program ends, and never cleans them up.

    When Python cleans up a task, its code runs once more. If that goes
    on after every error, it would go on for ever. But Python touches
    nothing that a daemon thread holds.
    """
    threading.Thread(
        target=lambda *_: threading.Event().wait(), args=things, daemon=True
    ).start()
