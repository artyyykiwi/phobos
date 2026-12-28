"""Every method of every model makes the right call of `RESTClient`.

Each option exists twice, there and here. These tests compare both, so
nobody can add, rename or change one of them on one side only.
"""

import ast
from collections.abc import Callable, Iterator, Sequence
import datetime
import importlib
import inspect
import itertools
import sys
import types
import typing
from typing import Any

import msgspec
import pytest

from models import recorder
from models import samples
from phobos import events
from phobos import layouts
from phobos import models
from phobos import restful


def list_methods() -> Iterator[tuple[str, Callable[..., Any], type]]:
    """Yields each method that asks Discord, with one class that has it."""
    seen = set[object]()
    for part in (models, events):
        for name in part.__all__:
            kind = getattr(part, name)
            if not isinstance(kind, type):
                continue
            for _, method in inspect.getmembers(kind, inspect.isfunction):
                if (
                    issubclass(kind, models.Connected)
                    and issubclass(kind, msgspec.Struct)
                    and method.__name__[0] != "_"
                    and method not in seen
                    and (
                        inspect.iscoroutinefunction(method)
                        or "AsyncGenerator" in str(inspect.signature(method))
                    )
                ):
                    seen.add(method)
                    yield f"{name}.{method.__name__}", method, kind


# What does more than one call, and the file with its tests.
WITH_OWN_TESTS = {
    "Attachment.save": "test_files.py",
    "Channel.change_permissions": "test_channel_permissions.py",
    "Channel.purge": "test_cleaning.py",
}

METHODS = [
    pytest.param(name, method, kind, id=name)
    for name, method, kind in list_methods()
    if name not in WITH_OWN_TESTS
]

# What has another name here than in `RESTClient`, and why.
RENAMED: dict[str, dict[str, str]] = {
    # An overwrite is a role or a person. Nobody guesses that.
    "Channel.set_permissions": {"overwrite_id": "target"},
    "Channel.remove_permissions": {"overwrite_id": "target"},
    # The channel itself is the one with the news.
    "Channel.follow": {"webhook_channel_id": "destination"},
    # A field of a member there, and what the method is about here.
    "Member.timeout": {"communication_disabled_until": "until"},
}

IN_PRIVATE: dict[str, str] = {
    "reply_to": "There is nothing to reply to.",
    "stickers": "They belong to a server.",
    "tts": "`Channel.send` has it.",
}

# Options of `RESTClient` that the method does not have, and why.
LEFT_OUT: dict[str, dict[str, str]] = {
    "Message.respond": {"reply_to": "That is `reply`."},
    "MentionedUser.send": IN_PRIVATE,
    "Member.send": IN_PRIVATE,
    "Member.move_to": dict.fromkeys(
        (
            "nick",
            "roles",
            "mute",
            "deaf",
            "communication_disabled_until",
            "flags",
        ),
        "It only moves someone. `edit` can do the rest.",
    ),
    "Member.timeout": dict.fromkeys(
        ("nick", "roles", "mute", "deaf", "channel_id", "flags"),
        "It only stops someone. `edit` can do the rest.",
    ),
}

# Options that `RESTClient` does not have, and why.
ADDED: dict[str, dict[str, str]] = {
    "Channel.fetch_archived_threads": {"private": "Picks one of two calls."},
}

# What has another type or default here, and why.
DIFFERENT: dict[str, dict[str, str]] = {
    "Channel.set_permissions": {"type": "An object says what it is."},
    "Member.move_to": {"channel": "The method is about nothing else."},
    "Member.timeout": {"until": "It can also be how long it lasts."},
    "Message.clear_reactions": {"emoji": "Without it, all of them go."},
    "Message.remove_reaction": {"user": "Without it, it is the bot's own."},
}


