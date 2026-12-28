"""What commands, buttons, menus and forms have in common."""

import abc
from collections.abc import Callable, Coroutine, Mapping, Sequence
import copy
from typing import Any, ClassVar, Concatenate, Self, TypedDict, override

from phobos import interactions
from phobos import permissions
from phobos import shared as shared_lib
from phobos import signatures
from phobos.hooks import around
from phobos.hooks import checks as checks_lib
from phobos.hooks import rules

type ErrorFunction = Callable[
    Concatenate[interactions.Context, Exception, ...],
    Coroutine[Any, Any, object],
]
"""An `async def` that takes the context, an error and shared values."""


class BaseSettings(TypedDict, total=False):
    """What every decorator can set."""

    ephemeral: bool
    """Whether only the person who asked sees the answers."""

    needs: permissions.Permissions
    """What people must be allowed to do in the channel.

    Such as `Permissions.BAN_MEMBERS`, or several joined with `|`. All
    others are refused before the first of the `checks` runs, and so is
    everybody in a direct message.

    Discord also hides a command from them, and shows it only in
    servers. The owner of a server can change what Discord hides, but
    never the check. For a command inside a group, there is only the
    check, because Discord hides a group as a whole.
    """

    checks: Sequence[checks_lib.Check]
    """They run in this order, right before the work."""

    hooks: Sequence[around.Hook]
    """They run around the checks and the work, the first outside."""


class Named(abc.ABC):
    """Something with a name, and with checks and hooks around it."""

    name: str

    needs: permissions.Permissions | None = None
    """What people must be allowed to do. See `BaseSettings`."""

    checks: Sequence[checks_lib.Check] = ()
    """They run in this order, right before the work."""

    hooks: Sequence[around.Hook] = ()
    """They run around the checks and the work, the first outside."""

    setting_advice: ClassVar[Mapping[str, str]] = {}
    """What to do instead of a setting that does not exist."""

    def describe(self) -> str:
        """Returns the class or the function, for error messages."""
        return type(self).__name__

    def validate(self) -> None:
        """Looks for mistakes. Phobos calls this when you add it.

        Raises:
            errors.CommandError: A check or a hook could not work.
        """
        rules.check_spelling(self.describe(), self)
        if self.needs is not None:
            rules.check_needs(self.describe(), self.needs)
        rules.check_surroundings(self.describe(), self.checks, self.hooks)
        rules.check_unread(self.describe(), self)

    def list_guards(self) -> tuple[checks_lib.Check, ...]:
        """Returns the checks for settings such as `needs`.

        They run before the checks of the bot, and before all others. So
        nobody else can use up a cooldown.
        """
        return () if self.needs is None else (checks_lib.Needs(self.needs),)

    def list_missing(self, path: str, values: shared_lib.Values) -> list[str]:
        """Returns one sentence for each thing that is not there yet.

        Args:
            path: What people call it, such as `/music play`.
            values: What is shared.
        """
        del path, values
        return []


class Usable(Named):
    """Something that does work for a person, such as a command.

    One object serves everybody, but each use runs on its own copy. So
    its methods can write to `self`, and nobody else sees it. What
    should last belongs into an object that `__init__` makes, such as a
    `dict`.
    """

    ephemeral: bool = False
    """Whether only the person who asked sees the answers."""

    async def on_error(
        self, context: interactions.Context, error: Exception
    ) -> None:
        """Gets every error of this work, except a refused check.

        Override it to answer. If you raise the error again, the handler
        of the bot takes over.
        """
        del context
        raise error

    def prepare(self, values: shared_lib.Values) -> Self:
        """Returns the copy for one use.

        Args:
            values: What a function can ask for.
        """
        del values  # A class gets everything in `__init__`.
        return copy.copy(self)


class FunctionBased(Usable):
    """What everything made of functions shares."""

    known_settings: ClassVar[frozenset[str]] = BaseSettings.__optional_keys__

    def __init__(self, function_name: str, settings: BaseSettings) -> None:
        """Keeps the settings.

        Args:
            function_name: What programmers call it.
            settings: What the decorator got.

        Raises:
            errors.CommandError: There is no setting with this name, or
                `needs` is no permission.
        """
        rules.check_settings(
            function_name,
            settings,
            known=self.known_settings,
            advice=self.setting_advice,
        )
        if "needs" in settings:
            # Here `None` is a mistake, and it would let everybody in.
            rules.check_needs(function_name, settings["needs"])
        self.ephemeral = settings.get("ephemeral", False)
        self.needs = settings.get("needs")
        self.checks = settings.get("checks", ())
        self.hooks = settings.get("hooks", ())
        self._function_name = function_name
        self._error_handler: signatures.SharedFunction | None = None
        self._values = shared_lib.Values()

    @override
    def describe(self) -> str:
        return self._function_name

    def handles_errors[F: ErrorFunction](self, function: F) -> F:
        """Marks the function that gets the errors of this one.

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
