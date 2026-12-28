"""What all options have in common."""

from collections.abc import Callable
from typing import ClassVar, Self, cast, overload

import msgspec

from phobos import errors
from phobos import models

_LONGEST_DESCRIPTION = 100


class Option[T](msgspec.Struct, frozen=True, kw_only=True):
    """One thing that a command asks for.

    An option does not know its own name, so many commands can use the
    same one. In a class, `Roll.sides` is the option, and `self.sides`
    is what someone entered. Phobos puts that value into the `__dict__`
    of the object, where Python looks first.
    """

    kind: ClassVar[models.OptionType]
    maker: ClassVar[str] = ""
    """The function that makes it, if this is not the name of `kind`."""

    wanted: ClassVar[str]
    """What people must enter, such as `a whole number`."""

    description: str = ""
    """What people read beside it. Without one, they read the name."""

    default: object = msgspec.UNSET
    """What the command gets when people leave the option out.

    With `msgspec.UNSET`, they cannot leave it out.
    """

    def __post_init__(self) -> None:
        """Refuses what Discord would refuse later.

        Raises:
            ValueError: The option contradicts itself or is too long.
        """
        if len(self.description) > _LONGEST_DESCRIPTION:
            raise ValueError(
                f"The text has {len(self.description)} characters, but "
                f"Discord allows {_LONGEST_DESCRIPTION}. Make it shorter."
            )
        if self.default is not None and not self.is_required:
            self._check("default", self.default)

    @overload
    def __get__(self, instance: None, owner: type) -> Self: ...
    @overload
    def __get__(self, instance: object, owner: type) -> T: ...
    def __get__(self, instance: object, owner: type) -> Self | T:
        """Returns the option to a class, and the default to an object.

        Raises:
            errors.NoValueError: There is no value and no default.
        """
        if instance is None:
            return self
        if self.is_required:
            names = [
                name
                for kind in owner.__mro__
                for name, value in vars(kind).items()
                if value is self
            ]
            raise errors.NoValueError(
                f"{owner.__name__}.{names[0]} has no value yet. Phobos "
                "fills it in when someone uses the command."
            )
        # The functions in `asking` make sure that the default fits.
        return cast(T, self.default)

    @property
    def is_required(self) -> bool:
        """Whether people must enter something."""
        return self.default is msgspec.UNSET

    def read(self, name: str, value: object) -> T:
        """Checks a value that Discord sent.

        Args:
            name: The name of the option, for the error.
            value: What the JSON says. A file must be an `Attachment`.

        Raises:
            errors.BadValueError: The value does not fit.
        """
        return self._accept(name, self.from_json, value)

    def parse(self, name: str, text: str) -> T:
        """Reads a value that someone wrote in a chat message.

        Args:
            name: The name of the option, for the error.
            text: What the person wrote.

        Raises:
            errors.BadValueError: The value does not fit.
        """
        return self._accept(name, self.from_text, text)

    def to_model(self, name: str) -> models.CommandOption:
        """Builds what Discord wants to know about this option."""
        return models.CommandOption(
            type=self.kind,
            name=name,
            description=self.description or name.replace("_", " "),
            required=self.is_required,
        )

    def from_json(self, value: object) -> T:
        """Turns the value from Discord into the one for the command.

        Raises:
            ValueError: It is something else than `wanted`.
        """
        raise NotImplementedError

    def from_text(self, text: str) -> T:
        """Turns text from a chat message into the value.

        Raises:
            ValueError: It is something else than `wanted`.
        """
        raise NotImplementedError

    def find_problem(self, value: T) -> str | None:
        """Returns why a value breaks a limit, such as `can be ...`."""
        return None

    def _check(self, name: str, value: object) -> None:
        """Refuses a value that the programmer wrote into an option."""
        try:
            self.read(name, value)
        except errors.BadValueError as error:
            raise ValueError(str(error)) from None

    def _accept[V](self, name: str, convert: Callable[[V], T], raw: V) -> T:
        """Converts a value and checks its limits."""
        try:
            value = convert(raw)
        except (ValueError, OverflowError):
            problem: str | None = f"must be {self.wanted}"
        else:
            problem = self.find_problem(value)
            if problem is None:
                return value
        # The value stays out of the text, because it may be private.
        raise errors.BadValueError(f"`{name}` {problem}.")
