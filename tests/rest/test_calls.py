"""Every REST method sends what Discord's API description asks for."""

import base64
import collections
from collections.abc import AsyncIterator, Iterator, Sequence
import contextlib
import datetime
import inspect
import json
import pathlib
import types
import typing
from typing import Any

import msgspec
import pytest

from fake_discord import rest as fake_rest
from phobos import layouts
from phobos import models
from phobos import permissions
from phobos import restful
from phobos.restful import base
from phobos.restful import client as client_lib
from rest import discord_schemas
from rest import helpers

ONLY_IN_DOCUMENTATION = {
    "delete_application_identity",
    "get_application_identities_by_external_id",
    "get_application_identities_by_user_id",
    "get_application_identity_profile",
    "list_skus",
    "update_application_identity_profile",
}
"""The API description has no such calls. `test_rest_methods` has."""

WRITTEN_DIFFERENTLY = {
    "create_answer",
    "delete_answer",
    "delete_message",
    "edit_answer",
    "edit_message",
    "fetch_permissions",
    "history",
    "messages_around",
    "open_direct_message",
    "react",
    "send",
    "send_follow_up",
    "set_commands",
    "show_typing",
    "start_forum_thread",
    "start_thread",
}
"""They take a message or answer a person, so they are in `client` and
in `sending`.
"""

OPTIONS_ONLY_IN_DOCUMENTATION = {
    ("create_channel_invite", "target_users_file"),
    ("create_global_application_command", "nsfw"),
    ("create_guild_application_command", "nsfw"),
    ("create_guild_channel", "flags"),
    ("edit_global_application_command", "nsfw"),
    ("edit_guild_application_command", "nsfw"),
}
"""The API description forgot these. `test_rest_methods` tries them."""

FILES = collections.defaultdict(
    lambda: discord_schemas.PICTURE, {"sound": b"OggS and more"}
)
"""What goes into each field for a file. Only one is no picture."""

BOXES = {
    "get_channel_role_permissions": "permissions",
    "get_guild_member_permissions": "permissions",
    "get_guild_role_permissions": "permissions",
    "list_application_emojis": "items",
    "list_guild_soundboard_sounds": "items",
    "list_sticker_packs": "sticker_packs",
}
"""Where Discord puts the answer. The methods take it out."""

TEXTS = {("edit_current_application", "description")}
"""The API description wants an object here. The documentation wants
text, which is also what comes back.
"""

SHORT = {
    ("create_guild_role", "color"),
    ("modify_guild_role", "color"),
}
"""Discord has replaced these fields. Here they are a short way to fill in
the new one, and `test_values.py` has their tests.
"""

GROUPS = [
    group
    for group in vars(client_lib).values()
    if isinstance(group, types.ModuleType)
    and group.__name__.startswith("phobos.restful.methods.")
]
FUNCTIONS: dict[str, Any] = {
    name: function
    for group in GROUPS
    for kind in vars(group).values()
    if isinstance(kind, type) and issubclass(kind, base.Caller)
    for name, function in vars(kind).items()
    if inspect.isfunction(function)
}
METHODS = {
    name: function
    for name, function in FUNCTIONS.items()
    if inspect.iscoroutinefunction(function)
}
LISTS = {
    name: METHODS.get(f"get_{name}") or METHODS[f"list_{name}"]
    for name in FUNCTIONS.keys() - METHODS.keys()
}
"""The methods for `async for`, and the call that each of them repeats."""

PERSON_CALLS: dict[str, discord_schemas.Schema] = json.loads(
    pathlib.Path(__file__).with_name("discord_calls.json").read_bytes()
)["person_calls"]
"""What each method of a `PersonClient` must send."""

PERSON_METHODS: dict[str, Any] = {
    name: function
    for name, function in vars(restful.PersonClient).items()
    if inspect.iscoroutinefunction(function)
    and not name.startswith("_")
    and name != "get_access_token"  # It makes no call.
}
# A bot and a person have some methods with the same name.
ALL_CALLS = discord_schemas.CALLS | {
    f"person.{name}": call for name, call in PERSON_CALLS.items()
}
ALL_METHODS = METHODS | {
    f"person.{name}": function for name, function in PERSON_METHODS.items()
}


