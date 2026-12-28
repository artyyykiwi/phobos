"""Everything that commands can be added to."""

from __future__ import annotations

import abc
from collections.abc import Callable, Sequence
from typing import Final, TypedDict, Unpack, override

import msgspec

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import models
from phobos import permissions
from phobos import shared as shared_lib
from phobos.commands import base
from phobos.commands import clicks
from phobos.commands import functions
from phobos.commands import rules
from phobos.commands import shelves

_LIMITS: Final = {models.CommandType.CHAT_INPUT: 25}
"""How many commands and groups fit into one group."""

_ONLY_OUTSIDE: Final = (
    "default_member_permissions",
    "contexts",
    "integration_types",
    "nsfw",
    "dm_permission",
    "default_permission",
)
"""What Discord knows for a whole group, but for nothing inside it."""

_ONLY_INSIDE: Final = ("ephemeral", "slash", "chat", "aliases", "on_error")
"""What only a command can have. A group would ignore it."""


class GroupSettings(TypedDict, total=False):
    """What a group can set for everything in it."""

    needs: permissions.Permissions
    """What people must be allowed to do, to see and to use it."""

    guild_only: bool
    """Whether it works only in servers."""

    nsfw: bool
    """Whether it is only for adults. See `AnyCommandSettings`."""

    checks: Sequence[hooks_lib.Check]
    """They run before the checks of each command."""

    hooks: Sequence[hooks_lib.Hook]
    """They run around the hooks of each command."""


