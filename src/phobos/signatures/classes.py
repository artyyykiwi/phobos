"""Finds attributes in a class that somebody understood differently."""

from collections.abc import Iterator, Mapping
import dis
import functools
import inspect
import sys
import types
import typing
from typing import Any, Final

from phobos import callables
from phobos import models
from phobos import options as options_lib
from phobos.signatures import hints
from phobos.signatures import plain

if sys.version_info >= (3, 14):
    import annotationlib

_FROM_DISCORD: Final = frozenset[object](
    [
        *(models.User, models.Member, models.Channel, models.Role),
        *(models.Attachment, options_lib.UserId, options_lib.ChannelId),
        options_lib.RoleId,
    ]
)
"""With such a type and no value, it is most likely an option."""

_NOTHING: Final = object()
_IS_OWN: Final = (
    "If your own code reads it, begin its name with an underscore."
)


def find_lost_options(command: object) -> dict[str, str]:
    """Finds types in the class of a command where an option should be.

    In a class, only a value such as `commands.member("Whom")` makes an
    option. A type or an annotation makes none, and nobody would notice
    before somebody uses the command.

    An attribute is fine if its name begins with an underscore, or if
    `__init__` or another method sets it.

    Args:
        command: The object, after its `__init__`.

    Returns:
        What is wrong with each attribute, and what to write.
    """
    owner = type(command)
    found: dict[str, str] = {}
    for kind in _list_own(owner):
        annotations = _list_annotations(kind)
        for name in dict.fromkeys((*vars(kind), *annotations)):
            if name.startswith("_") or name in vars(command):
                continue
            value = inspect.getattr_static(owner, name, _NOTHING)
            if isinstance(value, options_lib.Option):
                continue
            problem = _check_value(name, value)
            if not problem and name in annotations:
                annotation = annotations[name]
                problem = _check_annotation(owner, name, annotation, value)
            if problem:
                found.setdefault(name, problem)
    return found


def is_read(usable: object, name: str) -> bool:
    """Whether the class of an object reads one of its own attributes.

    Then the name is no mistake, because its own code does something
    with the value. The code has to say `self.name`. The same name of
    another object, such as `member.permissions`, does not count.

    Args:
        usable: Such as a command or a button.
        name: The attribute.
    """
    return any(
        _reads(code, name, code.co_varnames[0])
        for kind in _list_own(type(usable))
        for member in vars(kind).values()
        # These two get no `self`.
        if not isinstance(member, staticmethod | functools.partial)
        for code in _list_codes(member)
        if code.co_argcount
    )


def _check_value(name: str, value: object) -> str:
    """Says what is wrong if a type stands behind the `=`."""
    if (option := hints.find_option(value)) is not None:
        return (
            f"{name!r} needs brackets. Write {name} = "
            f"{plain.write_option(option)}."
        )
    is_type = isinstance(value, (type, types.UnionType, typing.TypeAliasType))
    if not is_type and typing.get_origin(value) is None:
        return ""
    try:
        hint = hints.take_apart(value)
        option = hint.option or plain.find(hint.base)
    except ValueError as error:
        return f"{name!r} is wrong. {error}."
    if option is None or hint.is_shared:
        return ""
    return (
        f"{name!r} is a type and no option. Write {name} = "
        f"{_write(option, hint)}. {_IS_OWN}"
    )


def _check_annotation(
    owner: type, name: str, annotation: object, value: object
) -> str:
    """Says what is wrong if only the annotation asks for something."""
    try:
        hint = _read(owner, annotation)
        if hint is None or hint.is_shared:
            return ""
        option = hint.option or hints.find_option(hint.base)
        is_sure = option is not None
        option = option or plain.find(hint.base)
    except ValueError as error:
        return f"{name!r} is wrong. {error}."
    if option is None:
        return ""
    if not is_sure:
        looks_like_one = hint.texts or (
            value is _NOTHING and hint.base in _FROM_DISCORD
        )
        is_set = value is _NOTHING and _is_set(owner, name)
        if is_set or not looks_like_one:
            return ""
    return (
        f"{name!r} has only a type, and in a class this makes no option. "
        f"Write {name} = {_write(option, hint, value)}. {_IS_OWN}"
    )


def _write(
    option: options_lib.Option[Any],
    hint: hints.Hint,
    value: object = _NOTHING,
) -> str:
    """Writes the option that somebody meant."""
    if value is _NOTHING and hint.may_be_none:
        value = None
    more: tuple[str, ...] = ()
    if value is not _NOTHING and option.is_required:
        more = (f"default={value!r}",)
    return plain.write_option(option, *more, text="".join(hint.texts[:1]))


def _list_own(owner: type) -> list[type]:
    """Returns the classes that are not from Phobos."""
    return [
        kind
        for kind in owner.__mro__
        if kind is not object and not callables.is_from_phobos(kind)
    ]


def _list_annotations(kind: type) -> Mapping[str, object]:
    """Returns the annotations of one class, without inherited ones."""
    if sys.version_info >= (3, 14):
        # A name in there may exist only for type checkers.
        return annotationlib.get_annotations(
            kind, format=annotationlib.Format.FORWARDREF
        )
    return inspect.get_annotations(kind)


def _read(owner: type, annotation: object) -> hints.Hint | None:
    """Takes an annotation apart, if Python knows all names in it.

    Raises:
        ValueError: The option in it is written the wrong way.
    """

    def holder() -> None:
        """Carries one annotation."""

    holder.__annotations__ = {"it": annotation}
    module = sys.modules.get(owner.__module__)
    try:
        known = typing.get_type_hints(
            holder,
            vars(module) if module else {},
            dict(vars(owner)),
            include_extras=True,
        )
    except Exception:  # An annotation can be any code.
        return None
    return hints.take_apart(known["it"])


def _is_set(owner: type, name: str) -> bool:
    """Whether a method of the class gives an attribute its value."""
    return any(
        _sets(code, name)
        for kind in _list_own(owner)
        for member in vars(kind).values()
        for code in _list_codes(member)
    )


def _sets(code: types.CodeType, name: str) -> bool:
    """Whether some code has a line such as `self.name = ...`."""
    return any(
        line.opname == "STORE_ATTR" and line.argval == name
        for line in dis.get_instructions(code)
    ) or any(
        _sets(inside, name)
        for inside in code.co_consts
        if isinstance(inside, types.CodeType)
    )


def _reads(code: types.CodeType, name: str, owner: str) -> bool:
    """Whether some code has `self.name` in it.

    Args:
        code: A method, or a function inside one.
        name: The attribute.
        owner: How the method calls its `self`.
    """
    loaded: str | None = None
    for line in dis.get_instructions(code):
        is_ours = loaded == owner
        if is_ours and line.opname == "LOAD_ATTR" and line.argval == name:
            return True
        loaded = None
        if line.opname.startswith(("LOAD_FAST", "LOAD_DEREF")):
            # Newer Pythons load two variables in one step.
            is_pair = isinstance(line.argval, tuple)
            loaded = line.argval[-1] if is_pair else line.argval
    return any(
        _reads(inside, name, owner)
        for inside in code.co_consts
        if isinstance(inside, types.CodeType)
    )


def _list_codes(member: object) -> Iterator[types.CodeType]:
    """Finds the code of a method, a property or what is around one."""
    parts = [
        getattr(member, word, None)
        for word in ("__func__", "fget", "fset", "func")
    ]
    for part in (member, *parts):
        if callable(part):
            code = getattr(inspect.unwrap(part), "__code__", None)
            if isinstance(code, types.CodeType):
                yield code