def cases() -> list[Any]:
    """Lists each method and each form of its data.

    Each comes with nothing but what it needs, with all options, and
    with each option alone. The last one shows when a method writes the
    value of one option into another.
    """
    return [
        pytest.param(name, form, extra, id=f"{name}-{number}-{extra}")
        for name, call in ALL_CALLS.items()
        for number, form in enumerate(discord_schemas.forms(call["body"]))
        # A form for another method needs what this one does not have.
        if not {*form.get("required", ())} & {*call["skipped"]}
        for extra in ("nothing", "everything", *find_options(name, call, form))
    ]


def find_options(
    name: str, call: discord_schemas.Schema, form: discord_schemas.Schema
) -> list[str]:
    """Lists the options that a call does not need."""
    fields = [place["name"] for place in call["parameters"]]
    fields += discord_schemas.fields(form)
    known = inspect.signature(ALL_METHODS[name]).parameters
    return [
        option
        for field in fields
        if (option := call["names"].get(field, field)) in known
        and known[option].default is msgspec.UNSET
        and field not in form.get("required", ())
    ]


@pytest.fixture
async def discord() -> AsyncIterator[fake_rest.FakeREST]:
    async with fake_rest.FakeREST() as server:
        yield server


def test_the_client_has_a_method_for_every_call() -> None:
    documented = {*discord_schemas.CALLS, *ONLY_IN_DOCUMENTATION}

    assert set(METHODS) == documented
    for name, function in FUNCTIONS.items():
        # Another method with the same name would hide this one.
        assert getattr(restful.RESTClient, name) is function


def test_the_client_has_every_method_that_somebody_wrote() -> None:
    # `test_restful.py` has the tests of these.
    for name in WRITTEN_DIFFERENTLY:
        assert callable(getattr(restful.RESTClient, name))
        assert name not in METHODS


def test_a_person_has_a_method_for_every_call() -> None:
    assert PERSON_METHODS.keys() == PERSON_CALLS.keys()


def make_client(
    discord: fake_rest.FakeREST, name: str
) -> restful.RESTClient | restful.PersonClient:
    """Makes the client that has this method."""
    if name in METHODS:
        return restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    helpers.allow(discord, "ada")
    return restful.PersonClient("ada", url=discord.url)


@pytest.mark.parametrize(("name", "form", "extra"), cases())
async def test_a_call_is_what_discord_describes(
    discord, name: str, form: discord_schemas.Schema, extra: str
) -> None:
    """Calls a method with right values and reads what arrives."""
    call = ALL_CALLS[name]
    method = ALL_METHODS[name]
    wanted = Wanted(call, form, method, extra)
    annotation = typing.get_type_hints(method)["return"]
    answer = make_answer(annotation)
    discord.reply_next({BOXES[name]: answer} if name in BOXES else answer)

    has_reason = "reason" in typing.get_type_hints(method)
    options = wanted.options | ({"reason": "spam"} if has_reason else {})

    async with make_client(discord, name) as client:
        call_it = getattr(client, method.__name__)
        result = await call_it(*wanted.path, **options)

    (sent,) = discord.calls
    assert sent.headers.get("X-Audit-Log-Reason") == options.get("reason")
    verb, _, address = call["route"].partition(" ")
    for part in wanted.path_texts:
        address = address.replace(part, wanted.path_texts[part])
    assert (sent.method, sent.path) == (verb, address)
    assert sorted(sent.pairs) == sorted(write_query(wanted.query))
    body = read_body(sent)
    assert_contains(body, wanted.body)
    if isinstance(body, dict):
        assert body.keys() == wanted.body.keys()
    if body is not None:
        for problem in discord_schemas.problems(body, form):
            field = problem.partition(":")[0].removeprefix(".")
            assert (name, field) in TEXTS, problem
    expected = read_answer(answer, annotation)
    assert result == expected
    # A person is equal to the same person. Here, every field counts.
    assert models.encode(result) == models.encode(expected)


