"""Commands that are made of functions."""

from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import Any, Concatenate, Unpack, cast, overload, override

import msgspec

from phobos import callables
from phobos import errors
from phobos import interactions
from phobos import options as options_lib
from phobos import signatures
from phobos.commands import base
from phobos.commands import classes
from phobos.commands import rules

type CommandFunction = Callable[
    Concatenate[interactions.Context, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context, options and shared values."""

type SuggestFunction = Callable[
    Concatenate[str, str, ...], Coroutine[Any, Any, classes.Suggestions]
]
"""An `async def` that takes an option's name, and what is written."""

type SuggestForFunction = Callable[
    Concatenate[interactions.Context, str, ...],
    Coroutine[Any, Any, classes.Suggestions],
]
"""An `async def` that takes the context, and what is written."""


class CommandSettings(base.AnyCommandSettings, total=False):
    """What `command` can set."""

    options: Mapping[str, options_lib.Option[Any]]
    """The options of a function without annotations."""

    aliases: Sequence[str]
    """More names, but only in chat."""

    slash: bool
    """Whether `/name` works."""

    chat: bool
    """Whether `!name` works, if the bot has a prefix."""


class FunctionCommand(base.FunctionBased, classes.Command):
    """A command made of a function. `commands.command` makes one."""

    known_settings = CommandSettings.__optional_keys__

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
        super().__init__(signature.name, settings)
        self.name = own_name if name is None else name
        self.description = (
            signature.summary if description is None else description
        )
        self.options = signature.options
        self.aliases = settings.get("aliases", ())
        self.slash = settings.get("slash", True)
        self.chat = settings.get("chat", True)
        self._function = function
        self._shared = signature.shared
        self._suggester: signatures.SharedFunction | None = None
        self._suggesters: dict[str, signatures.SharedFunction] = {}
        """The functions that suggest values for one option."""

        self._entered: Mapping[str, Any] = {}

    @override
    async def run(self, context: interactions.Context) -> None:
        async with self._values.open(self._shared) as opened:
            await self._function(context, **self._collect(), **opened)

    @overload
    def suggests[F: SuggestFunction](self, function: F) -> F: ...
    @overload
    def suggests[F: SuggestForFunction](
        self, function: str, /
    ) -> Callable[[F], F]: ...
    def suggests[F: SuggestFunction | SuggestForFunction](
        self, function: F | str
    ) -> F | Callable[[F], F]:
        """Marks the function that suggests values while someone types.

        With the name of an option in brackets, the function gets the
        context and what the person wrote. This also turns the
        suggestions on, so the option needs no `autocomplete=True`. The
        context cannot send anything yet.

        Example:
            @play.suggests("song")
            async def find(context, text: str) -> list[str]:
                return [song for song in SONGS if text in song]

        Without brackets, one function serves every option with
        `autocomplete=True`. It gets the name of the option and what the
        person wrote.

        Args:
            function: An `async def`, or the name of an option. After
                the two values, the function can ask for shared values.

        Raises:
            errors.CommandError: There is no such option, or it cannot
                have suggestions.
            errors.SignatureError: Phobos could not call the function.
        """
        if isinstance(function, str):
            return self._suggest_for_one(function)
        others = [
            name
            for name in self.list_autocomplete()
            if name not in self._suggesters
        ]
        if not others:
            raise errors.CommandError(
                f"{self.describe()} has nothing to suggest values for. Write "
                "the name of the option into the brackets, such as "
                f'@{self.name}.suggests("song"), or give one of its options '
                "autocomplete=True."
            )
        if signatures.takes_text_first(function) is False:
            raise errors.SignatureError(
                f"{callables.get_name(function)}: its first parameter is the "
                "name of the option. To get the context instead, write the "
                f"name into the brackets, such as @{self.name}.suggests("
                f'"{others[0]}").'
            )
        self._suggester = signatures.SharedFunction(function, given=(str, str))
        return function

    def _suggest_for_one[F: SuggestFunction | SuggestForFunction](
        self, name: str
    ) -> Callable[[F], F]:
        """Turns the suggestions of one option on."""
        option = self.options.get(name)
        if option is None:
            known = errors.did_you_mean(name, self.options)
            raise errors.CommandError(
                f"{self.describe()} has no option {name!r}.{known}"
            )
        if name in self._suggesters:
            raise errors.CommandError(
                f"{self.describe()}: two functions suggest values for "
                f"{name!r}. Remove one of them."
            )
        suggesting = classes.allow_suggestions(self.describe(), name, option)

        def mark(function: F) -> F:
            if signatures.takes_text_first(function):
                raise errors.SignatureError(
                    f"{callables.get_name(function)}: its first parameter is "
                    "the context, and not the name of the option. Write "
                    "context before the text."
                )
            self._suggesters[name] = signatures.SharedFunction(
                function, given=(interactions.Context, str)
            )
            self.options = {**self.options, name: suggesting}
            return function

        return mark

    @override
    async def suggest(self, option: str, text: str) -> classes.Suggestions:
        if self._suggester is None:
            return ()
        found = await self._suggester.call(self._values, option, text)
        return cast("classes.Suggestions", found)

    @override
    async def suggest_for(
        self, context: interactions.Context, option: str, text: str
    ) -> classes.Suggestions:
        suggester = self._suggesters.get(option)
        if suggester is None:
            return await self.suggest(option, text)
        found = await suggester.call(self._values, context, text)
        return cast("classes.Suggestions", found)

    @property
    @override
    def can_suggest(self) -> bool:
        return self._suggester is not None or bool(self._suggesters)

    @override
    def can_suggest_for(self, option: str) -> bool:
        return self._suggester is not None or option in self._suggesters

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        suggesters = [*self._suggesters.values()]
        if self._suggester is not None:
            suggesters.append(self._suggester)
        needs = [suggester.needs for suggester in suggesters]
        return [self._shared, *needs, *super().list_needs()]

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
    rules.check_brackets("command", name)

    def make(function: CommandFunction) -> FunctionCommand:
        return FunctionCommand(function, name, description, **settings)

    return make
