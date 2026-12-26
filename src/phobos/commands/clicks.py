"""Commands for a right click on a person or a message."""

import abc
from collections.abc import Callable, Coroutine, Mapping
from typing import Any, Concatenate, Unpack, override

from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import signatures
from phobos.commands import base
from phobos.commands import rules

type ClickFunction[T] = Callable[
    Concatenate[interactions.Context, T, ...], Coroutine[Any, Any, object]
]
"""An `async def` that takes the context, a target and shared values."""


class ClickCommand[T](base.RunnableCommand):
    """A command in the menu of a right click. It has no options."""

    @abc.abstractmethod
    async def run(self, context: interactions.Context, target: T, /) -> None:
        """Does the work, and answers with `context.respond`."""

    @abc.abstractmethod
    def list_targets(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, T]:
        """Returns all objects that people can click on, by their ID."""

    def find_target(self, data: models.InteractionData) -> T | None:
        """Returns what someone clicked on, if Discord sent it."""
        if data.target_id is None:
            return None
        return self.list_targets(data.resolved).get(data.target_id)

    @override
    def to_model(self) -> models.ApplicationCommand:
        return models.ApplicationCommand(
            type=self.command_type, name=self.name
        )

    @override
    def validate(self) -> None:
        super().validate()
        rules.check_click_name(self.describe(), self.name)


class UserCommand(ClickCommand[models.User]):
    """A command in the menu of a person."""

    command_type = models.CommandType.USER

    @override
    def list_targets(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.User]:
        return resolved.users


class MessageCommand(ClickCommand[models.Message]):
    """A command in the menu of a message."""

    command_type = models.CommandType.MESSAGE

    @override
    def list_targets(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Message]:
        return resolved.messages


class FunctionClickCommand[T](hooks_lib.FunctionBased, ClickCommand[T]):
    """What both kinds of right clicks share when they are functions."""

    def __init__(
        self,
        function: ClickFunction[T],
        name: str,
        settings: hooks_lib.BaseSettings,
        *,
        target_type: type[T],
    ) -> None:
        """Reads the function.

        Raises:
            errors.SignatureError: Phobos could not call the function,
                or it wants another target.
        """
        self._function = signatures.SharedFunction(
            function, given=(interactions.Context, target_type)
        )
        super().__init__(self._function.name, settings)
        self.name = name

    @override
    async def run(self, context: interactions.Context, target: T, /) -> None:
        await self._function.call(self._values, context, target)

    @override
    def list_needs(self) -> list[Mapping[str, type]]:
        return [self._function.needs, *super().list_needs()]


class FunctionUserCommand(FunctionClickCommand[models.User], UserCommand):
    """A right click on a person, made of a function."""


class FunctionMessageCommand(
    FunctionClickCommand[models.Message], MessageCommand
):
    """A right click on a message, made of a function."""


def user_command(
    name: str, **settings: Unpack[hooks_lib.BaseSettings]
) -> Callable[[ClickFunction[models.User]], FunctionUserCommand]:
    """Makes a command for a right click on a person.

    The function gets the context and the person. This does not add it
    anywhere. The `user_command` of a bot or a plugin does that too.

    Args:
        name: What people read in the menu. Capitals and spaces are
            fine.
        **settings: See `BaseSettings`.

    Raises:
        errors.CommandError: The brackets with the name are missing.
        errors.SignatureError: Phobos could not call the function.
    """
    rules.check_brackets("user_command", name)

    def make(function: ClickFunction[models.User]) -> FunctionUserCommand:
        return FunctionUserCommand(
            function, name, settings, target_type=models.User
        )

    return make


def message_command(
    name: str, **settings: Unpack[hooks_lib.BaseSettings]
) -> Callable[[ClickFunction[models.Message]], FunctionMessageCommand]:
    """Makes a command for a right click on a message.

    The function gets the context and the message. This does not add it
    anywhere. The `message_command` of a bot or a plugin does that too.

    Args:
        name: What people read in the menu. Capitals and spaces are
            fine.
        **settings: See `BaseSettings`.

    Raises:
        errors.CommandError: The brackets with the name are missing.
        errors.SignatureError: Phobos could not call the function.
    """
    rules.check_brackets("message_command", name)

    def make(
        function: ClickFunction[models.Message],
    ) -> FunctionMessageCommand:
        return FunctionMessageCommand(
            function, name, settings, target_type=models.Message
        )

    return make
