"""What a bot does beside its handlers, commands and timers."""

import asyncio
from collections.abc import Coroutine
import datetime
import logging
from typing import Any, Final, Self

from phobos import errors
from phobos import plugins
from phobos import tasks

_log = logging.getLogger(__name__)

_PATIENCE: Final = 5.0
"""The seconds that all jobs together get to clean up."""


class Jobs:
    """Starts jobs while the bot runs, and ends all of them with it."""

    def __init__(self) -> None:
        """Starts closed."""
        # Python may drop a task that nobody keeps.
        self._running = set[asyncio.Task[Any]]()
        self._loop: asyncio.AbstractEventLoop | None = None

    def spawn[T](
        self,
        work: Coroutine[Any, Any, T],
        *,
        name: str | None,
        after: datetime.timedelta | float | None,
    ) -> asyncio.Task[T]:
        """Starts a job. See `Bot.spawn`."""
        job = tasks.start_job(
            work,
            name=name,
            after=after,
            check=self._check_open,
            # `on_load` can start it, but the plugin does not wait.
            context=plugins.make_job_context(),
        )
        self._running.add(job)
        job.add_done_callback(self._running.discard)
        return job

    async def __aenter__(self) -> Self:
        """Takes jobs from now on."""
        self._loop = asyncio.get_running_loop()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Ends all of them together, and takes no new one."""
        self._loop = None
        jobs = tuple(self._running)
        ends = await asyncio.gather(
            *(tasks.end_job(job, patience=_PATIENCE) for job in jobs),
            return_exceptions=True,
        )
        for job, end in zip(jobs, ends, strict=True):
            if end is not None:
                _log.error(
                    "The job %s was cancelled, but it still runs",
                    job.get_name(),
                )

    def _check_open(self) -> None:
        """Refuses a job that nobody would end.

        Raises:
            errors.NotConnectedError: The bot does not run, or this is
                another thread.
        """
        if self._loop is None or self._loop is not _find_loop():
            raise errors.NotConnectedError(
                "app.spawn works only while the bot runs, and only in its "
                "event loop. Before the start, use it in the function that "
                "you give to app.run. In another thread, use "
                "asyncio.run_coroutine_threadsafe."
            )


def _find_loop() -> asyncio.AbstractEventLoop | None:
    """Returns the loop in which this code runs, if there is one."""
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None
