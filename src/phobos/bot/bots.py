"""The whole bot."""

import asyncio
from collections.abc import Callable, Sequence
import functools
from typing import override

from phobos import chat
from phobos import commands as commands_lib
from phobos import components as components_lib
from phobos import errors
from phobos import events
from phobos import gateway
from phobos import hooks as hooks_lib
from phobos import intents as intents_lib
from phobos import interactions
from phobos import listeners
from phobos import logs as logs_lib
from phobos import models
from phobos import plugins as plugins_lib
from phobos import restful
from phobos import sharding
from phobos import shared as shared_lib
from phobos import tasks
from phobos.bot import accounts
from phobos.bot import banners
from phobos.bot import checking
from phobos.bot import lifetimes
from phobos.bot import signals
from phobos.bot import timers
from phobos.bot import uploading


class Bot(plugins_lib.FeatureHolder):
    """Puts all parts together, so that you write only your features.

    It has the same decorators as a plugin: `listen`, `command`,
    `button`, `every` and more. Each part of it works alone too.

    Example:
        app = bot.Bot(os.environ["DISCORD_TOKEN"])

        @app.command(description="Check that the bot is awake")
        async def ping(context: interactions.Context) -> None:
            await context.respond("Pong!")

        app.run()
    """

    def __init__(
        self,
        token: str | models.Secret,
        *,
        intents: intents_lib.Intents | None = None,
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
            token: The token of the bot. Never write it into a file that
                others can read.
            intents: Which events Discord should send. Without it, all
                that need no permission: `intents.UNPRIVILEGED`.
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
            ValueError: The token is missing, or `gateway_client` has
                other intents.
        """
        # First hidden, then checked: some tools print the variables of
        # a function that failed.
        token = models.Secret(token) if isinstance(token, str) else token
        _check_class(type(self))
        token = models.Secret.from_token(token)
        if gateway_client is None:
            if intents is None:
                intents = intents_lib.UNPRIVILEGED
            gateway_client = gateway.GatewayClient(token, intents=intents)
        elif intents is not None and intents != gateway_client.intents:
            raise ValueError(
                "The bot and its gateway_client have different intents. "
                "Leave out the `intents` of the bot."
            )
        if rest_client is None:
            rest_client = restful.RESTClient(token)

        self.gateway = gateway_client
        """What brings the events. It can also join voice channels."""

        self.rest = rest_client
        """Everything that the bot can ask of Discord."""

        if gateway_client.rest is None:
            gateway_client.rest = rest_client

        settings: hooks_lib.RegistrySettings = {
            "shared": shared_lib.Values(),
            "checks": checks,
            "hooks": hooks,
            "supervisor": interactions.Supervisor(),
        }
        self.dispatcher = listeners.Dispatcher(shared=settings["shared"])
        """Gives each event to its handlers."""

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
        )
        """Loads, reloads and unloads plugins."""

        self._logs = logs
        self._has_banner = banner
        self._timers = timers.Timers()
        self._account = accounts.Account(
            connections=len(gateway_client.numbers)
            if isinstance(gateway_client, sharding.ShardedGateway)
            else 1
        )
        self._uploader = uploading.CommandUploader(self.commands, self.rest)
        self._check = checking.StartCheck(
            dispatcher=self.dispatcher,
            commands=self.commands,
            components=self.components,
            # Without a type checker, somebody may write a number.
            intents=intents_lib.Intents(gateway_client.intents),
            has_prefix=bool(prefix),
        )
        self._lifetime = lifetimes.Lifetime(
            rest=self.rest,
            gateway=gateway_client,
            dispatcher=self.dispatcher,
            plugins=self.plugins,
            timers=self._timers,
            uploader=self._uploader if upload_commands else None,
            check=self._check,
        )
        self.dispatcher.add_listener(self._account)
        self.dispatcher.add_listener(self._uploader)
        for handle in (self.commands.handle, self.components.handle):
            self.dispatcher.subscribe(events.InteractionCreate, handle)
        if prefix is not None:
            self.dispatcher.add_listener(
                chat.ChatReader(self.commands, self.rest, prefix=prefix)
            )

    @property
    def me(self) -> models.User:
        """The bot's own user, as in `app.me in event.mentions`.

        Raises:
            errors.NotConnectedError: Discord sends it only after the
                bot has connected.
        """
        return self._account.user

    def run(self, prepare: lifetimes.PrepareFunction | None = None) -> None:
        """Runs the bot until somebody stops it. It is the last line.

        It also shows the log and a banner in the terminal. See `logs`
        and `banner` in `Bot`.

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
        if _is_in_loop():
            raise errors.StartError(
                [
                    "app.run() starts an event loop, but one runs already. "
                    "Write `await app.start()` instead."
                ]
            )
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

        To stop it, cancel the task. It then ends as calmly as after
        Ctrl+C in `run`. Only `run` listens to SIGTERM, which Docker and
        systemd send. Every start needs a new `Bot`.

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
        await self._lifetime.run(prepare)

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
        self._check.look()
        return self._timers.add(timer)

    def _look_at_all(self) -> None:
        """Looks for news after commands or plugins have changed."""
        self._uploader.look()
        self._check.look()


def _is_in_loop() -> bool:
    """Whether this code already runs inside `asyncio`."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _check_class(kind: type[Bot]) -> None:
    """Refuses settings in a class, because `Bot` would ignore them.

    A plugin and a group read them there. So a bot that should be only
    for its owner would be open for everybody.

    Raises:
        errors.CommandError: There is one.
    """
    for setting in ("checks", "hooks"):
        if hasattr(kind, setting):
            raise errors.CommandError(
                f"{kind.__name__}: a bot does not read {setting} from its "
                f"class. Pass them on with super().__init__(token, {setting}="
                "[...])."
            )
    if hasattr(kind, "ephemeral"):
        raise errors.CommandError(
            f"{kind.__name__}: a bot has no ephemeral, so it would change "
            "nothing. Write it into each command."
        )
