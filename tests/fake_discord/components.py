"""Discord's rules for buttons, menus and forms.

They follow "Component Reference" and "Modal" in the documentation, and
the API description where that says more.
"""

from collections.abc import Iterator
import re
from typing import Any

type Json = dict[str, Any]
type Problems = Iterator[tuple[str, str]]
"""The place of each problem, and Discord's complaint."""

ROW, BUTTON, TEXT_MENU, TEXT_INPUT = 1, 2, 3, 4
MENU_LINE = 26
"""One line in an overflow menu. People click it like a button."""

TEXT, LABEL, UPLOAD, RADIO, CHECKBOX = 10, 18, 19, 21, 23
MENUS = {
    3: "options",
    5: "users",
    6: "roles",
    7: "mentionables",
    8: "channels",
}
FILE_TYPE = re.compile(r"image|video|audio|\..{1,15}")
FIELDS = {TEXT_INPUT, UPLOAD, RADIO, 22, CHECKBOX, 28, *MENUS}


def list_parts(parts: list[Json]) -> Iterator[Json]:
    """Returns every part, however deep it is."""
    for part in parts:
        yield part
        inner = [part.get("component"), part.get("accessory")]
        yield from list_parts([one for one in inner if one])
        yield from list_parts(part.get("components") or [])
        hidden = [*(part.get("items") or []), *(part.get("groups") or [])]
        for item in hidden:  # Titles that hide parts, and overflow menus.
            yield from list_parts(item.get("components") or [])


def find_message_problems(parts: list[Json]) -> Problems:
    """Checks the rows of a message, and what stands in them."""
    yield from _check_ids(parts)
    for number, row in enumerate(parts):
        place = f"components.{number}.components"
        inside = row.get("components") or []
        if row["type"] != ROW:
            continue
        kinds = [one["type"] for one in inside]
        if not 1 <= len(inside) <= 5:
            yield place, "Must be between 1 and 5 in length."
        if set(kinds) & set(MENUS) and len(kinds) > 1:
            yield place, "The specified component exceeds the maximum width"
        for part in inside:
            if part["type"] == BUTTON:
                yield from _check_button(place, part)
            elif part["type"] in MENUS:
                yield from _check_menu(place, part)


def find_form_problems(form: Json) -> Problems:
    """Checks a form."""
    yield from _measure("custom_id", form, "custom_id", 1, 100)
    yield from _measure("title", form, "title", 1, 45)
    parts = form.get("components") or []
    if not 1 <= len(parts) <= 5:
        yield "components", "Must be between 1 and 5 in length."
    yield from _check_ids(parts)
    for number, part in enumerate(parts):
        place = f"components.{number}"
        if part["type"] == TEXT:
            yield from _measure(place, part, "content", 1, 4000)
        elif part["type"] == LABEL:
            yield from _measure(place, part, "label", 1, 45)
            yield from _measure(place, part, "description", 1, 100)
            yield from _check_field(f"{place}.component", part["component"])
        else:
            yield f"{place}.type", "Value must be one of (10, 18)."


def _check_ids(parts: list[Json]) -> Problems:
    ids = [one["custom_id"] for one in list_parts(parts) if "custom_id" in one]
    if len(set(ids)) < len(ids):
        yield "components", "Component custom id cannot be duplicated"


def _check_button(place: str, button: Json) -> Problems:
    yield from _measure(place, button, "label", 0, 80)
    if button["style"] < 5:
        if "url" in button or "sku_id" in button:
            yield place, "This style cannot have a url or a sku_id"
        yield from _measure(place, button, "custom_id", 1, 100, needed=True)


def _check_menu(place: str, menu: Json) -> Problems:
    yield from _measure(place, menu, "custom_id", 1, 100, needed=True)
    yield from _measure(place, menu, "placeholder", 0, 150)
    yield from _check_count(place, menu, 25)
    if menu["type"] == TEXT_MENU:
        yield from _check_choices(place, menu["options"], 1, 25)


def _check_field(place: str, field: Json) -> Problems:
    """Checks what stands in a label."""
    kind = field["type"]
    if kind not in FIELDS:
        yield f"{place}.type", "This cannot stand in a label"
    if field.get("disabled"):
        yield f"{place}.disabled", "A modal cannot have disabled components"
    yield from _measure(place, field, "custom_id", 1, 100, needed=True)
    if kind in MENUS:
        yield from _check_menu(place, field)
    if kind == RADIO:
        yield from _check_choices(place, field["options"], 2, 10)
    if kind == UPLOAD:
        yield from _check_count(place, field, 10)
        kinds = field.get("file_types", [])
        if len(kinds) > 10 or len(set(kinds)) < len(kinds):
            yield f"{place}.file_types", "Must be 10 or fewer, all different"
        if not all(map(FILE_TYPE.fullmatch, kinds)):
            yield f"{place}.file_types", "Not a group and no ending with a dot"
    if kind == TEXT_INPUT:
        yield from _measure(place, field, "placeholder", 0, 100)
        yield from _measure(place, field, "value", 0, 4000)
        low, high = field.get("min_length", 0), field.get("max_length", 4000)
        if not (0 <= low <= high and 1 <= high <= 4000):
            yield place, "min_length and max_length do not fit"
        if "label" in field:
            yield place, "The label belongs to the Label component"
        if field["style"] not in {1, 2}:
            yield place, "Value must be one of (1, 2)."


def _check_count(place: str, part: Json, most: int) -> Problems:
    """Checks how many things someone can pick."""
    low, high = part.get("min_values", 1), part.get("max_values", 1)
    if not (0 <= low <= high and 1 <= high <= most):
        yield place, "min_values and max_values do not fit"
    if low == 0 and part.get("required", True):
        yield place, "min_values must be at least 1 if it is required"


def _check_choices(
    place: str, choices: list[Json], low: int, high: int
) -> Problems:
    if not low <= len(choices) <= high:
        yield place, f"Must be between {low} and {high} in length."
    if len({one["value"] for one in choices}) < len(choices):
        yield place, "The specified option value is already used"
    for one in choices:
        yield from _measure(place, one, "label", 1, 100, needed=True)
        yield from _measure(place, one, "value", 1, 100, needed=True)
        yield from _measure(place, one, "description", 0, 100)


def _measure(
    place: str,
    part: Json,
    name: str,
    low: int,
    high: int,
    *,
    needed: bool = False,
) -> Problems:
    text = part.get(name)
    if text is None and not needed and name not in {"title", "custom_id"}:
        return
    if not low <= len(text or "") <= high:
        yield f"{place}.{name}", f"Must be between {low} and {high} in length."
