"""What all commands have in common."""

import abc
from typing import ClassVar, override

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import models

type Key = tuple[models.CommandType | None, str]
"""What people use, and its name. `None` is a word in chat."""


class AnyCommand(hooks_lib.Named):
    """Everything that can be added: a command, group or right click.

    Its `name` is what people write or click.
    """

    command_type: ClassVar[models.CommandType]

    @abc.abstractmethod
    def to_model(self) -> models.ApplicationCommand | None:
        """Builds what Discord must know. For chat, that is nothing."""

    def list_keys(self) -> list[Key]:
        """Returns every way to reach it."""
        return [(self.command_type, self.name)]

    @override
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
        super().validate()


class RunnableCommand(AnyCommand, hooks_lib.Usable):
    """A command that does something, so no group."""

    @override
    def validate(self) -> None:
        super().validate()
        hooks_lib.check_methods(self.describe(), self, ("run", "on_error"))
