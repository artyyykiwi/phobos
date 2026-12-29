"""The time from the start of a bot to its end."""

import asyncio
from collections.abc import Awaitable, Callable, Generator
import contextlib
import inspect
import logging
import platform
from typing import Any

import phobos
from phobos import callables
from phobos import errors
from phobos import gateway as gateway_lib
from phobos import interactions
from phobos import listeners
from phobos import plugins as plugins_lib
from phobos import restful
from phobos import sharding
from phobos.bot import calls as calls_lib
from phobos.bot import checking
from phobos.bot import contents as contents_lib
from phobos.bot import jobs as jobs_lib
from phobos.bot import limits
from phobos.bot import people
from phobos.bot import starting
from phobos.bot import timers as timers_lib
from phobos.bot import uploading

_log = logging.getLogger(__name__)

type Gateway = gateway_lib.GatewayClient | sharding.ShardedGateway
"""What brings the events of a bot."""

type PrepareFunction = Callable[[], Awaitable[object]]
"""An `async def` that gets a bot ready, for example with plugins."""


class Lifetime:
    """Opens the parts of a bot in order, and closes all of them."""

    def __init__(
        self,
        *,
        rest: restful.RESTClient,
        gateway: Gateway,
        dispatcher: listeners.Dispatcher,
        plugins: plugins_lib.PluginManager,
        timers: timers_lib.Timers,
        jobs: jobs_lib.Jobs,
        calls: calls_lib.Calls,
        uploader: uploading.CommandUploader | None,
        check: checking.StartCheck,
        limit: limits.SessionLimit,
        arrivals: starting.Arrivals,
        loader: people.MemberLoader,
        contents: contents_lib.ContentWatch,
    ) -> None:
        """Remembers the parts. Nothing opens before `run`.

        Args:
            rest: Opens first and closes last.
            gateway: Opens last. It closes after the running work.
            dispatcher: Gets every event.
            plugins: What is loaded here unloads at the end.
            timers: They run only while the bot runs.
            jobs: They end after the handlers, which may start some.
            calls: They end before the plugins, which may use them.
            uploader: Uploads the commands. `None` leaves this out.
            check: Finds mistakes before anything connects.
            limit: Stops a bot that has started too often today.
            arrivals: Says when all servers are there.
            loader: Fills the cache with people.
            contents: Says why messages have no text.
        """
        self._rest = rest
        self._gateway = gateway
        self._dispatcher = dispatcher
        self._plugins = plugins
        self._timers = timers
        self._jobs = jobs
        self._calls = calls
        self._uploader = uploader
        self._check = check
        self._limit = limit
        self._arrivals = arrivals
        self._loader = loader
        self._contents = contents
        self._was_used = False
        self._was_started = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task[Any] | None = None
        """What `stop` cancels. None as soon as the end has begun."""

        self._must_stop = False
        self._has_cancelled = False

    async def run(self, prepare: PrepareFunction | None) -> None:
        """Runs the bot until somebody stops it or an error ends it.

        Raises:
            errors.AlreadyUsedError: The bot was started before.
            errors.GatewayClosedError: Discord refused the bot.
            errors.StartError: Something is wrong with the bot, and it
                did not connect.
            Exception: What `prepare` raised.
        """
        self._refuse_if_used()
        self._was_used = True
        _log.info(
            "Phobos %s on Python %s",
            phobos.__version__,
            platform.python_version(),
        )
        # What comes in first, goes out last. Every part goes out, also
        # if another one fails on its way or somebody cancels it.
        with self._take_stop():
            async with contextlib.AsyncExitStack() as ending:
                ending.callback(self._note_the_end)
                await ending.enter_async_context(self._rest)
                # The bot stays online until its running work is done.
                # So the gateway has its place here, although it opens
                # later.
                line = await ending.enter_async_context(
                    contextlib.AsyncExitStack()
                )
                try:
                    await self._get_ready(ending, prepare)
                    # `prepare` can stop the bot, or catch every cancel.
                    if not self._must_stop:
                        await self._follow_events(ending, line)
                finally:
                    self._task = None

    async def check(self, prepare: PrepareFunction | None) -> None:
        """Does all that `run` does before it connects, and ends then.

        `stop` ends it calmly too.

        Raises:
            errors.AlreadyUsedError: The bot was started before.
            errors.StartError: Something is wrong with the bot.
            Exception: What `prepare` raised.
        """
        self._refuse_if_used()
        try:
            with self._take_stop():
                async with contextlib.AsyncExitStack() as ending:
                    try:
                        await self._get_ready(ending, prepare)
                    except Exception as error:
                        _explain_check(error)
                        raise
                    finally:
                        self._task = None
        finally:
            # The bot can still start, and then stop again.
            self._loop = None
            self._must_stop = self._has_cancelled = False

    def stop(self) -> None:
        """Ends `run` or `check` calmly, from any thread.

        A second call is fine.

        Raises:
            errors.NotConnectedError: The bot has not started.
        """
        if self._loop is None:
            raise errors.NotConnectedError(
                "app.stop() ends a bot that runs, but this one has not "
                "started."
            )
        if self._task is None or self._must_stop:
            return  # It ends already.
        self._must_stop = True
        _log.info("The bot ends, because app.stop() was called")
        # The loop is closed if something has ended the whole program.
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._cancel)

    async def _get_ready(
        self,
        ending: contextlib.AsyncExitStack,
        prepare: PrepareFunction | None,
    ) -> None:
        """Opens what needs no connection, and looks for mistakes."""
        # Handlers may still start a job while they finish.
        await ending.enter_async_context(self._jobs)
        ending.push_async_callback(self._dispatcher.finish)
        await ending.enter_async_context(self._plugins)
        await ending.enter_async_context(self._calls)
        self._check.check(is_prepared=prepare is None)
        if prepare is not None:
            await _prepare(prepare)
            self._check.check()
        self._check.warn()

    async def _follow_events(
        self,
        ending: contextlib.AsyncExitStack,
        line: contextlib.AsyncExitStack,
    ) -> None:
        """Connects, and gives every event to its handlers."""
        # A bot that may not start should not do half of it each time.
        await self._limit.check()
        await ending.enter_async_context(self._timers)
        self._plugins.start_timers()
        if self._uploader is not None:
            await ending.enter_async_context(self._uploader)
        # Nobody may hear that the bot is online while it says goodbye.
        ending.callback(self._arrivals.close)
        self._was_started = True
        await line.enter_async_context(self._gateway)
        self._check.watch()
        async for event in self._gateway:
            self._dispatcher.dispatch(event)
            self._arrivals.look(event)
            self._loader.look(event)
            self._contents.look(event)
            # Until the next event comes, this would be the last one who
            # holds it, and with it the text of a deleted message.
            del event

    @contextlib.contextmanager
    def _take_stop(self) -> Generator[None]:
        """Lets `stop` cancel the block, and hides only that cancel.

        A cancel from outside, or both together, goes on as usual.
        """
        task = asyncio.current_task()
        before = 0 if task is None else task.cancelling()
        self._loop, self._task = asyncio.get_running_loop(), task

        def take_back() -> bool:
            """Whether nobody else has cancelled the task."""
            if task is None or not self._has_cancelled:
                return False
            return task.uncancel() <= before

        try:
            yield
        except asyncio.CancelledError:
            if not take_back():
                raise
        except BaseException:
            take_back()
            raise
        else:
            take_back()

    def _cancel(self) -> None:
        """Cancels `run`, but not what it does at the end."""
        # After a check, this may come too late, and a start runs then.
        if self._task is not None and self._must_stop:
            self._has_cancelled = True
            self._task.cancel()

    def _refuse_if_used(self) -> None:
        """Lets a bot start only once.

        Raises:
            errors.AlreadyUsedError: It was started before.
        """
        if self._was_used:
            raise errors.AlreadyUsedError(
                "A bot works for one start only. Make a new Bot for each one."
            )

    def _note_the_end(self) -> None:
        """Logs the end, but not that of a bot that never started."""
        if self._was_started:
            _log.info("The bot has ended")


def _explain_check(error: Exception) -> None:
    """Adds why nobody can ask Discord for anything during a check."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, errors.NotConnectedError):
            error.add_note(
                "app.check() does not connect to Discord, so what prepares "
                "the bot can ask for nothing there. Catch "
                "errors.NotConnectedError around that call, or do it later, "
                "in a handler for bot.Started."
            )
            return
        cause = cause.__cause__


async def _prepare(prepare: PrepareFunction) -> None:
    """Runs the function that the user gave.

    Raises:
        errors.StartError: It is no `async def`.
        errors.TaskCancelledError: It waited for a cancelled task.
    """
    if inspect.iscoroutine(prepare):
        prepare.close()  # Or Python warns that nobody waited for it.
    if not callable(prepare):
        raise errors.StartError(
            [
                "What prepares the bot must be a function. Write lambda: in "
                "front of it, such as "
                'app.run(lambda: app.plugins.load_folder("my_bot.plugins")).'
            ]
        )
    work: object = prepare()
    if not inspect.isawaitable(work):
        name = callables.get_name(prepare)
        raise errors.StartError(
            [f"{name} prepares the bot, so write it with async def."]
        )
    await interactions.perform(work)
