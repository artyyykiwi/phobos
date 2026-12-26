"""What someone asked for, with everything that runs around it."""

from phobos import hooks as hooks_lib
from phobos.commands import base
from phobos.commands import shelves


class Found(hooks_lib.Surroundings, frozen=True, kw_only=True):
    """What someone asked for by its name."""

    path: tuple[str, ...]
    """The names of its groups, and its own. Never an alias."""


class FoundGroup(Found, frozen=True, kw_only=True):
    """A group that someone wrote without one of its commands."""

    names: tuple[str, ...]
    """The names that can follow in a chat message, without aliases."""


class FoundCommand[C: base.RunnableCommand](Found, frozen=True, kw_only=True):
    """A command that someone asked for.

    It joins the checks and the hooks of the bot, the plugin, the groups
    and the command itself, in this order.
    """

    command: C

    @property
    def name(self) -> str:
        """The whole name for the log, such as `/music play`."""
        return shelves.write_name(
            self.command.command_type, " ".join(self.path)
        )
