"""Keeps commands, and finds them by what people write or click."""

from collections.abc import Callable, Mapping, Sequence

import msgspec

from phobos import errors
from phobos import hooks as hooks_lib
from phobos import models
from phobos.commands import base
from phobos.commands import rules


class Placed(msgspec.Struct, frozen=True, kw_only=True, eq=False):
    """A command on a shelf, with what its plugin puts around it."""

    command: base.AnyCommand
    checks: Sequence[hooks_lib.Check] = ()
    hooks: Sequence[hooks_lib.Hook] = ()
    is_enabled: Callable[[int], bool] | None = None
    """Whether it works in a server. Without it, it works everywhere."""


class Shelf:
    """Commands that people can find. Two never have the same name."""

    def __init__(self, limits: Mapping[models.CommandType, int]) -> None:
        """Starts empty.

        Args:
            limits: How many of each kind Discord allows here.
        """
        self._limits = limits
        self._places: dict[base.Key, Placed] = {}

    @property
    def content(self) -> tuple[Placed, ...]:
        """Everything on the shelf, in the order in which it came."""
        return tuple(dict.fromkeys(self._places.values()))

    def find(self, key: base.Key) -> Placed | None:
        """Finds what people wrote or clicked."""
        return self._places.get(key)

    def put(self, placed: Placed) -> Callable[[], None]:
        """Adds a command, or nothing after a mistake.

        Returns:
            A function that takes it away again.

        Raises:
            errors.CommandError: Something in it is wrong, its name is
                taken, or there is no space left.
        """
        command = placed.command
        if not _is_command(command):
            raise errors.CommandError(
                f"{command!r} is no command. Add an object, such as Roll(), "
                "or make a command of a function with commands.command."
            )
        command.validate()
        rules.check_surroundings(
            command.describe(), placed.checks, placed.hooks
        )
        keys = command.list_keys()
        self._check_space(command, keys)
        self._places |= dict.fromkeys(keys, placed)

        def remove() -> None:
            for key in keys:
                if self._places.get(key) is placed:
                    del self._places[key]

        return remove

    def _check_space(
        self, command: base.AnyCommand, keys: list[base.Key]
    ) -> None:
        """Refuses a name that is taken, and one command too many."""
        for key in keys:
            if (other := self.find(key)) is not None:
                raise errors.CommandError(
                    f"{command.describe()}: {write_name(*key)} is taken by "
                    f"{other.command.describe()}. Rename one of them."
                )
        for kind, most in self._limits.items():
            wanted = [key for key in (*self._places, *keys) if key[0] is kind]
            if len(wanted) > most:
                raise errors.CommandError(
                    f"{command.describe()}: this is one too many, because "
                    f"Discord allows {most} of this kind here. Put some "
                    "commands into a commands.Group."
                )


def _is_command(value: object) -> bool:
    """Whether this is a command. Type checkers can miss a mistake."""
    return isinstance(value, base.AnyCommand)


def write_name(kind: models.CommandType | None, name: str) -> str:
    """Writes a name the way people see it.

    Args:
        kind: What they use. `None` is a chat message.
        name: The name itself.
    """
    match kind:
        case None:
            return f"!{name}"
        case models.CommandType.CHAT_INPUT:
            return f"/{name}"
        case _:
            return repr(name)
