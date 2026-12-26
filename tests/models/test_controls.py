"""Buttons, menus and forms, commands, and what people do with them."""

from collections.abc import Iterator
from typing import Any

import msgspec
import pytest

from phobos import errors
from phobos import models
from phobos import permissions

MEDIA = models.Media(url="attachment://cat.png")
STRANGE = {"type": 99, "color": "red", "inside": [{"type": 98}, None]}


class LoudButton(models.Button, frozen=True, kw_only=True):
    """Someone's own class, made before the first message arrives."""


def read[T](value: object, kind: type[T]) -> T:
    return models.decode(msgspec.json.encode(value), kind)


def load(value: object) -> models.Component:
    return read(value, models.Component)


def sent(value: object) -> Any:
    """Returns the JSON that Discord would get."""
    return msgspec.json.decode(models.encode(value))


def find_nulls(value: Any, path: str = "") -> Iterator[str]:
    """Yields the way to every `null` in some JSON."""
    if value is None:
        yield path
    elif isinstance(value, dict):
        for name, inner in value.items():
            yield from find_nulls(inner, f"{path}.{name}")
    elif isinstance(value, list):
        for number, inner in enumerate(value):
            yield from find_nulls(inner, f"{path}.{number}")


# Each one is as empty as it can be, with everything that Discord wants
# to see in any case. An empty text is a mistake, but Discord can name it.
SMALLEST = [
    (models.ActionRow(), {"type": 1, "components": []}),
    (models.Button(), {"type": 2, "style": 2}),
    (models.StringSelect(), {"type": 3, "custom_id": "", "options": []}),
    (models.TextInput(), {"type": 4, "custom_id": "", "style": 1}),
    (models.UserSelect(), {"type": 5, "custom_id": ""}),
    (models.RoleSelect(), {"type": 6, "custom_id": ""}),
    (models.MentionableSelect(), {"type": 7, "custom_id": ""}),
    (models.ChannelSelect(), {"type": 8, "custom_id": ""}),
    (
        models.Section(accessory=models.Thumbnail(media=MEDIA)),
        {
            "type": 9,
            "components": [],
            "accessory": {"type": 11, "media": {"url": MEDIA.url}},
        },
    ),
    (models.TextDisplay(), {"type": 10, "content": ""}),
    (
        models.Thumbnail(media=models.Media()),
        {"type": 11, "media": {"url": ""}},
    ),
    (models.MediaGallery(), {"type": 12, "items": []}),
    (models.File(file=MEDIA), {"type": 13, "file": {"url": MEDIA.url}}),
    (models.Separator(), {"type": 14}),
    (models.Container(), {"type": 17, "components": []}),
    (
        models.Label(component=models.Checkbox()),
        {"type": 18, "label": "", "component": {"type": 23, "custom_id": ""}},
    ),
    (models.FileUpload(), {"type": 19, "custom_id": ""}),
    (models.RadioGroup(), {"type": 21, "custom_id": "", "options": []}),
    (models.CheckboxGroup(), {"type": 22, "custom_id": "", "options": []}),
    (models.Checkbox(), {"type": 23, "custom_id": ""}),
    (models.Collapsible(), {"type": 24, "items": []}),
    (models.OverflowMenu(), {"type": 25, "groups": []}),
    (models.MenuActionItem(), {"type": 26, "label": ""}),
    (models.ColorPicker(), {"type": 28, "custom_id": ""}),
]
SMALLEST_PARTS = [
    (models.CheckboxGroupOption(), {"value": "", "label": ""}),
    (models.CollapsibleItem(), {"label": "", "components": []}),
    (models.MediaGalleryItem(media=MEDIA), {"media": {"url": MEDIA.url}}),
    (models.OverflowMenuGroup(), {"components": []}),
    (models.RadioGroupOption(), {"value": "", "label": ""}),
    (models.SelectOption(), {"value": "", "label": ""}),
    (
        models.SelectDefaultValue(
            id=models.Snowflake(5), type=models.SelectDefaultValueType.ROLE
        ),
        {"id": "5", "type": "role"},
    ),
]


