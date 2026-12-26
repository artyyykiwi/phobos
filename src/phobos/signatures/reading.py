"""Finds out what a function asks for."""

from collections.abc import Mapping
import inspect
import typing
from typing import Any, Final, Literal, Protocol, TypeGuard

import msgspec

from phobos import errors
from phobos import models
from phobos import options as options_lib
from phobos.signatures import docstrings
from phobos.signatures import functions
from phobos.signatures import hints

_PLAIN: Final[Mapping[object, options_lib.Option[Any]]] = {
    str: options_lib.string(),
    int: options_lib.integer(),
    float: options_lib.number(),
    bool: options_lib.boolean(),
    options_lib.UserId: options_lib.user(),
    models.Member: options_lib.member(),
    options_lib.ChannelId: options_lib.channel(),
    options_lib.RoleId: options_lib.role(),
    models.Attachment: options_lib.attachment(),
}
"""The option for each type that a parameter can have."""

_INSTEAD: Final[Mapping[object, str]] = {
    models.User: "Use commands.UserId or models.Member.",
    models.Channel: "Use commands.ChannelId.",
    models.Role: "Use commands.RoleId.",
}
"""The advice for people who ask for a whole object."""


class Signature(msgspec.Struct, frozen=True, kw_only=True):
    """What every function can ask for."""

    name: str
    """The name for messages, such as `Greeter.greet`."""

    shared: Mapping[str, type]
    """The type of each shared value, by parameter."""


class CommandSignature(Signature, frozen=True, kw_only=True):
    """What a command asks for."""

    summary: str
    """The first line of the docstring, or nothing."""

    options: Mapping[str, options_lib.Option[Any]]
    """The option for each parameter, with the required ones first."""


class HandlerSignature(Signature, frozen=True, kw_only=True):
    """What an event handler asks for."""

    takes: tuple[type, ...]
    """The classes of the last given parameter, such as the event.

    `object` means that it takes anything.
    """

    def accepts(self, kind: type) -> bool:
        """Whether the function can be called with such an object."""
        # Nobody can compare a protocol without an object in the hand.
        return any(
            each in kind.__mro__ or Protocol in each.__mro__
            for each in self.takes
        )


def read(
    function: functions.Function,
    *,
    options: Mapping[str, options_lib.Option[Any]] | None = None,
) -> CommandSignature:
    """Reads a command. Its first parameter is the context.

    The type of the context may exist only for type checkers.

    Args:
        function: An `async def`.
        options: Options for parameters without an annotation.

    Raises:
        errors.SignatureError: Phobos could not call this function. The
            text names the function, the parameter and the fix.
    """
    return _CommandReader(functions.OpenFunction(function), options).read()


def read_handler(
    function: functions.Function,
    *,
    given: int = 1,
    named: Mapping[str, object] = {},
) -> HandlerSignature:
    """Reads a function that takes no options, only shared values.

    Args:
        function: An `async def`.
        given: How many values come before the shared ones. An event
            handler gets one, and a right click gives two. Only the type
            of the last one is read.
        named: The types of more values that come by their name.

    Raises:
        errors.SignatureError: Phobos could not call this function. The
            text names the function, the parameter and the fix.
    """
    opened = functions.OpenFunction(function)
    before, after = opened.split(given)
    names = [parameter.name for parameter in after]
    for name in named:
        if name not in names:
            raise opened.error(
                f"it needs a parameter {name!r} for what Phobos passes in."
                f"{errors.did_you_mean(name, names)}"
            )
    needs: dict[str, type] = {}
    for parameter in after:
        hint = opened.read_hint(parameter)
        if parameter.name in named:
            opened.check_kind(parameter)
            wanted = named[parameter.name]
            if hint is not None and hint.base != wanted:
                raise opened.error(
                    f"{parameter.name!r} gets {hints.describe(wanted)}, but "
                    f"its type is {hints.describe(hint.base)}. Change it."
                )
        elif hint is not None and hint.is_shared:
            needs[parameter.name] = opened.read_shared(parameter, hint)
        elif functions.is_required(parameter):
            raise opened.error(
                f"nothing fills {parameter.name!r}. Write {parameter.name}: "
                "shared.Shared[...], or give it a default."
            )
    return HandlerSignature(
        name=opened.name,
        shared=needs,
        takes=opened.read_classes(before[-1]),
    )


