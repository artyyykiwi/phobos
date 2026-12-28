"""What all commands have in common."""

import abc
from typing import ClassVar, Final, override

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import models
from phobos.commands import rules

type Key = tuple[models.CommandType | None, str]
"""What people use, and its name. `None` is a word in chat."""

_IN_SERVERS: Final = (models.InteractionContextType.GUILD,)
_SWITCHES: Final = ("guild_only", "nsfw")


class AnyCommandSettings(hooks_lib.BaseSettings, total=False):
    """What every command can set, also a right click."""

    guild_only: bool
    """Whether it works only in servers.

    Discord does not show it in direct messages, and Phobos refuses it
    there. Inside a group, Phobos only refuses it. `needs` does the
    same, so nobody has to write both.
    """

    nsfw: bool
    """Whether it is only for adults.

    Discord decides who sees it, and in which channels. In chat, Phobos
    refuses it outside of an age-restricted channel. Discord knows this
    only for a whole group, and not for a command inside one.
    """


class AnyCommand(hooks_lib.Named):
    """Everything that can be added: a command, group or right click.

    Its `name` is what people write or click.
    """

    command_type: ClassVar[models.CommandType]
    setting_advice = rules.ADVICE

    guild_only: bool = False
    """Whether it works only in servers. See `AnyCommandSettings`."""

    nsfw: bool = False
    """Whether it is only for adults. See `AnyCommandSettings`."""

    @abc.abstractmethod
    def to_model(self) -> models.ApplicationCommand | None:
        """Builds what Discord must know. For chat, that is nothing."""

    def add_limits(
        self, model: models.ApplicationCommand
    ) -> models.ApplicationCommand:
        """Adds who can see the command, and where.

        This is what `needs`, `guild_only` and `nsfw` mean for Discord.
        Every `to_model` of Phobos ends with it. If you override one,
        what you change after it wins.

        Args:
            model: What Discord must know, without this.
        """
        is_for_servers = self.guild_only or self.needs is not None
        return models.replace(
            model,
            default_member_permissions=self.needs,
            contexts=_IN_SERVERS if is_for_servers else None,
            nsfw=self.nsfw,
        )

    @override
    def list_guards(self) -> tuple[hooks_lib.Check, ...]:
        # Discord only hides it, and in chat it hides nothing.
        servers = (hooks_lib.guild_only,) if self.guild_only else ()
        return (*servers, *super().list_guards())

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
        owner = self.describe()
        rules.check_ignored(owner, self)
        super().validate()
        hooks_lib.check_spelling(owner, self, guards=_SWITCHES)
        for name in _SWITCHES:
            rules.check_switch(owner, name, getattr(self, name))


class RunnableCommand(AnyCommand, hooks_lib.Usable):
    """A command that does something, so no group."""

    @override
    def validate(self) -> None:
        super().validate()
        hooks_lib.check_methods(self.describe(), self, ("run", "on_error"))


class FunctionBased(hooks_lib.FunctionBased, RunnableCommand):
    """What all commands made of functions share."""

    known_settings = AnyCommandSettings.__optional_keys__

    def __init__(
        self, function_name: str, settings: AnyCommandSettings
    ) -> None:
        """Keeps the settings.

        Raises:
            errors.CommandError: There is no setting with this name, or
                `needs` is no permission.
        """
        super().__init__(function_name, settings)
        self.guild_only = settings.get("guild_only", False)
        self.nsfw = settings.get("nsfw", False)