@pytest.mark.parametrize("name", sorted(LISTS))
async def test_a_long_list_goes_on_where_a_page_ended(
    discord, name: str
) -> None:
    """Reads two pages, and looks at how the second one was asked for."""
    call = discord_schemas.CALLS[LISTS[name].__name__]
    query = {p["name"]: p["schema"] for p in call["parameters"]}
    size = discord_schemas.resolve(query["limit"])["maximum"]
    (item,) = typing.get_args(typing.get_type_hints(FUNCTIONS[name])["return"])
    page = typing.get_type_hints(LISTS[name])["return"]
    has_id = "id" in item.__struct_fields__
    # Every list finds something here to go on from.
    items = [
        make_answer(item)
        | ({"id": str(number)} if has_id else {"user_id": str(number)})
        | {"user": {"id": str(number), "username": "x"}}
        | {"pinned_at": discord_schemas.MOMENT}
        | {"thread_metadata": {"archive_timestamp": discord_schemas.MOMENT}}
        for number in range(1, size + 1)
    ]
    if typing.get_origin(page) is list:
        discord.reply_next(items, [])
    else:
        (place,) = [
            field.encode_name
            for field in msgspec.structs.fields(page)
            if item in typing.get_args(field.type)
        ]
        discord.reply_next({place: items, "has_more": True}, {place: []})

    client = restful.RESTClient(fake_rest.TOKEN, url=discord.url)
    async with client:
        method = getattr(client, name)
        path = [
            "cat" if parameter.annotation is str else 7
            for parameter in inspect.signature(method).parameters.values()
            if parameter.kind is parameter.POSITIONAL_OR_KEYWORD
        ]
        needed = {"user_id": 9} if name == "sku_subscriptions" else {}
        found = [one async for one in method(*path, **needed)]

    assert len(found) == size
    assert all(isinstance(one, item) for one in found)
    first, second = (sent.query for sent in discord.calls)
    assert first["limit"] == second["limit"] == str(size)
    # The first page of a list by ID starts at 0, and others have no
    # start.
    ((option, start),) = set(second.items()) - set(first.items())
    assert first.get(option, "0") == "0"
    kinds = flatten(typing.get_type_hints(LISTS[name])[option])
    assert start == (
        discord_schemas.MOMENT if datetime.datetime in kinds else str(size)
    )


def test_a_method_takes_none_only_where_discord_takes_null() -> None:
    for name, call in ALL_CALLS.items():
        hints = typing.get_type_hints(ALL_METHODS[name])
        forms = discord_schemas.forms(call["body"])
        for option, annotation in hints.items():
            if option in {"reason", "return"}:
                continue
            if type(None) not in flatten(annotation):
                continue
            fields = [
                discord_schemas.fields(form)[field]
                for form in forms
                for field in discord_schemas.fields(form)
                if call["names"].get(field, field) == option
            ]
            if (name, option) in OPTIONS_ONLY_IN_DOCUMENTATION:
                continue
            assert fields, f"{name}: {option}"
            assert not all(
                list(discord_schemas.problems(None, field)) for field in fields
            ), f"{name}: {option}"


def test_the_description_has_all_options_but_a_few() -> None:
    unknown = set()
    for name, call in ALL_CALLS.items():
        places = [place["name"] for place in call["parameters"]]
        forms = discord_schemas.forms(call["body"])
        for form in forms:
            places += discord_schemas.fields(form)
        known = {call["names"].get(field, field) for field in places}
        options = {
            option.name
            for option in inspect.signature(
                ALL_METHODS[name]
            ).parameters.values()
            if option.kind is option.KEYWORD_ONLY and option.name != "reason"
        }
        # The data of a few calls is one list, which has no name.
        if places == [p["name"] for p in call["parameters"]] and call["body"]:
            options -= {*list(options)[:1]}
        unknown |= {(name, option) for option in options - known}

    assert unknown == OPTIONS_ONLY_IN_DOCUMENTATION


