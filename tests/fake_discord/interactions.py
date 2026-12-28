"""People who use commands, buttons and chat, and Discord's rules."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
import dataclasses
import itertools
import re
import time
import typing
from typing import Any

from fake_discord import components as components_lib

if typing.TYPE_CHECKING:
    from fake_discord import rest

type Json = dict[str, Any]

COMMAND, COMPONENT, TYPING, FORM = 2, 3, 4, 5
"""What someone did."""

EPHEMERAL = 1 << 6
LOADING = 1 << 7
DEADLINE = 3.0
"""Seconds for the first answer."""

# Which first answers fit, from "Interaction Callback Type".
_ANSWERS = {
    COMMAND: {4, 5, 9, 12},
    COMPONENT: {4, 5, 6, 7, 9, 12},
    TYPING: {8},
    FORM: {4, 5, 6, 7, 12},
}
_MOST = {1: 100, 2: 15, 3: 15}
"""How many commands of each kind an app can have."""

_WITH_CHOICES = {3, 4, 10}
_TARGETS = {2: "users", 3: "messages"}

# Python has no \p{L}, and \w is close to letters, digits and `_`.
_NAME = re.compile(r"[-\w\u02bc\u0900-\u097f\u0e00-\u0e7f]{1,32}")


@dataclasses.dataclass
class FakeInteraction:
    """What the server remembers of one use."""

    kind: int
    message: Json | None = None
    """The message with the button."""

    at: float = dataclasses.field(default_factory=time.monotonic)

    def find_problem(self, answer: Json) -> tuple[int, int, str] | None:
        """Returns the status, code and text that refuse this answer."""
        if time.monotonic() > self.at + DEADLINE:
            return 404, 10062, "Unknown interaction"
        kind, data = answer["type"], answer.get("data") or {}
        needs_message = kind in {6, 7} and self.message is None
        if kind not in _ANSWERS[self.kind] or needs_message:
            return 400, 50035, f"type {kind} does not fit"
        if kind == 5 and data.get("flags", 0) & ~EPHEMERAL:
            return 400, 50035, "Only EPHEMERAL is valid here"
        if kind == 8:
            choices = data["choices"]
            if len(choices) > 25 or list(_check_choices("", choices)):
                return 400, 50035, "Wrong choices"
        return None


class FakePerson:
    """Someone who can use only what the bot has uploaded, and write."""

    _numbers = itertools.count(1000)

    def __init__(
        self,
        discord: "rest.FakeREST",
        *,
        name: str = "ada",
        guild_id: int | None = 20,
        channel_id: int = 5,
        permissions: int = 0,
    ) -> None:
        self._discord = discord
        self.id = next(self._numbers)
        self.name = name
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.permissions = permissions
        self.tokens: list[str] = []

    @property
    def user(self) -> Json:
        return {"id": str(self.id), "username": self.name}

    def use(self, path: str, **values: object) -> Json:
        """Runs a slash command, such as `music play`.

        Returns:
            The data of the event that the bot receives.
        """
        return self._send(COMMAND, self._fill(path, values))

    def type(
        self, path: str, option: str, text: str, **values: object
    ) -> Json:
        """Writes into an option that has suggestions."""
        return self._send(
            TYPING, self._fill(path, values | {option: text}, typing=option)
        )

    def right_click(
        self, name: str, kind: int, target: Json, *, member: Json | None = None
    ) -> Json:
        """Uses a command from the menu of a person or a message.

        Args:
            name: What the person sees in the menu.
            kind: 2 for a person, 3 for a message.
            target: The data of what they click on.
            member: What the server knows about a person. Without it,
                they are not there.
        """
        command = self._find(self._discord.commands, name, kind)
        resolved = {_TARGETS[kind]: {target["id"]: target}}
        if member is not None:
            resolved["members"] = {target["id"]: member}
        return self._send(
            COMMAND,
            {
                "id": "1",
                "name": command["name"],
                "type": kind,
                "target_id": target["id"],
                "resolved": resolved,
            },
        )

    def click(
        self,
        custom_id: str,
        message: Json,
        kind: int = components_lib.BUTTON,
    ) -> Json:
        """Clicks a button on a message."""
        data = {"custom_id": custom_id, "component_type": kind}
        return self._send(COMPONENT, data, message=message)

    def press(self, label: str, message: Json) -> Json:
        """Clicks the button with this text, if it is not grey.

        It can also be a line in an overflow menu.
        """
        kinds = {components_lib.BUTTON, components_lib.MENU_LINE}
        for part in components_lib.list_parts(message["components"]):
            if part["type"] in kinds and part.get("label") == label:
                assert not part.get("disabled"), f"{label!r} is grey"
                return self.click(part["custom_id"], message, part["type"])
        raise AssertionError(f"The message has no button {label!r}")

    def pick(self, message: Json, *picked: object) -> Json:
        """Picks from the only menu of a message.

        Args:
            message: The message with the menu.
            *picked: The texts that the person sees, or the data of
                people, roles and channels.
        """
        (menu,) = [
            part
            for part in components_lib.list_parts(message["components"])
            if part["type"] in components_lib.MENUS
        ]
        kind = menu["type"]
        data = {"custom_id": menu["custom_id"], "component_type": kind}
        answer, resolved = _choose(menu, picked)
        if kind != components_lib.TEXT_MENU:
            data["resolved"] = resolved
        return self._send(COMPONENT, data | answer, message=message)

    def fill(self, **values: object) -> Json:
        """Fills in the form that is open, and sends it.

        Args:
            **values: What the person enters, by the `custom_id` of the
                field. The app refuses what does not fit. What stood
                there from the start stays if the person does nothing.
        """
        form = self.answer
        assert form["type"] == 9, "No form is open"
        data = form["data"]
        parts, resolved = [], {}
        for number, part in enumerate(data["components"]):
            sent = {"type": part["type"], "id": number * 2 + 1}
            if field := part.get("component"):
                name = field["custom_id"]
                answer, found = _enter(
                    field, values.pop(name, _find_filled(field))
                )
                sent["component"] = {
                    "type": field["type"],
                    "id": number * 2 + 2,
                    "custom_id": name,
                } | answer
                for kind, objects in found.items():
                    resolved.setdefault(kind, {}).update(objects)
            parts.append(sent)
        assert not values, f"The form has no {set(values)}"
        sent = {"custom_id": data["custom_id"], "components": parts}
        if resolved:
            sent["resolved"] = resolved
        before = self._discord.interactions[self.tokens[-1]]
        return self._send(FORM, sent, message=before.message)

    def write(self, text: str, *, files: Sequence[str] = ()) -> Json:
        """Writes a message into the channel.

        Returns:
            The data of the event that the bot receives.
        """
        event = self._discord.post(self.channel_id, self.user, text, files)
        if self.guild_id is None:
            return event
        return event | {
            "guild_id": str(self.guild_id),
            "member": {"roles": []},
        }

    @property
    def answer(self) -> Json:
        """The first answer to what the person did last."""
        return self._discord.answers[self.tokens[-1]]

    def _send(self, kind: int, data: Json, *, message: Json | None = None):
        number = str(next(self._numbers))
        token = f"token-{number}"
        self.tokens.append(token)
        self._discord.interactions[token] = FakeInteraction(kind, message)
        event = {
            "id": number,
            "application_id": "9",
            "type": kind,
            "token": token,
            "version": 1,
            "data": data,
            "channel_id": str(self.channel_id),
            "channel": {"id": str(self.channel_id), "type": 0},
            "app_permissions": "442368",
            "locale": "en-US",
            "entitlements": [],
            "attachment_size_limit": 20971520,
        }
        if message is not None:
            event["message"] = message
        if self.guild_id is None:
            return event | {"user": self.user, "context": 1}
        return event | {
            "guild_id": str(self.guild_id),
            "guild": {"id": str(self.guild_id), "features": []},
            "member": {
                "user": self.user,
                "permissions": str(self.permissions),
                "roles": [],
            },
            "context": 0,
        }

    def _fill(
        self, path: str, values: Mapping[str, object], typing: str = ""
    ) -> Json:
        """Builds the data of a slash command from what was uploaded."""
        first, *names = path.split()
        command = self._find(self._discord.commands, first, 1)
        data: Json = {"id": "1", "name": first, "type": 1}
        place = data
        for name in names:
            command = self._find(command["options"], name, 1, 2)
            inner = {"name": name, "type": command["type"]}
            place["options"] = [inner]
            place = inner
        known = {one["name"]: one for one in command.get("options", [])}
        assert not {1, 2} & {one["type"] for one in known.values()}, (
            f"/{path} is a group"
        )
        assert set(values) <= set(known), f"/{path} has only {set(known)}"
        for name, option in known.items():
            assert name in values or typing or not option.get("required"), (
                f"/{path} needs {name}"
            )
        place["options"] = [
            {"name": name, "type": known[name]["type"], "value": value}
            | ({"focused": True} if name == typing else {})
            for name, value in values.items()
        ]
        files = [one for one in place["options"] if one["type"] == 11]
        # `resolved` is optional. The documentation of discord.py says
        # that Discord does not send it while someone types.
        if files and not typing:
            data["resolved"] = {
                "attachments": {
                    one["value"]: {"id": one["value"], "filename": "a.png"}
                    for one in files
                }
            }
        people = [
            str(one["value"]) for one in place["options"] if one["type"] == 6
        ]
        if people and not typing:
            data["resolved"] = data.get("resolved", {}) | {
                "users": {
                    number: {"id": number, "username": f"person{number}"}
                    for number in people
                },
                # Discord leaves out who is not in the server.
                "members": {
                    number: {"roles": [], "joined_at": None}
                    for number in people
                    if self.guild_id is not None
                },
            }
        for one in place["options"]:
            if one["type"] in (7, 8) and not typing:
                kind = "channels" if one["type"] == 7 else "roles"
                found = data.setdefault("resolved", {}).setdefault(kind, {})
                key = str(one["value"])
                found[key] = self._resolve(kind, int(key))
        return data

    def _resolve(self, kind: str, number: int) -> Json:
        """Returns a channel or a role, as Discord sends it."""
        if kind == "roles":
            known = self._discord.roles
            assert self.guild_id is not None, "There are no roles here"
            return known.get(
                (self.guild_id, number), {"id": str(number), "name": "role"}
            )
        # Discord sends only some fields, and what this person may do.
        place = self._discord.places.get(
            number, {"id": str(number), "type": 0, "name": "a"}
        )
        allowed = self._discord.permissions.get((number, self.id), 1 << 10)
        return place | {"permissions": str(allowed)}

    @staticmethod
    def _find(commands: list[Json], name: str, *kinds: int) -> Json:
        for command in commands:
            if command["name"] == name and command["type"] in kinds:
                return command
        raise AssertionError(f"Discord shows no {name!r}")


def _choose(menu: Json, picked: Iterable[object]) -> tuple[Json, Json]:
    """Returns the values of a menu, and the objects behind them."""
    picked = list(picked)
    low, high = menu.get("min_values", 1), menu.get("max_values", 1)
    assert low <= len(picked) <= high, f"Pick {low} to {high}"
    if menu["type"] == components_lib.TEXT_MENU:
        known = {one["label"]: one["value"] for one in menu["options"]}
        return {"values": [known[label] for label in picked]}, {}
    resolved: Json = {}
    for one in picked:
        kind = components_lib.MENUS[menu["type"]]
        if kind == "mentionables":
            kind = "users" if "username" in one else "roles"
        resolved.setdefault(kind, {})[one["id"]] = one
    return {"values": [one["id"] for one in picked]}, resolved


def _find_filled(field: Json) -> object:
    """Returns what stands in a field from the start."""
    if field["type"] == components_lib.TEXT_MENU:
        return [one["label"] for one in field["options"] if one.get("default")]
    return field.get("value", field.get("default"))


def _enter(field: Json, value: Any) -> tuple[Json, Json]:
    """Returns what the app sends for one field of a form."""
    kind = field["type"]
    empty = value in (None, "", [])
    if kind == components_lib.CHECKBOX:
        return {"value": bool(value)}, {}
    assert not (empty and field.get("required", True)), "It is required"
    if kind == components_lib.TEXT_INPUT:
        text = value or ""
        low, high = field.get("min_length", 0), field.get("max_length", 4000)
        assert empty or low <= len(text) <= high, "The length does not fit"
        return {"value": text}, {}
    if kind == components_lib.UPLOAD:
        names = value or []
        assert empty or field.get("min_values", 1) <= len(names)
        assert len(names) <= field.get("max_values", 1), "Too many files"
        files = {
            str(7000 + number): {"id": str(7000 + number), "filename": name}
            for number, name in enumerate(names)
        }
        return {"values": list(files)}, {"attachments": files}
    assert kind in components_lib.MENUS, f"Nobody taught me type {kind}"
    if empty:
        return {"values": []}, {}
    return _choose(field, value if isinstance(value, list) else [value])


def find_problems(commands: list[Json]) -> Iterator[tuple[str, str]]:
    """Follows "Application Command Structure" and the limits near it.

    Yields:
        The place of each problem, and Discord's complaint.
    """
    keys = [(one.get("type", 1), one.get("name")) for one in commands]
    if len(set(keys)) < len(keys):
        yield "name", "Application command names must be unique"
    for kind, most in _MOST.items():
        if [one for one, _ in keys].count(kind) > most:
            yield "commands", f"Maximum number of commands reached ({most})"
    for number, command in enumerate(commands):
        place = f"{number}"
        if command.get("type", 1) == 1:
            yield from _check_texts(place, command)
            yield from _check_options(place, command.get("options", []), 2)
            if _measure(command) > 8000:
                yield place, "Command exceeds maximum size (8000)"
            continue
        if not 1 <= len(command["name"]) <= 32:
            yield f"{place}.name", "Must be between 1 and 32 in length."
        # The command that opens an activity has a description.
        if command["type"] == 4:
            continue
        if command.get("description") or command.get("options"):
            yield f"{place}.description", "Context menus cannot have this"


def _check_texts(place: str, thing: Json) -> Iterator[tuple[str, str]]:
    name = thing.get("name", "")
    if not _NAME.fullmatch(name) or name != name.lower():
        yield f"{place}.name", "String value did not match validation regex."
    if not 1 <= len(thing.get("description") or "") <= 100:
        yield f"{place}.description", "Must be between 1 and 100 in length."


def _check_options(
    place: str, options: list[Json], deeper: int
) -> Iterator[tuple[str, str]]:
    """Checks options. `deeper` says which kinds of groups may follow."""
    if len(options) > 25:
        yield f"{place}.options", "Must be 25 or fewer in length."
    names = [option["name"] for option in options]
    if len(set(names)) < len(names):
        yield f"{place}.options", "Option names must be unique"
    required = [bool(option.get("required")) for option in options]
    if required != sorted(required, reverse=True):
        yield f"{place}.options", "Required options must be placed first"
    if len({option["type"] in {1, 2} for option in options}) > 1:
        yield f"{place}.options", "Sub-commands cannot stand beside options"
    for number, option in enumerate(options):
        inside = f"{place}.options.{number}"
        kind = option["type"]
        yield from _check_texts(inside, option)
        if kind in {1, 2}:
            if kind > deeper:
                yield inside, "Sub-command option type not valid here"
            inner = option.get("options", [])
            yield from _check_options(inside, inner, kind - 1)
            if kind == 2 and any(one["type"] != 1 for one in inner):
                yield inside, "A group can hold only sub-commands"
            continue
        yield from _check_input(inside, option)


def _check_input(place: str, option: Json) -> Iterator[tuple[str, str]]:
    """Checks an option that takes a value."""
    kind = option["type"]
    choices = option.get("choices", [])
    if (choices or "autocomplete" in option) and kind not in _WITH_CHOICES:
        yield place, "This type cannot have choices"
    if choices and option.get("autocomplete"):
        yield place, "autocomplete and choices exclude each other"
    if len(choices) > 25:
        yield place, "Must be 25 or fewer in length."
    yield from _check_choices(place, choices)
    if {"min_value", "max_value"} & set(option) and kind not in {4, 10}:
        yield place, "Only numbers have a smallest and a largest value"
    if {"min_length", "max_length"} & set(option) and kind != 3:
        yield place, "Only text has a length"
    low, high = option.get("min_length", 0), option.get("max_length", 6000)
    if not (0 <= low <= 6000 and 1 <= high <= 6000 and low <= high):
        yield place, "The length must be between 0 and 6000"
    if "channel_types" in option and kind != 7:
        yield place, "Only a channel has channel_types"
    if "file_types" in option:
        if kind != 11 or len(option["file_types"]) > 10:
            yield place, "Only a file has up to 10 file_types"
        for each in option["file_types"]:
            if not re.fullmatch(r"image|video|audio|\..{1,15}", each):
                yield place, "This is no type of file"


def _check_choices(
    place: str, choices: list[Json]
) -> Iterator[tuple[str, str]]:
    for choice in choices:
        if not 1 <= len(choice["name"]) <= 100:
            yield f"{place}.choices", "Must be between 1 and 100 in length."
        if len(str(choice["value"])) > 100:
            yield f"{place}.choices", "Must be 100 or fewer in length."


def _measure(thing: Json) -> int:
    """Counts what "Slash Commands" says about 8000 characters."""
    return (
        len(thing["name"])
        + len(thing["description"])
        + sum(
            len(choice["name"]) + len(str(choice["value"]))
            for choice in thing.get("choices", [])
        )
        + sum(map(_measure, thing.get("options", [])))
    )