class CommandHolder(abc.ABC):
    """Gives all styles to anything that can `add` a command.

    A registry takes a command at once. A plugin can collect its
    commands first, and add them when it loads.
    """

    @abc.abstractmethod
    def add(self, command: base.AnyCommand) -> Callable[[], None]:
        """Adds a command, a group or a right click.

        Args:
            command: An object, not a class.

        Returns:
            A function that removes it again. If someone uses it at that
            moment, this goes on. A second call does nothing.

        Raises:
            errors.CommandError: Something in it is wrong, or its name
                is taken.
        """

    def command(
        self,
        name: str | None = None,
        description: str | None = None,
        **settings: Unpack[functions.CommandSettings],
    ) -> Callable[[functions.CommandFunction], functions.FunctionCommand]:
        """Makes a command of the function below it, and adds it.

        Args:
            name: What people write. Without it, the function's name.
            description: What people read beside the name. Without it,
                the first line of the docstring.
            **settings: See `CommandSettings`.

        Raises:
            errors.CommandError: Something in it is wrong, or its name
                is taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding(functions.command(name, description, **settings))

    def group(
        self, name: str, description: str, **settings: Unpack[GroupSettings]
    ) -> Group:
        """Makes a group, and adds it.

        Add its commands before the bot starts. Discord hears of a later
        one only after `upload_commands` of the bot.

        Example:
            music = app.group("music", "Songs for your call")

            @music.command()
            async def play(context: interactions.Context) -> None:
                await context.respond("La la la")

        Args:
            name: What people write before the name of a command.
            description: What the group is about.
            **settings: See `GroupSettings`.

        Returns:
            The group. It takes commands as the bot does.

        Raises:
            errors.CommandError: The name is wrong or taken, or this is
                one group too deep.
        """
        group = Group(name, description, **settings)
        self.add(group)
        return group

    def user_command(
        self, name: str, **settings: Unpack[base.AnyCommandSettings]
    ) -> clicks.UserCommandMaker:
        """Adds the function below it as a right click on a person.

        With the type `models.Member` for the person, the function gets
        the member of the server.

        Args:
            name: What people read in the menu.
            **settings: See `AnyCommandSettings`.

        Raises:
            errors.CommandError: The name is wrong or taken.
            errors.SignatureError: Phobos could not call the function.
        """
        rules.check_brackets("user_command", name)
        return clicks.UserCommandMaker(name, settings, add=self.add)

    def message_command(
        self, name: str, **settings: Unpack[base.AnyCommandSettings]
    ) -> Callable[
        [clicks.ClickFunction[models.Message]], clicks.FunctionMessageCommand
    ]:
        """Adds the function below it as a right click on a message.

        Args:
            name: What people read in the menu.
            **settings: See `AnyCommandSettings`.

        Raises:
            errors.CommandError: The name is wrong or taken.
            errors.SignatureError: Phobos could not call the function.
        """
        return self._adding(clicks.message_command(name, **settings))

    def _adding[F, C: base.AnyCommand](
        self, make: Callable[[F], C]
    ) -> Callable[[F], C]:
        """Joins making a command and adding it."""

        def make_and_add(function: F) -> C:
            command = make(function)
            self.add(command)
            return command

        return make_and_add


class Group(base.AnyCommand, CommandHolder):
    """Commands with the same first word, such as `/music play`.

    A group can hold other groups, but those can hold only commands.
    Discord allows no more. Any command can follow later, so a group
    always takes its name for `/` and for chat.
    """

    command_type = models.CommandType.CHAT_INPUT

    def __init__(
        self,
        name: str,
        description: str,
        commands: Sequence[base.AnyCommand] = (),
        *,
        needs: permissions.Permissions | msgspec.UnsetType = msgspec.UNSET,
        guild_only: bool | msgspec.UnsetType = msgspec.UNSET,
        nsfw: bool | msgspec.UnsetType = msgspec.UNSET,
        checks: Sequence[hooks_lib.Check] | msgspec.UnsetType = msgspec.UNSET,
        hooks: Sequence[hooks_lib.Hook] | msgspec.UnsetType = msgspec.UNSET,
    ) -> None:
        """Adds the first commands.

        A class of your own can have all settings after `commands` as
        attributes. What you pass in here wins over them.

        Args:
            name: What people write before the name of a command.
            description: What the group is about.
            commands: More can follow with `add` and `command`.
            needs: What people must be allowed to do, to see the group
                and to use anything in it. See `hooks.BaseSettings`.
            guild_only: Whether it works only in servers.
            nsfw: Whether it is only for adults. See
                `AnyCommandSettings`.
            checks: They run before the checks of each command.
            hooks: They run around the hooks of each command.

        Raises:
            errors.CommandError: One of the commands does not fit, or
                `needs` is `None`.
        """
        self.name = name
        self.description = description
        given: dict[str, object] = {
            "needs": needs,
            "guild_only": guild_only,
            "nsfw": nsfw,
            "checks": checks,
            "hooks": hooks,
        }
        if given["needs"] is None:
            # In a class, this means that nobody asks for anything. Here
            # it is a mistake, and it would let everybody in.
            hooks_lib.check_needs(self.describe(), None)
        for setting, value in given.items():
            # What is left out must not hide an attribute of the class.
            if value is not msgspec.UNSET:
                setattr(self, setting, value)
        self.shelf = shelves.Shelf(_LIMITS)
        self._parents: set[Group] = set()
        """The groups that got this one. Some may have lost it again."""

        for command in commands:
            self.add(command)

    @override
    def add(self, command: base.AnyCommand) -> Callable[[], None]:
        if isinstance(command, clicks.ClickCommand):
            raise errors.CommandError(
                f"{command.describe()}: a right click cannot be in a group. "
                "Add it to the bot or the plugin."
            )
        if isinstance(command, Group):
            if command is self or command.has_groups() or self._is_inside():
                raise errors.CommandError(
                    f"{command.describe()}: this is one group too deep. "
                    "Discord allows /group group command, and no more."
                )
            command._parents.add(self)
        remove = self.shelf.put(shelves.Placed(command=command))
        if command.nsfw:
            remove()
            raise errors.CommandError(
                f"{command.describe()}: Discord knows nsfw only for a whole "
                "group, and not for a part of it. Write nsfw=True into the "
                "group around it."
            )
        return remove

    def has_groups(self) -> bool:
        """Whether another group is in this one."""
        return any(
            isinstance(placed.command, Group) for placed in self.shelf.content
        )

    @override
    def list_keys(self) -> list[base.Key]:
        return [*super().list_keys(), (None, self.name)]

    @override
    def describe(self) -> str:
        return f"Group({self.name!r})"

    @override
    def validate(self) -> None:
        super().validate()
        for setting in _ONLY_INSIDE:
            if hasattr(self, setting):
                raise errors.CommandError(
                    f"{self.describe()}: a group has no {setting}, so it "
                    "would change nothing. Write it into each command."
                )
        rules.check_texts(self.describe(), self.name, self.description)
        rules.check_size(self.describe(), self.to_model())

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        options = tuple(
            _nest(placed.command, model)
            for placed in self.shelf.content
            if (model := placed.command.to_model()) is not None
        )
        if not options:
            return None  # It is empty, or all of it is only for chat.
        return self.add_limits(
            models.ApplicationCommand(
                type=self.command_type,
                name=self.name,
                description=self.description,
                options=options,
            )
        )

    @override
    def list_missing(self, path: str, values: shared_lib.Values) -> list[str]:
        if not self.shelf.content:
            return [f"{path} is a group without commands. Add one to it."]
        return [
            sentence
            for placed in self.shelf.content
            for sentence in placed.command.list_missing(
                f"{path} {placed.command.name}", values
            )
        ]

    def _is_inside(self) -> bool:
        """Whether this one is in another group."""
        return any(
            placed.command is self
            for parent in self._parents
            for placed in parent.shelf.content
        )


def _nest(
    command: base.AnyCommand, model: models.ApplicationCommand
) -> models.CommandOption:
    """Turns a command into a part of its group.

    Raises:
        errors.CommandError: The command sets something that Discord
            knows only for the whole group.
    """
    plain = models.ApplicationCommand(name=model.name)
    # Inside a group, `needs` and `guild_only` are nothing but checks.
    checked = command.add_limits(plain)
    for setting in _ONLY_OUTSIDE:
        # Without this, a hidden command would be there for everybody.
        if getattr(model, setting) not in (
            getattr(plain, setting),
            getattr(checked, setting),
        ):
            raise errors.CommandError(
                f"{command.describe()}: Discord knows {setting} only for a "
                "whole group, and not for a part of it. Set it in to_model "
                "of the group around it."
            )
    return models.CommandOption(
        type=(
            models.OptionType.SUB_COMMAND_GROUP
            if isinstance(command, Group)
            else models.OptionType.SUB_COMMAND
        ),
        name=model.name,
        name_localizations=model.name_localizations,
        description=model.description,
        description_localizations=model.description_localizations,
        options=model.options,
    )