class Wanted:
    """What a test gives to a method, and what must arrive."""

    def __init__(
        self,
        call: discord_schemas.Schema,
        form: discord_schemas.Schema,
        method: Any,
        extra: str,
    ) -> None:
        self._hints = typing.get_type_hints(method)
        self._samples = discord_schemas.Samples()
        self._full = extra == "everything"
        self._extra = extra
        self._method = method.__name__
        self._names: dict[str, str] = call["names"]
        self._skipped: list[str] = call["skipped"]
        self._must: list[str] = form.get("required", [])
        parameters = inspect.signature(method).parameters
        self.path: list[Any] = []
        self.path_texts: dict[str, str] = {}
        self.options: dict[str, Any] = {}
        self.query: dict[str, Any] = {}
        self.body: Any = {} if form else None
        known = [
            name
            for name, parameter in parameters.items()
            if parameter.kind is parameter.POSITIONAL_OR_KEYWORD
        ][1:]
        places = [p for p in call["parameters"] if p["in"] == "path"]
        for name, place in zip(known, places, strict=True):
            value = self._samples.make(place["schema"], full=self._full)
            self.path.append(self._make(self._hints[name], value))
            self.path_texts[f"{{{place['name']}}}"] = str(value)
        self._needed = {
            name
            for name, parameter in parameters.items()
            if parameter.default is parameter.empty and name != "self"
        } - {*known}
        for place in call["parameters"]:
            if place["in"] == "query":
                self._add(self.query, place["name"], place["schema"])
        fields = discord_schemas.fields(form)
        for name, schema in fields.items():
            self._add(self.body, name, schema)
        if form and not fields:
            self._add_whole(form)
        missing = self._needed - self.options.keys()
        assert not missing, f"Discord did not describe {missing}"

    def _add(self, place: dict[str, Any], field: str, schema: Any) -> None:
        name = self._names.get(field, field)
        if field in self._skipped:
            is_short = (self._method, field) in SHORT
            assert name not in self._hints or is_short
            return
        # Here the method must have the option, or this raises.
        annotation = self._hints[name]
        is_needed = name in self._needed or field in self._must
        if is_needed or self._full or name == self._extra:
            value = self._make_other(schema, place)
            if (self._method, field) in TEXTS:
                value = "x"
            types_ = flatten(annotation)
            if Sequence[int] in types_ and isinstance(value, str):
                # Discord takes both forms, and each fits its place.
                value = "1,2" if place is self.query else ["1", "2"]
            if bytes in types_:
                value = write_file(FILES[field])
            place[field] = value
            self.options[name] = self._make(annotation, value)

    def _add_whole(self, form: discord_schemas.Schema) -> None:
        """The data of a few calls is one list or one mapping."""
        if not self._needed:
            self.body = None
            return
        (name,) = self._needed
        self.body = self._samples.make(form, full=self._full)
        self.options[name] = self._make(self._hints[name], self.body)

    def _make_other(self, schema: Any, place: dict[str, Any]) -> Any:
        """Makes a value that no other option has, if there is one."""
        for _ in range(5):
            value = self._samples.make(schema, full=self._full)
            if value not in place.values():
                break
        return value

    def _make(self, annotation: Any, value: Any) -> Any:
        """Turns JSON into what a person would give."""
        kinds = flatten(annotation)
        if layouts.File in kinds:
            return layouts.File(name="x.csv", data=value.encode())
        if bytes in kinds:
            return base64.b64decode(value.partition(",")[2])
        if int in kinds and isinstance(value, str):
            return int(value)
        if Sequence[int] in kinds and isinstance(value, str):
            return [int(one) for one in value.split(",")]
        if Sequence[int] in kinds and isinstance(value[0], str):
            return [int(one) for one in value]
        for kind in list(kinds):
            # msgspec cannot choose between two classes in a list, or
            # between text and times in a mapping.
            *before, item = typing.get_args(kind) or [None]
            if typing.get_origin(item) is types.UnionType:
                kinds.remove(kind)
                outer: Any = typing.get_origin(kind)
                kinds |= {
                    outer[(*before, one)] for one in typing.get_args(item)
                }
        found: list[Any] = []
        for kind in kinds - {msgspec.UnsetType, type(None)}:
            with contextlib.suppress(msgspec.ValidationError):
                found.append(models.convert(value, kind))
        assert found, f"{value!r} fits none of {kinds}"
        # The class that keeps the most is the right one.
        return max(found, key=lambda one: len(models.encode(one)))


