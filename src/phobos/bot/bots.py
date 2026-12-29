"""The whole bot."""

from collections.abc import Callable, Sequence
import contextlib
import functools
from typing import TYPE_CHECKING, override

import msgspec

from phobos import cache as cache_lib
from phobos import chat
from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import events
from phobos import gateway as gateway_lib
from phobos import hooks as hooks_lib
from phobos import intents as intents_lib
from phobos import interactions
from phobos import listeners
from phobos import models
from phobos import plugins as plugins_lib
from phobos import restful
from phobos import sharding
from phobos import shared as shared_lib
from phobos import tasks
from phobos.bot import accounts
from phobos.bot import calls
from phobos.bot import checking
from phobos.bot import contents
from phobos.bot import jobs
from phobos.bot import lifetimes
from phobos.bot import limits
from phobos.bot import mistakes
from phobos.bot import people
from phobos.bot import programs
from phobos.bot import starting
from phobos.bot import timers
from phobos.bot import uploading

if TYPE_CHECKING:
    pass


class Bot(plugins_lib.FeatureHolder, programs.Program):
    """Puts all parts together, so that you write only your features.

    It has the same decorators as a plugin: `listen`, `command`,
    `button`, `every` and more. Each part of it works alone too.

    Every function can ask for the bot with `shared.Shared[bot.Bot]`,
    for its REST client with `shared.Shared[restful.RESTClient]`, and
    for its cache with `shared.Shared[cache.Cache]`.

    Example:
        app = bot.Bot()

        @app.command(description="Check that the bot is awake")
        async def ping(context: bot.Context) -> None:
            await context.respond("Pong!")

        app.run()
    """

    def __init__(
        self,
        token: str | models.Secret | msgspec.UnsetType = msgspec.UNSET,
        *,
        intents: intents_lib.Intents | None = None,
        presence: gateway_lib.Presence | None = None,
        cache: cache_lib.Cache | None = None,
        prefix: chat.Prefix | None = None,
        checks: Sequence[hooks_lib.Check] = (),
        hooks: Sequence[hooks_lib.Hook] = (),
        gateway_client: lifetimes.Gateway | None = None,
        rest_client: restful.RESTClient | None = None,
        upload_commands: bool = True,
        logs: int | str | None = "INFO",
        banner: bool = True,
    ) -> None:
        """Puts the parts together. Nothing connects yet.

        Args:
            token: The token of the bot. Without it, the bot reads the
                environment variable `DISCORD_TOKEN`. Never write a
                token into a file that others can read.
            intents: Which events Discord should send. Without it, all
                that need no permission: `intents.UNPRIVILEGED`.
            presence: What people see of the bot, such as
                `gateway.playing("chess")`. Change it later with
                `app.gateway.update_presence`.
            cache: What the bot remembers, such as
                `cache.Cache(messages=1000)`. It hears every event
                before your handlers. If it keeps members, the bot asks
                for everybody in each server. Without it, the bot
                remembers nothing.
            prefix: What people write before a command in chat, such as
                `!`. With `()`, they have to mention the bot. Without
                it, commands do not work in chat at all.
            checks: They run before the checks of every command, button
                and form.
            hooks: They run around the hooks of every command, button
                and form.
            gateway_client: One of your own, such as a `ShardedGateway`.
                If it has no `rest`, it gets the one of the bot.
            rest_client: One of your own. The bot opens and closes both
                clients, so do not open them yourself.
            upload_commands: Whether Discord gets the commands after
                each change. If not, call `upload_commands` yourself.
            logs: What `run` shows in the log, such as `DEBUG`. With
                `None`, it sets up no log. If the program has done that
                itself, this changes nothing.
            banner: Whether `run` shows the banner. It does that only in
                a terminal.

        Raises:
            errors.CommandError: A check or a hook could not work, or
                it stands in the class of the bot.
            ValueError: The token is missing, `cache` is none, or
                `gateway_client` has other intents or needs the presence
                itself.
        """
        # First hidden, then checked: some tools print the variables of
        # a function that failed.
        if token is not msgspec.UNSET and not isinstance(token, models.Secret):
            token = models.Secret(token)
        mistakes.check_class(type(self))
        # Only what is left out. A wrong variable, which is None, must
        # not start another bot.
        if token is msgspec.UNSET:
            token = mistakes.read_token()
        token = models.Secret.from_token(token)
        if gateway_client is None:
            if intents is None:
                intents = intents_lib.UNPRIVILEGED
            gateway_client = gateway_lib.GatewayClient(
                token, intents=intents, presence=presence
            )
        elif intents is not None and intents != gateway_client.intents:
            raise ValueError(
                "The bot and its gateway_client have different intents. "
                "Leave out the `intents` of the bot."
            )
        elif presence is not None:
            raise ValueError(
                "A gateway_client of your own has its own presence. Write "
                f"{type(gateway_client).__name__}(..., presence=...), and "
                "leave out the `presence` of the bot."
            )
        if rest_client is None:
            rest_client = restful.RESTClient(token)

        self.gateway = gateway_client
        """What brings the events. It can also join voice channels."""

        self.rest = rest_client
        """Everything that the bot can ask of Discord."""

        if gateway_client.rest is None:
            gateway_client.rest = rest_client

        values = shared_lib.Values()
        settings: hooks_lib.RegistrySettings = {
            "shared": values,
            "checks": checks,
            "hooks": hooks,
            "supervisor": interactions.Supervisor(),
        }
        self._share_the_first(values)
        self.dispatcher = listeners.Dispatcher(shared=values)
        """Gives each event to its handlers."""

        # `_cache` may be the one that an older subclass adds itself.
        self._given_cache = cache
        self._hear_given_cache(values)

        self.commands = commands_lib.CommandRegistry(self.rest, **settings)
        """Every command, also those of the plugins."""

        self.components = components_lib.ComponentRegistry(
            self.rest, **settings
        )
        """Every button, menu and form, also those of the plugins."""

        self.plugins = plugins_lib.PluginManager(
            self,
            dispatcher=self.dispatcher,
            commands=self.commands,
            components=self.components,
            on_change=self._look_at_all,
            hold_timers=True,
        )
        """Loads, reloads and unloads plugins."""

        self._timers = timers.Timers(values)
        # Without a type checker, somebody may write a number.
        intents = intents_lib.Intents(gateway_client.intents)
        connections = _count_connections(gateway_client)
        self._account = accounts.Account(connections=connections)
        self._uploader = uploading.CommandUploader(self.commands, self.rest)
        check = checking.StartCheck(
            dispatcher=self.dispatcher,
            commands=self.commands,
            components=self.components,
            timers=self._timers,
            plugins=self.plugins,
            intents=intents,
            has_prefix=bool(prefix),
            cache=cache,
        )
        voices = calls.Calls(
            gateway=gateway_client,
            intents=intents,
            dispatcher=self.dispatcher,
            account=self._account,
            plugins=self.plugins,
        )
        running = jobs.Jobs()
        watch = contents.ContentWatch(self.dispatcher, intents=intents)
        programs.Program.__init__(
            self,
            lifetime=lifetimes.Lifetime(
                rest=self.rest,
                gateway=gateway_client,
                dispatcher=self.dispatcher,
                plugins=self.plugins,
                timers=self._timers,
                jobs=running,
                calls=voices,
                uploader=self._uploader if upload_commands else None,
                check=check,
                limit=limits.SessionLimit(self.rest, connections=connections),
                arrivals=starting.Arrivals(
                    self.dispatcher,
                    connections=connections,
                    hears_servers=intents_lib.Intents.GUILDS in intents,
                ),
                loader=people.MemberLoader(
                    _find_lines(gateway_client), cache, running
                ),
                contents=watch,
            ),
            jobs=running,
            calls=voices,
            check=check,
            logs=logs,
            has_banner=banner,
        )
        self._add_own_listeners(prefix)
        watch.leave_out(self.dispatcher.handlers)

    @property
    def me(self) -> models.User:
        """The bot's own user, as in `app.me in event.mentions`.

        Raises:
            errors.NotConnectedError: Discord sends it only after the
                bot has connected.
        """
        return self._account.user

    # No property, because that would refuse a value. A bot from before
    # `cache=` may have a `self.cache = ...` of its own.
    @functools.cached_property
    def cache(self) -> cache_lib.Cache:
        """What the bot remembers, from `bot.Bot(cache=...)`.

        Raises:
            errors.NotCachedError: The bot has none.
        """
        if self._given_cache is None:
            raise errors.NotCachedError(
                "This bot has no cache. Write bot.Bot(cache=cache.Cache())."
            )
        return self._given_cache

    async def wait_for[E: events.Event](
        self,
        event_type: type[E],
        check: Callable[[E], bool] | None = None,
        *,
        seconds: float,
        **fields: object,
    ) -> E:
        """Waits for one event.

        It waits in memory, so a restart ends it. For a click, a button
        with a state is better.

        Example:
            answer = await app.wait_for(
                events.MessageCreate,
                seconds=30,
                author=context.user,
                channel_id=context.channel_id,
            )

        Args:
            event_type: The event, or a group such as `MessageEvent`.
            check: Says whether an event is the right one.
            seconds: How long to wait.
            **fields: What the event must have, by the names of its
                fields. See `models.find`.

        Raises:
            TimeoutError: The event did not come in time.
            ValueError: The event has no such field, the check could not
                work, or the bot lacks the intent for this event.
        """
        self._check.check_waiting("wait_for", event_type)
        return await self.dispatcher.wait_for(
            event_type, check, seconds=seconds, **fields
        )

    def stream[E: events.Event](
        self,
        event_type: type[E],
        check: Callable[[E], bool] | None = None,
        **fields: object,
    ) -> contextlib.AbstractContextManager[listeners.Stream[E]]:
        """Collects events for an `async for`, until the block ends.

        Example:
            with app.stream(
                events.MessageCreate, channel_id=context.channel_id
            ) as messages:
                async for event in messages: ...

        Args:
            event_type: The event, or a group such as `MessageEvent`.
            check: Says whether an event is a right one.
            **fields: What each event must have, by the names of its
                fields. See `models.find`.

        Raises:
            ValueError: The event has no such field, the check could not
                work, or the bot lacks the intent for this event.
        """
        self._check.check_waiting("stream", event_type)
        return self.dispatcher.stream(event_type, check, **fields)

    async def upload_commands(self) -> None:
        """Tells Discord which commands the bot has.

        The bot does this itself after it has connected, and after
        plugins or `add` have changed something. Call this if you have
        turned that off, if you want to remove the commands of an older
        program, after an upload has failed, or after you have changed a
        group that the bot had already.

        Raises:
            errors.CommandError: Discord would refuse the commands.
            errors.HTTPError: Discord refused them.
            errors.NotConnectedError: The bot has not connected yet.
        """
        await self._uploader.upload()

    def share[T](self, kind: type[T], value: T) -> None:
        """Gives a value to every function that asks for its type.

        The bot has shared itself and its REST client already. A value
        of yours for one of them wins.

        Args:
            kind: The type that people write behind the parameter.
            value: The value for all of them.
        """
        self.commands.shared.put(kind, value)

    def handles_errors[F: hooks_lib.ErrorFunction](self, function: F) -> F:
        """Marks the function that gets the errors of all commands.

        It gets those of buttons, menus and forms too, if nobody else
        has handled them. Without it, they go to the log, as errors in
        handlers of events and in timers always do.

        Args:
            function: An `async def`. After the context and the error,
                it can ask for shared values.

        Raises:
            errors.SignatureError: Phobos could not call the function.
        """
        return self.commands.handles_errors(function)

    @override
    def add_listener(self, listener: listeners.Listener) -> Callable[[], None]:
        if listener is self._given_cache is not None:
            return lambda: None  # It has heard everything from the start.
        if isinstance(listener, cache_lib.Cache):
            self._check.add_cache(listener)
        return super().add_listener(listener)

    @override
    def subscribe[E: events.Event](
        self, event_type: type[E], function: listeners.HandlerFunction[E]
    ) -> Callable[[], None]:
        remove = self.dispatcher.subscribe(event_type, function)
        self._check.look()
        return remove

    @override
    def add(self, command: commands_lib.AnyCommand) -> Callable[[], None]:
        remove = self.commands.add(command)
        self._look_at_all()

        def remove_and_look() -> None:
            remove()
            self._look_at_all()

        return remove_and_look

    @override
    def add_component(
        self, component: components_lib.Component
    ) -> Callable[[], None]:
        remove = self.components.add(component)
        self._check.look()
        return remove

    @override
    def add_timer(self, timer: tasks.Timer) -> Callable[[], None]:
        remove = self._timers.add(timer)
        self._check.look()
        return remove

    def _share_the_first(self, values: shared_lib.Values) -> None:
        """Lets every function ask for the bot and its REST client.

        What somebody shares later takes the place of these.
        """
        values.put(Bot, self)
        values.put(type(self), self)
        values.put(restful.RESTClient, self.rest)
        values.put(type(self.rest), self.rest)

    def _hear_given_cache(self, values: shared_lib.Values) -> None:
        """Lets the cache hear all events first, and shares it.

        Raises:
            ValueError: It is no cache.
        """
        if self._given_cache is None:
            values.explain(
                cache_lib.Cache,
                "the bot has no cache. Write bot.Bot(cache=cache.Cache(...)).",
            )
            return
        mistakes.check_cache(self._given_cache)
        values.put(cache_lib.Cache, self._given_cache)
        values.put(type(self._given_cache), self._given_cache)
        # The dispatcher is new, so nobody else can be in it.
        self.dispatcher.add_listener(self._given_cache)

    def _add_own_listeners(self, prefix: chat.Prefix | None) -> None:
        """Lets the parts of the bot hear what they need."""
        self.dispatcher.add_listener(self._account)
        self.dispatcher.add_listener(self._uploader)
        for handle in (self.commands.handle, self.components.handle):
            self.dispatcher.subscribe(events.InteractionCreate, handle)
        if prefix is not None:
            self.dispatcher.add_listener(
                chat.ChatReader(self.commands, self.rest, prefix=prefix)
            )

    def _look_at_all(self) -> None:
        """Looks for news after commands or plugins have changed."""
        self._uploader.look()
        self._check.look()


def _count_connections(gateway_client: object) -> int:
    """Returns how many times the bot connects to Discord."""
    if isinstance(gateway_client, sharding.ShardedGateway):
        return len(gateway_client.numbers)
    return 1


def _find_lines(
    gateway_client: lifetimes.Gateway,
) -> Callable[[int], people.Line]:
    """Returns what knows the connection of each server."""
    if isinstance(gateway_client, sharding.ShardedGateway):
        return gateway_client.find_shard
    return lambda _: gateway_client