class _CommandReader:
    """Turns the parameters of one function into options."""

    def __init__(
        self,
        function: functions.OpenFunction,
        listed: Mapping[str, options_lib.Option[Any]] | None,
    ) -> None:
        self._function = function
        self._listed = listed or {}
        try:
            self._texts = docstrings.read(function.docstring)
        except ValueError as error:
            raise function.error(str(error)) from None

    def read(self) -> CommandSignature:
        """Reads the whole function."""
        (context, *_), parameters = self._function.split(1)
        self._check_context(context)
        self._check_names(
            self._listed,
            [parameter.name for parameter in parameters],
            "is in options=, but it is no parameter after the context",
        )
        self._check_names(
            self._texts.arguments,
            self._function.all_names,
            "is in the docstring, but it is no parameter",
        )
        found: dict[str, options_lib.Option[Any]] = {}
        needs: dict[str, type] = {}
        for parameter in parameters:
            self._function.check_kind(parameter)
            hint = self._function.read_hint(parameter)
            if hint is not None and hint.is_shared:
                needs[parameter.name] = self._read_shared(parameter, hint)
            else:
                found[parameter.name] = self._read_option(parameter, hint)
        try:
            arranged = options_lib.arrange(found)
        except ValueError as error:
            raise self._function.error(str(error)) from None
        return CommandSignature(
            name=self._function.name,
            shared=needs,
            summary=self._texts.summary,
            options=arranged,
        )

    def _check_context(self, parameter: inspect.Parameter) -> None:
        """Refuses an option in the place of the context."""
        hint = self._function.read_hint(parameter, may_be_hidden=True)
        if hint is not None and _is_for_options(hint):
            raise self._function.error(
                "the first parameter must be the context, but "
                f"{parameter.name!r} is {hints.describe(hint.base)}. "
                "Write context before it."
            )

    def _check_names(
        self, written: Mapping[str, object], known: list[str], problem: str
    ) -> None:
        """Refuses names that belong to no parameter."""
        for name in written:
            if name not in known:
                raise self._function.error(
                    f"{name!r} {problem}.{errors.did_you_mean(name, known)}"
                )

    def _read_shared(
        self, parameter: inspect.Parameter, hint: hints.Hint
    ) -> type:
        """Reads a parameter that people never see."""
        if parameter.name in self._listed or hint.option is not None:
            raise self._function.error(
                f"{parameter.name!r} is a shared value, so it cannot be an "
                "option too. Remove one of them."
            )
        return self._function.read_shared(parameter, hint)

    def _read_option(
        self, parameter: inspect.Parameter, hint: hints.Hint | None
    ) -> options_lib.Option[Any]:
        """Reads a parameter that people fill in."""
        name = parameter.name
        option = self._listed.get(name)
        if hint is not None:
            option = self._fit(name, hint, option or hint.option)
        if option is None:
            raise self._function.error(
                f"{name!r} has no type. Write a type, such as {name}: int, "
                "or list it in options=."
            )
        return self._complete(parameter, option, hint)

    def _fit(
        self,
        name: str,
        hint: hints.Hint,
        option: options_lib.Option[Any] | None,
    ) -> options_lib.Option[Any]:
        """Finds the option for a type, or checks the given one."""
        plain = self._find_plain(name, hint.base)
        if option is None:
            return plain
        if _ask(option) != _ask(plain):
            raise self._function.error(
                f"{name!r} is {hints.describe(hint.base)}, so its option "
                f"must be {_ask(plain)}, not {_ask(option)}."
            )
        if _has_choices(plain) and _has_choices(option):
            if not option.choices:
                return self._change(name, option, choices=plain.choices)
            allowed = {choice.value for choice in plain.choices}
            given = {choice.value for choice in option.choices}
            # Only a Literal has choices of its own.
            if allowed and given != allowed:
                raise self._function.error(
                    f"{name!r} has other choices in its option than in "
                    f"{hints.describe(hint.base)}."
                )
        return option

    def _find_plain(self, name: str, base: object) -> options_lib.Option[Any]:
        """Finds the option that a type alone stands for."""
        advice = (
            "Use str, int, float, bool, Literal, commands.UserId, "
            "commands.ChannelId, commands.RoleId, models.Member or "
            "models.Attachment."
        )
        if typing.get_origin(base) is Literal:
            values = typing.get_args(base)
            kinds: set[type] = {type(value) for value in values}
            if kinds in ({str}, {int}):
                return self._change(
                    name,
                    _PLAIN[kinds.pop()],
                    choices=options_lib.choices_from(values),
                )
            advice = "Use only text or only whole numbers in it."
        elif hints.is_class(base):
            if base in _PLAIN:
                return _PLAIN[base]
            advice = _INSTEAD.get(base) or advice + (
                " If the bot shares this value, write "
                f"shared.Shared[{hints.describe(base)}]."
            )
        raise self._function.error(
            f"{name!r} cannot have the type {hints.describe(base)}. {advice}"
        )

    def _complete(
        self,
        parameter: inspect.Parameter,
        option: options_lib.Option[Any],
        hint: hints.Hint | None,
    ) -> options_lib.Option[Any]:
        """Adds the default and the text that the function gives."""
        name = parameter.name
        changes: dict[str, object] = {}
        if not option.description:
            changes["description"] = self._texts.arguments.get(name, "")
        if parameter.default is not inspect.Parameter.empty:
            if option.default not in (msgspec.UNSET, parameter.default):
                raise self._function.error(
                    f"{name!r} has two defaults. Remove one of them."
                )
            changes["default"] = parameter.default
        elif hint is not None and hint.may_be_none and option.is_required:
            changes["default"] = None
        return self._change(name, option, **changes)

    def _change(
        self, name: str, option: options_lib.Option[Any], **changes: object
    ) -> options_lib.Option[Any]:
        """Makes a new option. A problem names the parameter."""
        try:
            return msgspec.structs.replace(option, **changes)
        except ValueError as error:
            raise self._function.error(f"{name!r} is wrong. {error}") from None


def _is_for_options(hint: hints.Hint) -> bool:
    """Whether only an option or a shared value can have this type."""
    return (
        hint.is_shared
        or typing.get_origin(hint.base) is Literal
        or (
            hints.is_class(hint.base)
            and (hint.base in _PLAIN or hint.base in _INSTEAD)
        )
    )


def _ask(option: options_lib.Option[Any]) -> str:
    """Returns how people ask for this kind of option."""
    # Discord knows no difference between a person and a member.
    if isinstance(option, options_lib.MemberOption):
        return "commands.member(...)"
    return f"commands.{option.kind.name.lower()}(...)"


def _has_choices(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChoiceOption[Any]]:
    """Whether this kind of option can have choices."""
    return isinstance(option, options_lib.ChoiceOption)
