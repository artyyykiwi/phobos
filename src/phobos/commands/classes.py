"""A command as a class, with its options as attributes."""

import abc
from collections.abc import Mapping, Sequence
from typing import Any, Final, TypeGuard, override

import msgspec

from phobos import errors
from phobos import interactions
from phobos import models
from phobos import options as options_lib
from phobos import shared as shared_lib
from phobos.commands import base
from phobos.commands import rules

type Suggestions = (
    options_lib.Choices[str]
    | options_lib.Choices[int]
    | options_lib.Choices[float]
)
"""Values to pick from. A mapping gives each one a name to show."""

_MOST_SUGGESTIONS: Final = 25

_TAKEN: Final = ("name", "description")
"""Python cannot see these on `Command`, because they have no value."""


class Command(base.RunnableCommand):
    """A command for `/name` and `!name`.

    Write the options into the class, such as
    `sides = commands.integer("How many sides")`. In `run`, `self.sides`
    is what the person entered.
    """

    command_type = models.CommandType.CHAT_INPUT

    description: str
    """What people read beside the name."""

    aliases: Sequence[str] = ()
    """More names, but only in chat."""

    slash: bool = True
    """Whether `/name` works."""

    chat: bool = True
    """Whether `!name` works, if the bot has a prefix."""

    options: Mapping[str, options_lib.Option[Any]] = {}
    """What it asks for, with the required ones first.

    Phobos fills this in.
    """

    def __init_subclass__(cls) -> None:
        """Collects the options, so a mistake shows up at once.

        Raises:
            errors.CommandError: Discord would refuse one of them.
        """
        super().__init_subclass__()
        cls.options = _find_options(cls)

    @abc.abstractmethod
    async def run(self, context: interactions.Context) -> None:
        """Does the work, and answers with `context.respond`."""

    async def suggest(self, option: str, text: str) -> Suggestions:
        """Suggests values while someone types.

        This is for options with `autocomplete=True`. People see the
        first 25. An option that they have not filled in yet has no
        value, and a file never has one here.

        Args:
            option: The name of the option.
            text: What the person wrote so far.
        """
        del option, text
        return ()

    @property
    def can_suggest(self) -> bool:
        """Whether somebody wrote a `suggest` for this command."""
        return type(self).suggest is not Command.suggest

    def list_autocomplete(self) -> list[str]:
        """Returns the options that show suggestions."""
        return [
            name
            for name, option in self.options.items()
            if _has_choices(option) and option.autocomplete
        ]

    def fill_in(self, values: Mapping[str, Any]) -> None:
        """Puts in what a person entered. Only a copy may get this.

        Args:
            values: The value for each option. An option with a default
                can be missing.
        """
        vars(self).update(values)

    async def find_choices(
        self, name: str, text: str
    ) -> tuple[models.CommandChoice[Any], ...]:
        """Returns what Discord shows while someone types.

        Args:
            name: The name of the option.
            text: What the person wrote so far.

        Raises:
            errors.CommandError: Discord would refuse a value.
        """
        option = self.options[name]
        values = options_lib.choices_from(await self.suggest(name, text))
        try:
            # The option itself knows what a choice can be.
            checked = msgspec.structs.replace(
                option,
                default=msgspec.UNSET,
                autocomplete=False,
                choices=values[:_MOST_SUGGESTIONS],
            )
        except ValueError as error:
            raise errors.CommandError(
                f"{self.describe()} suggests a wrong value for {name!r}. "
                f"{error}"
            ) from None
        return checked.choices if _has_choices(checked) else ()

    @override
    def list_keys(self) -> list[base.Key]:
        words = (self.name, *self.aliases) if self.chat else ()
        return [
            *(super().list_keys() if self.slash else ()),
            *((None, word) for word in words),
        ]

    @override
    def to_model(self) -> models.ApplicationCommand | None:
        if not self.slash:
            return None
        return models.ApplicationCommand(
            type=self.command_type,
            name=self.name,
            description=self.description,
            options=tuple(
                option.to_model(name) for name, option in self.options.items()
            ),
        )

    @override
    def validate(self) -> None:
        super().validate()
        owner = self.describe()
        rules.check_methods(owner, self, ("suggest",))
        rules.check_texts(owner, self.name, getattr(self, "description", ""))
        rules.check_list(owner, "aliases", self.aliases)
        for alias in self.aliases:
            rules.check_name(owner, alias)
        if not self.slash and not self.chat:
            raise errors.CommandError(
                f"{owner}: slash and chat are both off, so nobody could use "
                "it. Turn one of them on."
            )
        for name, value in vars(self).items():
            if isinstance(value, options_lib.Option):
                raise errors.CommandError(
                    f"{owner}: Phobos cannot see the option {name!r}, because "
                    "__init__ makes it. Write it into the class."
                )
        rules.check_size(owner, self.to_model())

    @override
    def list_missing(self, path: str, values: shared_lib.Values) -> list[str]:
        return super().list_missing(path, values) + [
            f"{path} has autocomplete=True for {name!r}, but nobody suggests "
            "values. Override suggest, or mark a function with "
            f"@{self.name}.suggests."
            for name in self.list_autocomplete()
            if not self.can_suggest
        ]


def _find_options(owner: type[Command]) -> dict[str, options_lib.Option[Any]]:
    """Returns the options in a class, inherited ones too."""
    found: dict[str, options_lib.Option[Any]] = {}
    for kind in reversed(owner.__mro__):
        for name, value in vars(kind).items():
            if _is_option(value):
                found[name] = value
            else:
                found.pop(name, None)  # A subclass took it away.
    for name in found:
        if hasattr(Command, name) or name in _TAKEN:
            raise errors.CommandError(
                f"{owner.__name__}.{name} cannot be an option, because "
                f"every command has its own {name!r}. Rename the option, or "
                "write the command as a function."
            )
    try:
        return options_lib.arrange(found)
    except ValueError as error:
        raise errors.CommandError(f"{owner.__name__}: {error}") from None


def _is_option(value: object) -> TypeGuard[options_lib.Option[Any]]:
    return isinstance(value, options_lib.Option)


def _has_choices(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChoiceOption[Any]]:
    """Whether this kind of option can suggest values."""
    return isinstance(option, options_lib.ChoiceOption)
