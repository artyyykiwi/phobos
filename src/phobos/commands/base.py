"""What all commands have in common."""

import abc
from collections.abc import Sequence
import copy
from typing import ClassVar, Self, override

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import shared as shared_lib
from phobos.commands import rules

type Key = tuple[models.CommandType | None, str]
"""What people use, and its name. `None` is a word in chat."""


class AnyCommand(abc.ABC):
    """Everything that can be added: a command, group or right click."""

    command_type: ClassVar[models.CommandType]

    name: str
    """What people write or click."""

    checks: Sequence[hooks_lib.Check] = ()
    """They run in this order, right before the command."""

    hooks: Sequence[hooks_lib.Hook] = ()
    """They run around the checks and the command, the first outside."""

    @abc.abstractmethod
    def to_model(self) -> models.ApplicationCommand | None:
        """Builds what Discord must know. For chat, that is nothing."""

    def list_keys(self) -> list[Key]:
        """Returns every way to reach it."""
        return [(self.command_type, self.name)]

    def validate(self) -> None:
        """Looks for mistakes. Phobos calls this when you add it.

        Raises:
            errors.CommandError: Something is missing or wrong.
        """
        if not hasattr(self, "name"):
            raise errors.CommandError(
                f"{self.describe()}: it has no name. Write one into the "
                'class, such as name = "roll".'
            )
        rules.check_surroundings(self.describe(), self.checks, self.hooks)

    def describe(self) -> str:
        """Returns the class or the function, for error messages."""
        return type(self).__name__

    def list_missing(self, path: str, values: shared_lib.Values) -> list[str]:
        """Returns one sentence for each thing that is not there yet.

        Args:
            path: The whole name, such as `/music play`.
            values: What is shared.
        """
        del path, values  # A class gets everything in `__init__`.
        return []


class RunnableCommand(AnyCommand):
    """A command that does something, so no group.

    One object serves everybody, but each use runs on its own copy. So
    `run` can write to `self`, and nobody else sees it. What should last
    belongs into an object that `__init__` makes, such as a `dict`.
    """

    ephemeral: bool = False
    """Whether only the person who asked sees the answers."""

    async def on_error(
        self, context: interactions.Context, error: Exception
    ) -> None:
        """Gets every error of this command, except a refused check.

        Override it to answer. If you raise the error again, the handler
        of the bot takes over.
        """
        del context
        raise error

    @override
    def validate(self) -> None:
        super().validate()
        rules.check_methods(self.describe(), self, ("run", "on_error"))

    def prepare(self, values: shared_lib.Values) -> Self:
        """Returns the copy for one use.

        Args:
            values: What a function can ask for.
        """
        del values
        return copy.copy(self)