def write_file(data: bytes) -> str:
    kind = "image/png" if data is discord_schemas.PICTURE else "audio/ogg"
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def write_query(query: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Writes a query the way that Discord reads it."""
    for name, value in query.items():
        for one in value if isinstance(value, list) else [value]:
            yield name, str(one).lower() if isinstance(one, bool) else str(one)


def read_body(sent: fake_rest.Call) -> Any:
    """Returns the data, also from a form."""
    if sent.is_form:
        files = {name: file.data.decode() for name, file in sent.files.items()}
        return sent.fields | files
    return sent.json


def assert_contains(sent: Any, wanted: Any) -> None:
    """Checks that everything from the test arrived."""
    if isinstance(sent, dict) and isinstance(wanted, dict):
        missing = wanted.keys() - sent.keys()
        # An option of a command is optional unless it says more.
        assert not missing or (missing, wanted["required"]) == (
            {"required"},
            False,
        )
        for name in wanted.keys() - missing:
            assert_contains(sent[name], wanted[name])
    elif isinstance(sent, list) and isinstance(wanted, list):
        assert len(sent) == len(wanted)
        for one, other in zip(sent, wanted, strict=True):
            assert_contains(one, other)
    elif isinstance(sent, str) and wanted == discord_schemas.MOMENT:
        moment = datetime.datetime.fromisoformat(wanted)
        assert datetime.datetime.fromisoformat(sent) == moment
    else:
        assert sent == wanted


def flatten(annotation: Any) -> set[Any]:
    """Finds the types in `Maybe[int | None]`."""
    if isinstance(annotation, typing.TypeAliasType):
        return flatten(annotation.__value__)
    origin = typing.get_origin(annotation)
    if isinstance(origin, typing.TypeAliasType):
        (inner,) = typing.get_args(annotation)
        return flatten(inner)
    if origin in {typing.Union, types.UnionType}:
        return set().union(*map(flatten, typing.get_args(annotation)))
    return {annotation}


def make_answer(annotation: Any) -> Any:
    """Makes the smallest answer that a method can read."""
    if annotation is type(None):
        return None
    if annotation is bytes:
        return b"a picture"
    if annotation is permissions.Permissions:
        return "8"
    kind = next(iter(typing.get_args(annotation)), annotation)
    if typing.get_origin(annotation) is list:
        return [make_answer(kind)]
    if typing.get_origin(annotation) is dict:
        return {make_value(kind): 1}
    needed = [
        field.name for field in msgspec.structs.fields(kind) if field.required
    ]
    hints = typing.get_type_hints(kind)
    encoded = {f.name: f.encode_name for f in msgspec.structs.fields(kind)}
    return {encoded[name]: make_value(hints[name]) for name in needed}


def read_answer(answer: Any, annotation: Any) -> Any:
    """Turns an answer into what the method must return."""
    if answer is None or isinstance(answer, bytes):
        return answer
    if typing.get_origin(annotation) is types.UnionType:
        annotation = typing.get_args(annotation)[0]
    return models.convert(answer, annotation)


def make_value(annotation: Any) -> Any:
    """Makes a value for a field that an object must have."""
    for value in ("1", 1, True, [], {}, discord_schemas.MOMENT):
        try:
            models.convert(value, annotation)
        except msgspec.ValidationError:
            continue
        return value
    return make_answer(annotation)
