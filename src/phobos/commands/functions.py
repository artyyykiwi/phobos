"""Commands that are made of functions."""

from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import Any, Concatenate, Self, TypedDict, Unpack, cast, override

import msgspec

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import options as options_lib
from phobos import shared as shared_lib
from phobos import signatures
from phobos.commands import base
from phobos.commands import classes

type CommandFunction = Callable[
    Concatenate[interactions.Context, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context, options and shared values."""

type ErrorFunction = Callable[
    Concatenate[interactions.Context, Exception, ...],
    Coroutine[Any, Any, object],
]
"""An `async def` that takes the context, an error and shared values."""

type SuggestFunction = Callable[
    Concatenate[str, str, ...], Coroutine[Any, Any, classes.Suggestions]
]
"""An `async def` that takes an option's name, and what is written."""


class BaseSettings(TypedDict, total=False):
    """What every decorator for a command can set."""

    ephemeral: bool
    """Whether only the person who asked sees the answers."""

    checks: Sequence[hooks_lib.Check]
    """They run in this order, right before the command."""

    hooks: Sequence[hooks_lib.Hook]
    """They run around the checks and the command, the first outside."""


class CommandSettings(BaseSettings, total=False):
    """What `command` can set."""

    options: Mapping[str, options_lib.Option[Any]]
    """The options of a function without annotations."""

    aliases: Sequence[str]
    """More names, but only in chat."""

    slash: bool
    """Whether `/name` works."""

    chat: bool
    """Whether `!name` works, if the bot has a prefix."""


class FunctionBased(base.RunnableCommand):
    """What all commands made of functions share."""

    def __init__(
        self, name: str, function_name: str, settings: BaseSettings
    ) -> None:
        """Keeps the settings.

        Args:
            name: What people write or click.
            function_name: What programmers call it.
            settings: What the decorator got.
        """
        self.name = name
        self.ephemeral = settings.get("ephemeral", False)
        self.checks = settings.get("checks", ())
        self.hooks = settings.get("hooks", ())
        self._function_name = function_name
        self._error_handler: signatures.SharedFunction | None = None
        self._values = shared_lib.Values()

    @override
    def describe(self) -> str:
        return self._function_name

    def handles_errors[F: ErrorFunction](self, function: F) -> F:
        """Marks the function that gets the errors of this command.

        It gets no refused checks. If it raises the error again, the
        handler of the bot takes over.

        Args:
            function: An `async def`. After the context and the error,
                it can ask for shared values.

        Raises:
            errors.SignatureError: Phobos could not call the function.
        """
        self._error_handler = signatures.SharedFunction(
            function, given=(interactions.Context, Exception)
        )
        return function

    @override
    async def on_error(
        self, context: interactions.Context, error: Exception
    ) -> None:
        if self._error_handler is None:
            raise error
        await self._error_handler.call(self._values, context, error)

    @override
    def list_missing(self, path: str, values: shared_lib.Values) -> list[str]:
        sentences = [
            sentence
            for needs in self.list_needs()
            for sentence in values.list_missing(path, needs)
        ]
        return super().list_missing(path, values) + sentences

    def list_needs(self) -> list[Mapping[str, type]]:
        """Returns the shared values that each function asks for."""
        handler = self._error_handler
        return [] if handler is None else [handler.needs]

    @override
    def prepare(self, values: shared_lib.Values) -> Self:
        use = super().prepare(values)
        use._values = values
        return use


class FunctionCommand(FunctionBased, classes.Command):
    """A command made of a function. `commands.command` makes one."""

    def __init__(
        self,
        function: CommandFunction,
        name: str | None = None,
        description: str | None = None,
        **settings: Unpack[CommandSettings],
    ) -> None:
        """Reads the function.

        Args:
            function: An `async def`. Its first parameter is the
                context.
            name: What people write. Without it, the function's name.
            description: What people read beside the name. Without it,
                the first line of the docstring.
            **settings: See `CommandSettings`.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or the listed options do not fit it.
        """
        signature = signatures.read(function, options=settings.get("options"))
        own_name = signature.name.rpartition(".")[2]
        super().__init__(
            own_name if name is None else name, signature.name, settings
        )
        self.description = (
            signature.summary if description is None else description
        )
        self.options = signature.options
        self.aliases = settings.get("aliases", ())
        self.slash = settings.get("slash", True)
        self.chat = settings.get("chat", True)
        self._function = function
        self._needs = signature.shared
        self._suggester: signatures.SharedFunction | None = None
        self._entered: Mapping[str, Any] = {}

    @override
    async def run(self, context: interactions.Context) -> None:
        async with self._values.open(self._needs) as opened:
            await self._function(context, **self._collect(), **opened)

    def suggests[F: SuggestFunction](self, function: F) -> F:
        """Marks the function that suggests values while someone types.

        Args:
            function: An `async def`. It gets the name of the option and
                what the person wrote. After them, it can ask for shared
                values.

        Raises:
            errors.CommandError: No option has `autocomplete=True`.
            errors.SignatureError: Phobos could not call the function.
        """
        if not self.list_autocomplete():
            raise errors.CommandError(
                f"{self.describe()} has nothing to suggest values for. Give "
                "one of its options autocomplete=True."
            )
        self._suggester = signatures.SharedFunction(function, given=(str, str))
        return function

    @override
    async def suggest(self, option: str, text: str) -> classes.Suggestions:
        if self._suggester is None:
            return ()
        found = await self._suggester.call(self._values, option, text)
        return cast("classes.Suggestions", found)

    @property
    @override
    def can_suggest(self) -> bool:
        return self._suggester is not None

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        suggester = self._suggester
        needs = [] if suggester is None else [suggester.needs]
        return [self._needs, *needs, *super().list_needs()]

    @override
    def fill_in(self, values: Mapping[str, Any]) -> None:
        # An option can have any name, also one that a command uses for
        # itself. So the values do not become attributes here.
        self._entered = values

    def _collect(self) -> dict[str, Any]:
        """Returns a value for each option of the function."""
        given = {
            name: self._entered.get(name, option.default)
            for name, option in self.options.items()
        }
        for name, value in given.items():
            if value is msgspec.UNSET:
                raise errors.NoValueError(
                    f"{self.describe()} needs a value for {name!r}."
                )
        return given


def command(
    name: str | None = None,
    description: str | None = None,
    **settings: Unpack[CommandSettings],
) -> Callable[[CommandFunction], FunctionCommand]:
    """Makes a command of the function below it.

    This does not add it anywhere. The `command` of a bot, a plugin or a
    group does that too.

    Args:
        name: What people write. Without it, the function's name.
        description: What people read beside the name. Without it, the
            first line of the docstring.
        **settings: See `CommandSettings`.

    Raises:
        errors.CommandError: The brackets after `command` are missing.
        errors.SignatureError: Phobos could not call the function, or
            the listed options do not fit it.
    """
    if callable(name):
        raise errors.CommandError(
            "command needs brackets. Write @...command() above the function."
        )

    def make(function: CommandFunction) -> FunctionCommand:
        return FunctionCommand(function, name, description, **settings)

    return make