def test_every_kind_of_component_has_a_class() -> None:
    found = {component.type for component, _ in SMALLEST}

    assert found == set(models.ComponentType)


@pytest.mark.parametrize(("component", "wanted"), SMALLEST)
def test_a_component_sends_what_discord_needs_and_comes_back(
    component: models.Component, wanted: dict[str, object]
) -> None:
    assert sent(component) == wanted
    assert load(wanted) == component
    assert component.type == wanted["type"]


@pytest.mark.parametrize(("part", "wanted"), SMALLEST_PARTS)
def test_a_part_of_a_component_sends_what_discord_needs(
    part: models.Model, wanted: dict[str, object]
) -> None:
    assert sent(part) == wanted
    assert read(wanted, type(part)) == part


def test_what_discord_filled_in_goes_back_without_nulls() -> None:
    media = {
        "id": "1",
        "url": "https://x.y/cat.png",
        "proxy_url": "https://y.z/cat.png",
        "height": None,
        "width": None,
        "placeholder": None,
        "content_type": None,
        "flags": 0,
    }
    raw = {
        "type": 17,
        "id": 1,
        "accent_color": None,
        "spoiler": False,
        "components": [
            {"type": 13, "id": 2, "file": media, "name": None, "size": None},
            {
                "type": 12,
                "id": 3,
                "items": [
                    {"media": media, "description": None, "spoiler": True}
                ],
            },
            {
                "type": 1,
                "id": 4,
                "components": [
                    {"type": 2, "id": 5, "style": 5, "url": "x", "label": "y"}
                ],
            },
        ],
    }

    again = sent(load(raw))

    assert not list(find_nulls(again))
    assert [part["id"] for part in again["components"]] == [2, 3, 4]
    assert load(again) == load(raw)


@pytest.mark.parametrize(
    "around",
    [
        lambda one: {"type": 1, "components": [one]},
        lambda one: {"type": 9, "components": [one], "accessory": one},
        lambda one: {"type": 17, "components": [one]},
        lambda one: {"type": 18, "label": "x", "component": one},
        lambda one: {
            "type": 24,
            "items": [{"label": "x", "components": [one]}],
        },
        lambda one: {"type": 25, "groups": [{"components": [one]}]},
    ],
    ids=["row", "section", "box", "label", "collapsible", "overflow"],
)
def test_an_unknown_component_survives_in_every_place(around: Any) -> None:
    raw = {"type": 17, "components": [around(STRANGE)]}

    assert sent(load(raw)) == raw


@pytest.mark.parametrize("raw", [{}, {"type": None}, {"type": "SelectMenu"}])
def test_a_component_without_a_known_number_is_unknown(
    raw: dict[str, object],
) -> None:
    component = load(raw)

    assert isinstance(component, models.UnknownComponent)
    assert component.type == 0
    assert sent(component) == raw


def test_the_same_unknown_component_is_equal() -> None:
    first, again = load(STRANGE), load(STRANGE)

    assert first == again
    assert hash(first) == hash(again)
    assert first != load(STRANGE | {"another": 1})
    assert first != load({"type": 2})


def test_a_class_that_extends_a_button_does_not_replace_it() -> None:
    assert type(load({"type": 2, "style": 1})) is models.Button


def test_menus_have_one_base() -> None:
    raw = {"type": 8, "custom_id": "x", "channel_types": [0, 99]}
    menu = load(raw)

    assert isinstance(menu, models.SelectMenu)
    assert isinstance(menu, models.ChannelSelect)
    assert menu.channel_types == (models.ChannelType.GUILD_TEXT, 99)
    assert (menu.min_values, menu.max_values) == (1, 1)
    assert not isinstance(load({"type": 25}), models.SelectMenu)


def test_a_small_answer_is_not_the_same_as_a_missing_one() -> None:
    menu = models.StringSelect(min_values=0, required=False)
    picker = models.ColorPicker(default=0x000000)

    assert sent(menu)["min_values"] == 0
    assert sent(menu)["required"] is False
    assert sent(picker)["default"] == 0


