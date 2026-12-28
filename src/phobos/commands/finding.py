"""What someone asked for, with everything that runs around it."""

from phobos import hooks as hooks_lib
from phobos.commands import base
from phobos.commands import shelves


class Found(hooks_lib.Surroundings, frozen=True, kw_only=True):
    """What someone asked for by its name.

    It joins the checks and the hooks of the bot, the plugin, the groups
    and the command itself, in this order. What `needs` and `guild_only`
    ask for comes before all of them.
    """

    path: tuple[str, ...]
    """The names of its groups, and its own. Never an alias."""

    is_nsfw: bool = False
    """Whether it, or a group around it, is only for adults."""


class FoundGroup(Found, frozen=True, kw_only=True):
    """A group that someone wrote without one of its commands.

    Whoever may not use the group should not hear what is in it. So ask
    `check` before you say its `names`.
    """

    names: tuple[str, ...]
    """The names that can follow in a chat message, without aliases."""


class FoundCommand[C: base.RunnableCommand](Found, frozen=True, kw_only=True):
    """A command that someone asked for.

    It joins the checks and the hooks of the bot, the plugin, the groups
    and the command itself, in this order. What `needs` and `guild_only`
    ask for comes before all of them.
    """

    command: C

    @property
    def name(self) -> str:
        """The whole name for the log, such as `/music play`."""
        return shelves.write_name(
            self.command.command_type, " ".join(self.path)
        )