class Values:
    """Something to pass in for each parameter of a method."""

    def __init__(self, method: Callable[..., Any]) -> None:
        self._numbers = itertools.count(1000)
        self.hints = read_hints(method)
        self.returns = self.hints.pop("return")
        self.given = {
            name: self._make(name, hint) for name, hint in self.hints.items()
        }

    def find(self, value: object) -> str | None:
        """Returns the parameter that this value was given for."""
        for name, given in self.given.items():
            if value is given or (value == given and value is not True):
                return name
        return None

    def _make(self, name: str, hint: object) -> object:
        """Makes a value that no other parameter has."""
        parts = list_parts(hint)
        if datetime.datetime in parts:
            day = datetime.timedelta(days=next(self._numbers))
            return datetime.datetime(2020, 1, 1, tzinfo=datetime.UTC) + day
        if any(typing.get_origin(part) is Sequence for part in parts):
            return [next(self._numbers), next(self._numbers)]
        if int in parts:
            return next(self._numbers)
        if str in parts:
            return f"a-{name}-of-its-own"
        return Something()


class Something:
    """A value that nothing but itself is equal to."""


def read_hints(function: Callable[..., Any]) -> dict[str, Any]:
    """Returns the types, also of names that only type checkers see."""
    module = sys.modules[function.__module__]
    names = dict(vars(module))
    for node in ast.walk(ast.parse(inspect.getsource(module))):
        if isinstance(node, ast.ImportFrom):
            path = node.module or ""
            for alias in node.names if path.startswith("phobos") else ():
                found = importlib.import_module(f"{path}.{alias.name}")
                names[alias.asname or alias.name] = found
    return spread(typing.get_type_hints(function, names))


def spread(hints: dict[str, Any]) -> dict[str, Any]:
    """Lists the parts of a message one by one, and not as `**parts`."""
    hint = hints.pop("parts", None)
    names = typing.get_type_hints(*typing.get_args(hint)) if hint else {}
    return hints | names


def read_defaults(function: Callable[..., Any]) -> dict[str, object]:
    """Returns each parameter with its default, the parts too."""
    parameters = dict(inspect.signature(function).parameters)
    parts = parameters.pop("parts", None)
    names = models.MessageParts.__optional_keys__ if parts else ()
    return {
        name: parameter.default for name, parameter in parameters.items()
    } | dict.fromkeys(names, "A part has none.")


def list_parts(hint: Any) -> list[Any]:
    """Splits a union into its members, also behind the name `Maybe`."""
    if typing.get_origin(hint) is models.Maybe:
        return [msgspec.UnsetType, *list_parts(typing.get_args(hint)[0])]
    if isinstance(hint, types.UnionType) or (
        typing.get_origin(hint) is typing.Union
    ):
        return [
            part for one in typing.get_args(hint) for part in list_parts(one)
        ]
    return [hint]


def simplify(hint: Any) -> set[Any]:
    """Returns the type as REST has it.

    There, only an ID or a name can stand for an object. And a message
    or a file has the class of a part that models may not know.
    """
    parts = list_parts(hint)
    has_id = int in parts or str in parts
    simple = set[Any]()
    for part in parts:
        if typing.get_origin(part) is Sequence:
            (inner,) = typing.get_args(part)
            simple.add((Sequence, *sorted(map(str, simplify(inner)))))
        elif part in (layouts.Message, layouts.Embed):
            simple.add(models.Draft)
        elif part is layouts.File:
            simple.add(models.Upload)
        elif not has_id or not is_thing(part):
            simple.add(part)
    return simple


def is_thing(part: object) -> bool:
    """Whether this is an object from Discord, and no message to send."""
    return (
        isinstance(part, type)
        and issubclass(part, models.Model)
        and not issubclass(part, models.Draft)
    )


class Traced(msgspec.Struct):
    """What a method did with everything that somebody gave to it."""

    call: Callable[..., Any]
    """The method of `RESTClient`."""

    pairs: dict[str, str]
    """Each parameter of the call, and the one that it comes from."""

    missing: list[str]
    """The parameters of the call that got nothing."""

    values: Values
    result: Any
    client: recorder.Recorder