@pytest.mark.parametrize(
    "answer", ["5", "5.5", "true", "null", "", 5, 5.5, True, False, None]
)
def test_an_answer_keeps_its_type(answer: object) -> None:
    raw = {"name": "x", "type": 3, "value": answer}
    value = read(raw, models.CommandInput).value

    assert value == answer
    assert type(value) is type(answer)


def test_a_form_gives_every_field_by_its_name() -> None:
    data = read(
        {
            "custom_id": "team",
            "components": [
                {"type": 10, "id": 1},
                label(2, {"type": 4, "custom_id": "name", "value": "12"}),
                label(4, {"type": 23, "custom_id": "public", "value": True}),
                label(6, {"type": 28, "custom_id": "main", "value": 0}),
                label(8, {"type": 28, "custom_id": "other", "value": None}),
                label(10, {"type": 5, "custom_id": "who", "values": ["7"]}),
            ],
            "resolved": {"users": {"7": {"id": "7", "username": "ada"}}},
        },
        models.InteractionData,
    )

    assert {name: part.value for name, part in data.fields.items()} == {
        "name": "12",
        "public": True,
        "main": 0,
        "other": None,
        "who": None,
    }
    who = data.fields["who"]
    assert who.type is models.ComponentType.USER_SELECT
    assert who.values == ("7",)
    assert data.resolved.users[models.Snowflake(7)].username == "ada"


def test_a_field_that_is_newer_than_phobos_does_not_lose_the_form() -> None:
    new = {"type": 99, "custom_id": "place", "value": {"x": 1}}
    data = read(
        {"components": [label(1, new), label(3, {"type": 23, "value": True})]},
        models.InteractionData,
    )

    assert data.fields["place"].value == {"x": 1}
    assert data.fields["place"].type == 99
    assert data.components[1].component is not None
    assert data.components[1].component.value is True


def test_a_form_with_rows_still_works() -> None:
    field = {"type": 4, "id": 2, "custom_id": "name", "value": "Ada"}
    data = read(
        {"components": [{"type": 1, "id": 1, "components": [field]}]},
        models.InteractionData,
    )

    assert data.fields["name"].value == "Ada"


def test_a_click_has_a_small_number_and_a_command_has_an_id() -> None:
    click = read(
        {"id": 2, "component_type": 26, "custom_id": "edit"},
        models.InteractionData,
    )
    command = read(
        {"id": "771825006014889984", "name": "x", "type": 1},
        models.InteractionData,
    )

    assert click.id == 2
    assert click.component_type is models.ComponentType.MENU_ACTION_ITEM
    assert click.type is None
    assert command.id == 771825006014889984
    assert command.type is models.CommandType.CHAT_INPUT
    assert command.component_type is None


def test_a_command_sends_only_what_it_says() -> None:
    command = models.ApplicationCommand(
        name="dice",
        description="Roll",
        options=(
            models.CommandOption(
                type=models.OptionType.INTEGER,
                name="sides",
                description="How many",
                choices=(models.CommandChoice(name="six", value=6),),
            ),
        ),
    )

    assert sent(command) == {
        "type": 1,
        "name": "dice",
        "description": "Roll",
        "options": [
            {
                "type": 4,
                "name": "sides",
                "description": "How many",
                "choices": [{"name": "six", "value": 6}],
            }
        ],
    }


def test_nobody_and_everybody_are_different_permissions() -> None:
    everybody = models.ApplicationCommand(name="x")
    nobody = models.ApplicationCommand(
        name="x", default_member_permissions=permissions.Permissions(0)
    )
    raw = {"name": "x", "default_member_permissions": None}

    assert "default_member_permissions" not in sent(everybody)
    assert sent(nobody)["default_member_permissions"] == 0
    assert read(raw, models.ApplicationCommand) == everybody
    assert read(
        raw | {"default_member_permissions": "0"}, models.ApplicationCommand
    ).default_member_permissions == permissions.Permissions(0)


