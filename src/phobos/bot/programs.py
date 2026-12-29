"""How a bot starts and ends, and what runs beside it."""

import asyncio
from collections.abc import Coroutine
import contextlib
import datetime
import functools
from typing import TYPE_CHECKING, Any, Never, overload

from phobos import callables
from phobos import errors
from phobos import logs as logs_lib
from phobos import models
from phobos.bot import banners
from phobos.bot import calls as calls_lib
from phobos.bot import checking
from phobos.bot import jobs as jobs_lib
from phobos.bot import lifetimes
from phobos.bot import mistakes
from phobos.bot import signals

if TYPE_CHECKING:
    from phobos import voice


class Program:
    """The part of a `Bot` that runs until somebody stops it."""

    gateway: lifetimes.Gateway

    def __init__(
        self,
        *,
        lifetime: lifetimes.Lifetime,
        jobs: jobs_lib.Jobs,
        calls: calls_lib.Calls,
        check: checking.StartCheck,
        logs: int | str | None,
        has_banner: bool,
    ) -> None:
        """Remembers the parts. Nothing runs yet.

        Args:
            lifetime: Opens and closes everything.
            jobs: Takes what `spawn` starts.
            calls: Joins the calls of `join_call`.
            check: Finds mistakes, also before the banner.
            logs: See `Bot`.
            has_banner: See `Bot`.
        """
        self._lifetime = lifetime
        self._running_jobs = jobs
        self._voice_calls = calls
        self._check = check
        self._logs = logs
        self._has_banner = has_banner

    @property
    def is_connected(self) -> bool:
        """Whether Discord listens to the bot right now, on all shards.

        A lost connection comes back by itself.
        """
        if "is_connected" in vars(self):
            own: bool = vars(self)["is_connected"]
            return own
        return self.gateway.is_connected

    @is_connected.setter
    def is_connected(self, value: Never) -> None:
        self._keep_own("is_connected", value)

    @property
    def latency(self) -> float:
        """The seconds that Discord took to answer the last heartbeat.

        It is `math.nan` while nobody knows it, such as in the first
        minute. With many shards, it is their average.
        """
        if "latency" in vars(self):
            own: float = vars(self)["latency"]
            return own
        return self.gateway.latency

    @latency.setter
    def latency(self, value: Never) -> None:
        self._keep_own("latency", value)

    def _keep_own(self, name: str, value: object) -> None:
        """Lets a subclass from before 0.0.4 have its own attribute.

        Raises:
            AttributeError: This is no subclass, so somebody wants to
                change what only Phobos knows.
        """
        if callables.is_from_phobos(type(self)):
            raise AttributeError(
                f"{name} only tells you something, so it cannot change."
            )
        vars(self)[name] = value

    def run(self, prepare: lifetimes.PrepareFunction | None = None) -> None:
        """Runs the bot until somebody stops it. It is the last line.

        It needs no token, because `Bot` has it. It also shows the log
        and a banner in the terminal. See `logs` and `banner` in `Bot`.

        Ctrl+C and SIGTERM end it calmly: plugins unload, running work
        gets some seconds, and the bot goes offline. Windows has no
        SIGTERM, so Ctrl+Break does the same there. If the end takes too
        long, press Ctrl+C again after a second. Then it ends at once,
        but Python still waits for threads such as `asyncio.to_thread`.

        Args:
            prepare: See `start`.

        Raises:
            errors.PhobosError: See `start`.
            ValueError: `logs` is no level.
        """
        if mistakes.is_text(prepare):
            del prepare  # Some tools print the variables after an error.
            raise errors.StartError([mistakes.TOKEN_IN_RUN])
        mistakes.check_loop()
        if self._logs is not None:
            logs_lib.setup(self._logs)
        # The banner comes after the first check. So if the bot cannot
        # start, its mistakes have the screen for themselves.
        if self._has_banner and self._check.passes(
            is_prepared=prepare is None
        ):
            banners.show()
        signals.run(functools.partial(self.start, prepare))

    async def start(
        self, prepare: lifetimes.PrepareFunction | None = None
    ) -> None:
        """Runs the bot in a loop that runs already.

        It sets up no log, because the program is yours. Call
        `logs.setup()` before it, or nobody sees what goes wrong later.

        To stop it, call `stop`, or cancel the task. It then ends as
        calmly as after Ctrl+C in `run`. Only `run` listens to SIGTERM,
        which Docker and systemd send. Every start needs a new `Bot`.

        Args:
            prepare: An `async def` that runs before the bot connects,
                for example to load plugins or to open a database.

        Raises:
            errors.AlreadyUsedError: The bot was started before.
            errors.GatewayClosedError: Discord refused the bot.
            errors.StartError: Something is wrong with the bot, so it
                did not connect. The error names every mistake.
            errors.TaskCancelledError: `prepare` waited for a task that
                somebody cancelled.
        """
        if mistakes.is_text(prepare):
            del prepare
            raise errors.StartError([mistakes.TOKEN_IN_RUN])
        await self._lifetime.run(prepare)

    async def check(
        self, prepare: lifetimes.PrepareFunction | None = None
    ) -> None:
        """Looks for mistakes as `start` does, but never connects.

        This is for a test, so that a mistake shows up before the bot
        runs. `prepare` really runs, and may load plugins and open a
        database. But what it asks of Discord fails, and no timer runs.
        After the check, the plugins are unloaded again, and the bot can
        still start.

        Example:
            async def test_the_bot_has_no_mistakes() -> None:
                await main.app.check(main.prepare)

        Args:
            prepare: The same as for `run`.

        Raises:
            errors.AlreadyUsedError: The bot was started before.
            errors.StartError: Something is wrong with the bot. The
                error names every mistake.
            Exception: What `prepare` raised.
        """
        if mistakes.is_text(prepare):
            del prepare
            raise errors.StartError([mistakes.TOKEN_IN_RUN])
        await self._lifetime.check(prepare)

    def stop(self) -> None:
        """Ends the bot as calmly as Ctrl+C, and returns at once.

        It works everywhere: in a command, in a job and in another
        thread. `run` and `start` return when the bot has ended. In what
        prepares the bot, it ends `check` too. A second call changes
        nothing.

        Raises:
            errors.NotConnectedError: The bot has not started.
        """
        self._lifetime.stop()

    def spawn[T](
        self,
        work: Coroutine[Any, Any, T],
        *,
        name: str | None = None,
        after: datetime.timedelta | float | None = None,
    ) -> asyncio.Task[T]:
        """Runs a job in the background, until the bot ends.

        Its error goes to the log, and stops nothing else. At the end,
        after the handlers, it is cancelled and gets some seconds to
        clean up. A plugin has its own `Scope.spawn`, which ends
        together with the plugin.

        Example:
            app.spawn(remind(user, "Tea!"), after=300)

        Args:
            work: What an `async def` returns, such as `watch()`.
            name: What the log calls it. Without one, the function gives
                its own name.
            after: How long to wait before it starts, in seconds or as a
                `datetime.timedelta`. It waits in memory, so a restart
                of the bot forgets the job.

        Returns:
            The task. You need it only to cancel the job early.

        Raises:
            errors.NotConnectedError: The bot does not run, or this is
                another thread.
            ValueError: This is no coroutine, or `after` is no time.
        """
        return self._running_jobs.spawn(work, name=name, after=after)

    @overload
    def join_call(
        self,
        guild_id: int,
        channel_id: int,
        /,
        *,
        seconds: float | None = 60,
        self_mute: bool = False,
        self_deaf: bool = False,
        follow: bool = False,
    ) -> contextlib.AbstractAsyncContextManager["voice.VoiceClient"]: ...

    @overload
    def join_call(
        self,
        channel: models.Channel,
        /,
        *,
        seconds: float | None = 60,
        self_mute: bool = False,
        self_deaf: bool = False,
        follow: bool = False,
    ) -> contextlib.AbstractAsyncContextManager["voice.VoiceClient"]: ...

    def join_call(
        self,
        place: models.Channel | int,
        channel_id: int | None = None,
        /,
        *,
        seconds: float | None = 60,
        self_mute: bool = False,
        self_deaf: bool = False,
        follow: bool = False,
    ) -> contextlib.AbstractAsyncContextManager["voice.VoiceClient"]:
        """Joins a voice channel for the time of an `async with`.

        It needs the extra `voice`. This is `voice.join` with the parts
        of this bot. Read there what happens when somebody moves the bot
        or throws it out.

        When the bot stops, it cancels the code in this `async with`.
        Otherwise, the end would have to wait for the whole song.

        Example:
            async with app.join_call(guild_id, channel_id) as call:
                await call.play(audio.open_file("song.mp3"))

        Args:
            place: The ID of the server, and behind it the ID of the
                voice channel. Or only a channel, such as the value of
                an option.
            channel_id: The voice channel, after the ID of the server.
            seconds: How long to wait for the first person. `None` means
                forever.
            self_mute: Whether the bot shows that it does not speak.
            self_deaf: Whether the bot shows that it does not listen.
            follow: Whether the call goes on when somebody moves the
                bot. Without it, a move ends the call.

        Returns:
            What `async with` opens. It gives you the call.

        Raises:
            errors.AlreadyUsedError: The bot is in a call of this server
                already, or on its way.
            errors.NotConnectedError: The bot has not connected yet, or
                it is about to stop.
            errors.VoiceClosedError: Discord did not let the bot in,
                nobody came, or the call ended.
            ValueError: This is no voice channel, or the bot has no
                intent `GUILD_VOICE_STATES`.
        """
        return self._voice_calls.join(
            place,
            channel_id,
            seconds=seconds,
            self_mute=self_mute,
            self_deaf=self_deaf,
            follow=follow,
        )