async def trace(method: Callable[..., Any], kind: type) -> Traced:
    """Calls a method with a value of its own for each parameter."""
    client = recorder.Recorder()
    channel = samples.build(models.Channel, client)
    wanted = Something()

    def answer(name: str) -> object:
        # `User.send` first asks where to write.
        return channel if name == "open_direct_message" else wanted

    is_one = inspect.iscoroutinefunction(method)
    client.answer = answer if is_one else [wanted]
    values = Values(method)
    places = [
        name
        for name, parameter in inspect.signature(method).parameters.items()
        if parameter.kind is parameter.POSITIONAL_OR_KEYWORD
        and name in values.given
    ]
    positions = [values.given[name] for name in places]
    keywords = {
        name: value
        for name, value in values.given.items()
        if name not in places
    }

    answered = method(samples.build(kind, client), *positions, **keywords)
    result = await answered if is_one else [one async for one in answered]

    name, arguments, options = client.calls[-1]
    call = getattr(restful.RESTClient, name)
    defaults = read_defaults(call)
    bound = inspect.signature(call).bind(None, *arguments, **options).arguments
    bound |= bound.pop("parts", {})
    pairs = dict[str, str]()
    missing = [name for name in list(defaults)[1:] if name not in bound]
    for parameter, value in list(bound.items())[1:]:
        source = values.find(value)
        default = defaults[parameter]
        if source is None and value is default:
            missing.append(parameter)
        elif source is None:
            # Only an ID or a code can come from the object itself.
            assert parameter in samples.OWN_IDS[value]
        else:
            pairs[parameter] = source
    if is_one and values.returns is not type(None):
        assert result in (wanted, channel)
    if not is_one:
        assert result == [wanted]
    return Traced(
        call=call,
        pairs=pairs,
        missing=missing,
        values=values,
        result=result,
        client=client,
    )


@pytest.mark.parametrize(("name", "method", "kind"), METHODS)
async def test_a_method_passes_on_every_option(name, method, kind) -> None:
    traced = await trace(method, kind)

    where = f"RESTClient.{traced.call.__name__}"
    assert set(traced.missing) == set(LEFT_OUT.get(name, ())), (
        f"{where} has options that {name} does not pass on. Add them, or "
        "say in LEFT_OUT why not."
    )
    lost = set(traced.values.given) - set(traced.pairs.values())
    assert lost == set(ADDED.get(name, ())), f"{name} passes on too little."
    for parameter, source in traced.pairs.items():
        same = RENAMED.get(name, {}).get(parameter, source)
        assert same == source
        if parameter not in RENAMED.get(name, {}):
            short = parameter.removesuffix("_id")
            assert source in (
                parameter,
                short,
                parameter.removesuffix("_ids") + "s",
            ), f"{source} of {name} went into {parameter} of {where}"


@pytest.mark.parametrize(("name", "method", "kind"), METHODS)
async def test_an_option_has_the_type_and_the_default_of_the_call(
    name, method, kind
) -> None:
    traced = await trace(method, kind)

    here = read_defaults(method)
    there = read_defaults(traced.call)
    hints = read_hints(traced.call)
    for parameter, source in traced.pairs.items():
        if source in DIFFERENT.get(name, {}):
            continue
        assert here[source] == there[parameter], source
        ours = simplify(traced.values.hints[source])
        assert ours == simplify(hints[parameter]), source


def test_every_call_that_models_know_is_used() -> None:
    # `ModelCalls` is what somebody has to write for a client of his own.
    source = "".join(
        inspect.getsource(module)
        for name, module in sys.modules.items()
        if name.startswith("phobos.models.")
    )

    assert [
        name for name in recorder.NAMES if f"client.{name}(" not in source
    ] == []