def test_a_command_speaks_languages_that_phobos_does_not_know() -> None:
    names = {"de": "würfel", "tlh": "Qujmey"}
    command = read(
        {"name": "dice", "name_localizations": names},
        models.ApplicationCommand,
    )

    assert command.name_localizations is not None
    assert command.name_localizations[models.Locale.GERMAN] == "würfel"
    assert sent(command)["name_localizations"] == names


def test_limits_of_whole_numbers_stay_whole() -> None:
    raw = {"type": 4, "name": "x", "description": "x", "min_value": 5}
    option = read(raw, models.CommandOption)

    assert models.encode(option.min_value) == b"5"
    assert read(raw | {"max_value": 0.5}, models.CommandOption).max_value == (
        0.5
    )


@pytest.mark.parametrize(
    ("raw", "mention"),
    [
        ({"id": "5", "name": "dice"}, "</dice:5>"),
        ({"id": "5", "name": "dice", "type": 1}, "</dice:5>"),
        ({"name": "dice"}, None),
        ({"id": "5", "name": "High Five", "type": 2}, None),
        ({"id": "5", "name": "launch", "type": 4}, None),
    ],
)
def test_only_a_known_slash_command_can_be_mentioned(
    raw: dict[str, object], mention: str | None
) -> None:
    assert read(raw, models.ApplicationCommand).mention == mention


def test_permissions_of_a_command_or_of_all_commands() -> None:
    one = {"id": "1", "application_id": "9", "guild_id": "3"}
    denied = {"id": "2", "type": 3, "permission": False}
    rights = read(
        one | {"permissions": [denied]},
        models.GuildApplicationCommandPermissions,
    )
    of_the_app = read(
        one | {"id": "9"}, models.GuildApplicationCommandPermissions
    )

    assert not rights.is_for_all_commands
    assert of_the_app.is_for_all_commands
    assert rights.permissions[0].type is (
        models.ApplicationCommandPermissionType.CHANNEL
    )
    # Nothing may be left out here, also not a "no".
    assert sent(rights)["permissions"] == [denied]


def test_an_answer_tells_what_it_made() -> None:
    message = {"id": "4", "channel_id": "5", "author": {"id": "6"}}
    raw = {
        "interaction": {"id": "1", "type": 2, "response_message_id": "4"},
        "resource": {"type": 4, "message": message},
    }
    answer = read(raw, models.InteractionCallbackResponse)

    assert answer.interaction is not None
    assert answer.interaction.response_message_id == 4
    assert answer.resource is not None
    assert answer.resource.type is (
        models.InteractionCallbackType.CHANNEL_MESSAGE_WITH_SOURCE
    )
    assert answer.resource.message is not None
    assert answer.resource.message.id == 4


def test_an_activity_has_text_as_its_id() -> None:
    raw = {"type": 12, "activity_instance": {"id": "i-123-gc-4-5"}}
    resource = read(raw, models.InteractionCallbackResource)

    assert resource.activity_instance is not None
    assert resource.activity_instance.id == "i-123-gc-4-5"


def test_a_component_with_a_broken_field_names_no_value() -> None:
    with pytest.raises(errors.DecodeError) as caught:
        load({"type": 3, "custom_id": "x", "options": "private"})

    assert "private" not in str(caught.value)


def test_a_broken_component_says_where_it_is() -> None:
    row = {"type": 1, "components": [{"type": 2, "label": {}}]}
    message = {
        "id": "1",
        "channel_id": "2",
        "author": {"id": "3"},
        "components": [{"type": 10}, {"type": 17, "components": [row]}],
    }

    with pytest.raises(errors.DecodeError) as caught:
        read(message, models.Message)

    text = str(caught.value)
    places = ["`$.label` in `Button`", "`$.components[0]` in `ActionRow`"]
    places += ["`$.components[0]` in `Container`", "`$.components[1]`"]
    found = [text.index(place) for place in places]
    assert found == sorted(found)


def label(number: int, field: dict[str, object]) -> dict[str, object]:
    """Puts a field into a label, as it comes back from a form."""
    inner = field | {"id": number + 1}
    return {"type": 18, "id": number, "component": inner}
