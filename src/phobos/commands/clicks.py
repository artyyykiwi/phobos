"""Commands for a right click on a person or a message."""

import abc
from collections.abc import Callable, Coroutine, Mapping
from typing import Any, Concatenate, Unpack, overload, override

from phobos import interactions
from phobos import models
from phobos import signatures
from phobos.commands import base
from phobos.commands import reading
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
        return self.add_limits(
            models.ApplicationCommand(type=self.command_type, name=self.name)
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


class MemberCommand(ClickCommand[models.Member]):
    """A command in the menu of a person, which needs a member.

    It gets the person with their roles and everything else that the
    server knows about them. In a direct message, and for somebody who
    has left the server, people read why it does not work.
    """

    command_type = models.CommandType.USER

    @override
    def list_targets(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Member]:
        return resolved.members

    @override
    def find_target(self, data: models.InteractionData) -> models.Member:
        member = super().find_target(data)
        if member is None:
            raise reading.NotHereError(
                "This only works in a server, and only on its members."
            )
        return member


class MessageCommand(ClickCommand[models.Message]):
    """A command in the menu of a message."""

    command_type = models.CommandType.MESSAGE

    @override
    def list_targets(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Message]:
        return resolved.messages


class FunctionClickCommand[T](base.FunctionBased, ClickCommand[T]):
    """What both kinds of right clicks share when they are functions."""

    def __init__(
        self,
        function: ClickFunction[T],
        name: str,
        settings: base.AnyCommandSettings,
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


class FunctionMemberCommand(
    FunctionClickCommand[models.Member], MemberCommand
):
    """A right click on a member, made of a function."""


class FunctionMessageCommand(
    FunctionClickCommand[models.Message], MessageCommand
):
    """A right click on a message, made of a function."""


class UserCommandMaker:
    """Turns a function into a right click on a person.

    `user_command` returns one, and it stands above the function. The
    type of the second parameter says what the function gets.
    """

    def __init__(
        self,
        name: str,
        settings: base.AnyCommandSettings,
        *,
        add: Callable[[base.AnyCommand], object] | None = None,
    ) -> None:
        """Remembers the settings.

        Args:
            name: What people read in the menu.
            settings: See `AnyCommandSettings`.
            add: What gets the command. Without it, nobody does.
        """
        self._name = name
        self._settings = settings
        self._add = add

    @overload
    def __call__(
        self, function: ClickFunction[models.User], /
    ) -> FunctionUserCommand: ...
    @overload
    def __call__(
        self, function: ClickFunction[models.Member], /
    ) -> FunctionMemberCommand: ...
    def __call__(
        self, function: ClickFunction[Any], /
    ) -> FunctionUserCommand | FunctionMemberCommand:
        """Makes the command.

        Args:
            function: An `async def`.

        Raises:
            errors.CommandError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        takes = signatures.read_handler(function, given=2)
        command: FunctionUserCommand | FunctionMemberCommand
        if takes.accepts(models.Member) and not takes.accepts(models.User):
            command = FunctionMemberCommand(
                function, self._name, self._settings, target_type=models.Member
            )
        else:
            command = FunctionUserCommand(
                function, self._name, self._settings, target_type=models.User
            )
        if self._add is not None:
            self._add(command)
        return command


def user_command(
    name: str, **settings: Unpack[base.AnyCommandSettings]
) -> UserCommandMaker:
    """Makes a command for a right click on a person.

    The function gets the context and the person. With the type
    `models.Member`, it gets the member of the server, and refuses
    everybody else. This does not add it anywhere. The `user_command` of
    a bot or a plugin does that too.

    Example:
        @commands.user_command("Show the roles")
        async def show(context, who: models.Member) -> None:
            await context.respond(f"{len(who.roles)} roles")

    Args:
        name: What people read in the menu. Capitals and spaces are
            fine.
        **settings: See `AnyCommandSettings`.

    Raises:
        errors.CommandError: The brackets with the name are missing.
        errors.SignatureError: Phobos could not call the function.
    """
    rules.check_brackets("user_command", name)
    return UserCommandMaker(name, settings)


def message_command(
    name: str, **settings: Unpack[base.AnyCommandSettings]
) -> Callable[[ClickFunction[models.Message]], FunctionMessageCommand]:
    """Makes a command for a right click on a message.

    The function gets the context and the message. This does not add it
    anywhere. The `message_command` of a bot or a plugin does that too.

    Args:
        name: What people read in the menu. Capitals and spaces are
            fine.
        **settings: See `AnyCommandSettings`.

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
