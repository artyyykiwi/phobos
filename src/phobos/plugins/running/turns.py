"""Lets the calls of one manager happen one after the other."""

import asyncio
from collections.abc import AsyncGenerator, Callable, Coroutine
import contextlib
import contextvars
from typing import Any, Final

from phobos import errors

_mark: Final = contextvars.ContextVar[object]("mark", default=None)
"""Stands for the plugin that loads or unloads with the code here.

A new task inherits it, so `asyncio.gather` in `on_load` counts too.
"""


def has_mark(mark: object) -> bool:
    """Whether the code here runs in a task that has this mark."""
    return _mark.get() is mark


def start_task[T](
    work: Coroutine[Any, Any, T], *, name: str | None, mark: object
) -> asyncio.Task[T]:
    """Starts a task with its own mark, not with the one around it.

    Args:
        work: What it does.
        name: What the log calls it.
        mark: See `has_mark`.
    """
    return asyncio.create_task(work, name=name, context=make_context(mark))


def make_context(mark: object) -> contextvars.Context:
    """Copies the context variables of now, with another mark.

    Args:
        mark: See `has_mark`.
    """
    context = contextvars.copy_context()
    context.run(_mark.set, mark)
    return context


def make_job_context() -> contextvars.Context:
    """Copies the context variables of now, for a job of its own.

    `on_load` cannot load other plugins, because its own plugin would
    wait for itself, and Phobos finds that out with a context variable.
    A job that nobody waits for may load some. `Scope.spawn` and
    `Bot.spawn` start their jobs with this, and a tool of your own can
    do it with `tasks.start_job(work(), context=...)`.
    """
    return make_context(None)


def cut_off(limit: asyncio.Timeout, *, seconds: float = 0) -> bool:
    """Ends a block after some time.

    Returns:
        Whether this is the first call. The others change nothing.
    """
    if limit.when() is not None:
        return False
    limit.reschedule(asyncio.get_running_loop().time() + seconds)
    return True


class Turns:
    """Knows who calls the manager, and lets one of them work at a time.

    A plugin that ends waits for its commands. It must leave out those
    that call the manager themselves, or both would wait for ever.
    """

    def __init__(self, on_end: Callable[[], None] | None = None) -> None:
        """Starts with nobody.

        Args:
            on_end: Runs at the end of each turn, before the next one.
        """
        self._on_end = on_end
        self._loop: asyncio.AbstractEventLoop | None = None

        self.changed = asyncio.Event()
        """Somebody came, or something that a plugin does has ended."""

        self.callers: set[asyncio.Task[Any] | None] = set()
        """Every task that waits for the manager, or works in it."""

        self._lock = asyncio.Lock()
        self._limits: set[asyncio.Timeout] = set()

    @contextlib.asynccontextmanager
    async def take(self) -> AsyncGenerator[None]:
        """Waits for the others, and then keeps them out.

        Raises:
            errors.PluginError: `take_last` has stopped the block.
        """
        try:
            async with asyncio.timeout(None) as limit:
                self._limits.add(limit)
                try:
                    async with self._take():
                        yield
                finally:
                    self._limits.remove(limit)
        except TimeoutError as error:
            raise errors.PluginError(
                "This was stopped, because all plugins unload now."
            ) from error

    @contextlib.asynccontextmanager
    async def take_last(self, *, seconds: float) -> AsyncGenerator[None]:
        """Does the same, but soon, and whatever happens meanwhile.

        A cancel in the line stops the others at once. It comes out
        after the block, or nobody would unload the plugins.

        Args:
            seconds: How long the others may go on. Then they are
                stopped, so none of them can hold up the end.
        """
        for limit in self._limits:
            cut_off(limit, seconds=seconds)
        cancel: asyncio.CancelledError | None = None
        async with contextlib.AsyncExitStack() as turn:
            while True:
                try:
                    await turn.enter_async_context(self._take())
                    break
                except asyncio.CancelledError as error:
                    cancel = error
                    now = asyncio.get_running_loop().time()
                    for limit in self._limits:
                        if not limit.expired():
                            limit.reschedule(now)
            yield
        if cancel is not None:
            raise cancel

    @contextlib.asynccontextmanager
    async def _take(self) -> AsyncGenerator[None]:
        self._follow_loop()
        caller = asyncio.current_task()
        self.callers.add(caller)
        self.changed.set()
        try:
            async with self._lock:
                try:
                    yield
                finally:
                    if self._on_end is not None:
                        self._on_end()
        finally:
            self.callers.remove(caller)

    def _follow_loop(self) -> None:
        """Lets a manager work in one event loop after the other.

        Both of these belong to the first loop in which somebody has
        waited for them. In the next one, nobody waits yet.
        """
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            self._loop = loop
            self.changed = asyncio.Event()
            self._lock = asyncio.Lock()
