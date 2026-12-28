"""Finds out what a function asks for."""

from collections.abc import Mapping, Sequence
import inspect
import typing
from typing import Any, Literal, Protocol, TypeGuard

import msgspec

from phobos import errors
from phobos import options as options_lib
from phobos.signatures import advice
from phobos.signatures import docstrings
from phobos.signatures import functions
from phobos.signatures import hints
from phobos.signatures import plain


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


class Parameter(msgspec.Struct, frozen=True, kw_only=True):
    """What a function says about one parameter."""

    name: str
    type: object
    """Its type, such as `Sequence[str]`. `object` if it has none."""

    is_shared: bool
    """Whether its type is `shared.Shared[...]`."""

    is_required: bool
    """Whether a call without it fails."""


class HandlerSignature(Signature, frozen=True, kw_only=True):
    """What an event handler asks for."""

    takes: tuple[type, ...]
    """The classes of the last given parameter, such as the event.

    `object` means that it takes anything.
    """

    def accepts(self, kind: type) -> bool:
        """Whether the function can be called with such an object."""
        return accepts(self.takes, kind)


def accepts(takes: Sequence[type], kind: type) -> bool:
    """Whether a parameter with one of these classes takes an object.

    Args:
        takes: The classes of the parameter.
        kind: The class of the object.
    """
    # Nobody can compare a protocol without an object in the hand. And
    # `Sequence` stands in no `__mro__` of a list.
    return any(
        each in kind.__mro__
        or Protocol in each.__mro__
        or (kind is list and issubclass(list, each))
        for each in takes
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
    return HandlerSignature(
        name=opened.name,
        shared=read_needs(opened, after, named),
        takes=opened.read_classes(before[-1]),
    )


def read_parameters(
    function: functions.Function, *, given: int = 1
) -> tuple[Parameter, ...]:
    """Lists the parameters of a function, and asks for nothing more.

    The type of the first one, the context, may exist only for type
    checkers.

    Args:
        function: An `async def`.
        given: How many parameters Phobos fills before all others. With
            0, every type must exist, because there is no context.

    Raises:
        errors.SignatureError: This is no such function, or a name in a
            type does not exist.
    """
    opened = functions.OpenFunction(function)
    found: list[Parameter] = []
    for each in opened.parameters:
        hint = opened.read_hint(each, may_be_hidden=len(found) < given)
        found.append(
            Parameter(
                name=each.name,
                type=object if hint is None else hint.base,
                is_shared=hint is not None and hint.is_shared,
                is_required=functions.is_required(each),
            )
        )
    return tuple(found)


def read_needs(
    opened: functions.OpenFunction,
    after: Sequence[inspect.Parameter],
    named: Mapping[str, object],
) -> dict[str, type]:
    """Reads what stands after the values that come by position.

    Args:
        opened: The function.
        after: These parameters.
        named: The types of the values that come by their name.

    Returns:
        The type of each shared value, by parameter.

    Raises:
        errors.SignatureError: Nothing fills one of them.
    """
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
            if hint is not None and not _is_same(hint.base, wanted):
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
    return needs


def _is_same(hint: object, wanted: object) -> bool:
    """Whether a parameter has the right type for a value.

    For a list, people can also write `Sequence`.
    """
    return hint == wanted or (
        typing.get_origin(wanted) is list
        and typing.get_origin(hint) is Sequence
        and typing.get_args(hint) == typing.get_args(wanted)
    )


def takes_text_first(function: functions.Function) -> bool | None:
    """Whether the first parameter of a function is a text.

    Args:
        function: An `async def`.

    Returns:
        `None` if it can be anything, for example without a type. A type
        that exists only for type checkers is no text.

    Raises:
        errors.SignatureError: This is no such function.
    """
    opened = functions.OpenFunction(function)
    (first, *_), _ = opened.split(1)
    hint = opened.read_hint(first, may_be_hidden=True)
    if hint is None:
        is_free = first.annotation is inspect.Parameter.empty
        return None if is_free else False
    try:
        kinds = hints.list_classes(hint.base)
    except ValueError:
        return None  # Such as a Literal, which is nobody's context.
    return None if object in kinds else str in kinds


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
        for value in (parameter.default, hint and hint.base):
            if (misplaced := hints.find_option(value)) is not None:
                raise self._function.error(
                    advice.explain_place(
                        name,
                        misplaced,
                        is_default=value is parameter.default,
                    )
                )
        option = self._listed.get(name)
        text = self._find_text(name, option, hint)
        if hint is not None:
            option = self._fit(name, hint, option or hint.option)
        if option is None:
            raise self._function.error(
                f"{name!r} has no type. Write a type, such as {name}: int, "
                "or list it in options=."
            )
        is_plain = name not in self._listed and not (hint and hint.option)
        option = self._complete(parameter, option, hint, text)
        if hint is not None and hint.limits:
            raise self._function.error(
                advice.explain_limit(
                    name,
                    hint.limits[0],
                    option,
                    base=hint.base,
                    is_plain=is_plain,
                )
            )
        return option

    def _find_text(
        self,
        name: str,
        listed: options_lib.Option[Any] | None,
        hint: hints.Hint | None,
    ) -> str:
        """Finds what people read, outside of the option object."""
        in_docstring = self._texts.arguments.get(name, "")
        if hint is None or not hint.texts:
            return in_docstring
        text, *others = hint.texts
        problem = ""
        if others:
            problem = "two texts in Annotated. Remove one of them"
        elif listed is not None or hint.option is not None:
            problem = (
                "a text beside its option. Write the text into the brackets "
                "of the option"
            )
        elif in_docstring:
            problem = (
                "a text in Annotated and another one in the docstring. "
                "Remove one of them"
            )
        if problem:
            raise self._function.error(f"{name!r} has {problem}.")
        return text

    def _fit(
        self,
        name: str,
        hint: hints.Hint,
        option: options_lib.Option[Any] | None,
    ) -> options_lib.Option[Any]:
        """Finds the option for a type, or checks the given one."""
        usual = self._find_plain(name, hint.base)
        if option is None:
            return usual
        given_maker, maker = map(plain.name_maker, (option, usual))
        if given_maker != maker:
            raise self._function.error(
                f"{name!r} is {hints.describe(hint.base)}, so its option "
                f"must be {maker}(...), not {given_maker}(...)."
            )
        if _has_choices(usual) and _has_choices(option):
            if not option.choices:
                return self._change(name, option, choices=usual.choices)
            allowed = {choice.value for choice in usual.choices}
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
        try:
            option = plain.find(base)
        except ValueError as error:
            raise self._function.error(f"{name!r} is wrong. {error}") from None
        if option is not None:
            return option
        help_text = (
            "Use str, int, float, bool, Literal, datetime.timedelta, "
            "models.Member, models.User, models.Channel, models.Role, "
            "models.Attachment, or only the ID with commands.UserId, "
            "commands.ChannelId or commands.RoleId."
        )
        if typing.get_origin(base) is Literal:
            help_text = "Use only text or only whole numbers in it."
        elif hints.is_class(base):
            help_text += (
                " If the bot shares this value, write "
                f"shared.Shared[{hints.describe(base)}]."
            )
        raise self._function.error(
            f"{name!r} cannot have the type {hints.describe(base)}. "
            f"{help_text}"
        )

    def _complete(
        self,
        parameter: inspect.Parameter,
        option: options_lib.Option[Any],
        hint: hints.Hint | None,
        text: str,
    ) -> options_lib.Option[Any]:
        """Adds the default and the text that the function gives."""
        name = parameter.name
        changes: dict[str, object] = {}
        if not option.description:
            changes["description"] = text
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
        or (hints.is_class(hint.base) and hint.base in plain.OPTIONS)
    )


def _has_choices(
    option: options_lib.Option[Any],
) -> TypeGuard[options_lib.ChoiceOption[Any]]:
    """Whether this kind of option can have choices."""
    return isinstance(option, options_lib.ChoiceOption)
