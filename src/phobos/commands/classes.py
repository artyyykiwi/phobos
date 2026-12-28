"""A command as a class, with its options as attributes."""

import abc
from collections.abc import Mapping, Sequence
from typing import Any, Final, TypeGuard, override

import msgspec

from phobos import callables
from phobos import errors
from phobos import hooks as hooks_lib
from phobos import interactions
from phobos import models
from phobos import options as options_lib
from phobos import shared as shared_lib
from phobos import signatures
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

    _typing: interactions.Context | None = None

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

    async def suggest_for(
        self, context: interactions.Context, option: str, text: str
    ) -> Suggestions:
        """Suggests values to one person while they type.

        This is `suggest` with the context, for commands that must know
        who types, or in which server. If you do not override it, it
        calls `suggest`.

        Example:
            async def suggest_for(self, context, option, text):
                return self.notes.find(context.user.id, text)

        Args:
            context: Who types. It cannot send anything yet.
            option: The name of the option.
            text: What the person wrote so far.
        """
        del context
        return await self.suggest(option, text)

    @property
    def can_suggest(self) -> bool:
        """Whether somebody wrote a function that suggests values."""
        kind = type(self)
        return (
            kind.suggest is not Command.suggest
            or kind.suggest_for is not Command.suggest_for
        )

    def can_suggest_for(self, option: str) -> bool:
        """Whether there are suggestions for this option.

        Args:
            option: The name of the option.
        """
        del option  # In a class, one method serves all of them.
        return self.can_suggest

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

    def remember_context(self, context: interactions.Context) -> None:
        """Keeps who types, for `suggest_for`. Only a copy may get this.

        Args:
            context: Who types.
        """
        self._typing = context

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
        if self._typing is None:  # Somebody calls this without a person.
            found = await self.suggest(name, text)
        else:
            found = await self.suggest_for(self._typing, name, text)
        values = options_lib.choices_from(found)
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
        return self.add_limits(
            models.ApplicationCommand(
                type=self.command_type,
                name=self.name,
                description=self.description,
                options=tuple(
                    option.to_model(name)
                    for name, option in self.options.items()
                ),
            )
        )

    @override
    def validate(self) -> None:
        super().validate()
        owner = self.describe()
        for problem in signatures.find_lost_options(self).values():
            raise errors.CommandError(f"{owner}: {problem}")
        hooks_lib.check_methods(
            owner,
            self,
            ("suggest", "suggest_for"),
            called_by="find_choices",
        )
        if (
            not callables.is_from_phobos(self.suggest_for)
            and not self.list_autocomplete()
        ):
            raise errors.CommandError(
                f"{owner}: nobody would call suggest_for. Give one of the "
                "options autocomplete=True."
            )
        rules.check_texts(owner, self.name, getattr(self, "description", ""))
        hooks_lib.check_list(owner, "aliases", self.aliases)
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
            if not self.can_suggest_for(name)
        ]


def allow_suggestions(
    owner: str, name: str, option: options_lib.Option[Any]
) -> options_lib.Option[Any]:
    """Returns the same option with `autocomplete=True`.

    Args:
        owner: What the command is called, for the error.
        name: What the option is called.
        option: The option.

    Raises:
        errors.CommandError: Discord allows no suggestions for it.
    """
    if not _has_choices(option):
        raise errors.CommandError(
            f"{owner}: {name!r} cannot have suggestions. Discord allows them "
            "only for text and for numbers."
        )
    if option.choices:
        raise errors.CommandError(
            f"{owner}: {name!r} has choices, and Discord allows choices or "
            "suggestions, not both. Remove one of them."
        )
    return msgspec.structs.replace(option, autocomplete=True)


def _find_options(owner: type[Command]) -> dict[str, options_lib.Option[Any]]:
    """Returns the options in a class, inherited ones too."""
    found: dict[str, options_lib.Option[Any]] = options_lib.find_in_class(
        owner, options_lib.Option
    )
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


def _has_choices(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChoiceOption[Any]]:
    """Whether this kind of option can suggest values."""
    return isinstance(option, options_lib.ChoiceOption)
