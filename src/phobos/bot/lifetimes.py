"""The time from the start of a bot to its end."""

from collections.abc import Awaitable, Callable
import contextlib
import inspect
import logging
import platform

import phobos
from phobos import callables
from phobos import errors
from phobos import gateway as gateway_lib
from phobos import interactions
from phobos import listeners
from phobos import plugins as plugins_lib
from phobos import restful
from phobos import sharding
from phobos.bot import checking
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
        uploader: uploading.CommandUploader | None,
        check: checking.StartCheck,
    ) -> None:
        """Remembers the parts. Nothing opens before `run`.

        Args:
            rest: Opens first and closes last.
            gateway: Opens last. It closes after the running work.
            dispatcher: Gets every event.
            plugins: What is loaded here unloads at the end.
            timers: They run only while the bot runs.
            uploader: Uploads the commands. `None` leaves this out.
            check: Finds mistakes before anything connects.
        """
        self._rest = rest
        self._gateway = gateway
        self._dispatcher = dispatcher
        self._plugins = plugins
        self._timers = timers
        self._uploader = uploader
        self._check = check
        self._was_used = False
        self._was_started = False

    async def run(self, prepare: PrepareFunction | None) -> None:
        """Runs the bot until its task is cancelled or an error ends it.

        Raises:
            errors.AlreadyUsedError: The bot was started before.
            errors.GatewayClosedError: Discord refused the bot.
            errors.StartError: Something is wrong with the bot, and it
                did not connect.
            Exception: What `prepare` raised.
        """
        if self._was_used:
            raise errors.AlreadyUsedError(
                "A bot works for one start only. Make a new Bot for each one."
            )
        self._was_used = True
        _log.info(
            "Phobos %s on Python %s",
            phobos.__version__,
            platform.python_version(),
        )
        # What comes in first, goes out last. Every part goes out, also
        # if another one fails on its way or somebody cancels it.
        async with contextlib.AsyncExitStack() as ending:
            ending.callback(self._note_the_end)
            await ending.enter_async_context(self._rest)
            # The bot stays online until its running work is done. So
            # the gateway has its place here, although it opens later.
            line = await ending.enter_async_context(
                contextlib.AsyncExitStack()
            )
            ending.push_async_callback(self._dispatcher.finish)
            await ending.enter_async_context(self._plugins)
            self._check.check(is_prepared=prepare is None)
            if prepare is not None:
                await _prepare(prepare)
                self._check.check()
            self._check.warn()
            await ending.enter_async_context(self._timers)
            if self._uploader is not None:
                await ending.enter_async_context(self._uploader)
            self._was_started = True
            await line.enter_async_context(self._gateway)
            self._check.watch()
            async for event in self._gateway:
                self._dispatcher.dispatch(event)

    def _note_the_end(self) -> None:
        """Logs the end, but not that of a bot that never started."""
        if self._was_started:
            _log.info("The bot has ended")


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
