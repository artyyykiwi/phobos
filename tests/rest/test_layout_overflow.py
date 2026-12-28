"""An overflow menu stands only where Discord takes it."""

import json

import pytest

from phobos import errors
from phobos import layouts
from phobos import models

STYLES = models.MenuActionItemStyle
ONLY_IN_A_LAYOUT = (
    "only a layout can hold an overflow menu, so write "
    'layouts.layout("Text", layouts.row(menu))'
)


def line(data: str = "a", **changes) -> models.MenuActionItem:
    return models.MenuActionItem(
        **{"custom_id": data, "label": "Do it"} | changes
    )


def menu(*lines: models.Component, **changes) -> models.OverflowMenu:
    group = models.OverflowMenuGroup(components=lines, **changes)
    return models.OverflowMenu(groups=(group,))


def number(count: int, name: str = "a") -> list[models.MenuActionItem]:
    return [line(f"{name}{each}") for each in range(count)]


def problems(message: layouts.Message) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    return caught.value.problems


def test_it_stands_in_a_row_or_beside_a_text() -> None:
    button = models.Button(custom_id="yes", label="Yes")
    link = line("x", custom_id=None, url="https://x.y", style=STYLES.LINK)

    for message in (
        layouts.layout(layouts.row(button, menu(line()), menu(link))),
        layouts.layout(layouts.section("Notes", beside=menu(line()))),
        layouts.layout(layouts.box(layouts.row(menu(*number(8))))),
    ):
        layouts.check(message)
        sent = json.loads(models.encode(layouts.MessagePayload.new(message)))
        assert sent["flags"] == 1 << 15


def test_a_classic_message_has_none() -> None:
    for parts in ([menu(line())], [layouts.row(menu(line()))]):
        message = layouts.Message("Choose", components=parts)

        assert problems(message) == (ONLY_IN_A_LAYOUT,)


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            layouts.layout("Choose", menu(line())),
            "an overflow menu cannot stand in layouts.layout, only in "
            "layouts.row or layouts.section(beside=...)",
        ),
        (
            layouts.layout(layouts.row(line())),
            "a line of a menu cannot stand in layouts.row, only in "
            "models.OverflowMenuGroup",
        ),
        (
            layouts.layout(
                layouts.row(menu(models.Button(custom_id="a", label="x")))
            ),
            "a button cannot stand in models.OverflowMenuGroup, only in "
            "layouts.row or layouts.section(beside=...)",
        ),
        (
            layouts.layout(layouts.row(menu("Delete"))),
            "models.OverflowMenuGroup cannot hold str. Use parts such as "
            "models.MenuActionItem(...)",
        ),
        (
            layouts.layout(
                layouts.row(menu(line()), models.UserSelect(custom_id="x"))
            ),
            "layouts.row: a menu must stand alone in its row",
        ),
    ],
)
def test_every_part_has_its_place(message, problem) -> None:
    assert problems(message) == (problem,)


def test_its_lines_are_parts_of_the_layout() -> None:
    # A row, its menu and 8 lines are 10 parts.
    row = layouts.row(menu(*number(8)))

    layouts.check(layouts.layout(*["x"] * 30, row))
    assert problems(layouts.layout(*["x"] * 31, row)) == (
        "parts: 41, the limit is 40",
    )


def test_each_line_needs_its_own_data() -> None:
    twins = layouts.row(menu(line("private"), line("b"), line("private")))
    button = models.Button(custom_id="private", label="Yes")

    (first,) = problems(layouts.layout(twins))
    (second,) = problems(
        layouts.layout(layouts.row(button, menu(line("private"))))
    )

    assert first == (
        "custom_id: line 1 and line 3 have the same, but each needs its own"
    )
    assert second.startswith("custom_id: button 1 and line 1 have the same")


@pytest.mark.parametrize(
    ("bad", "problem"),
    [
        (models.OverflowMenu(), "overflow menu groups: it cannot be empty"),
        (
            models.OverflowMenu(
                groups=[
                    models.OverflowMenuGroup(components=(each,))
                    for each in number(9)
                ]
            ),
            "overflow menu groups: 9, the limit is 8",
        ),
        (menu(), "overflow menu group 1: it cannot be empty"),
        (menu(*number(9)), "overflow menu lines: 9, the limit is 8"),
        (
            models.OverflowMenu(groups=(line(),)),
            "overflow menu group 1: it is MenuActionItem, but it has to be "
            "a models.OverflowMenuGroup(components=[...])",
        ),
        (
            menu(line(), label="x" * 81),
            "overflow menu group 1 label: 81 characters, the limit is 80",
        ),
        (menu(line("")), "menu line data: it cannot be empty"),
        (
            menu(line("x" * 101)),
            "menu line data: 101 characters, the limit is 100",
        ),
        (menu(line(label="")), "menu line label: it cannot be empty"),
        (
            menu(line(label="x" * 81)),
            "menu line label: 81 characters, the limit is 80",
        ),
        (
            menu(line(description="x" * 101)),
            "menu line description: 101 characters, the limit is 100",
        ),
        (
            menu(line(custom_id=None, style=STYLES.LINK)),
            "menu line link: it cannot be empty",
        ),
        (
            menu(line(custom_id=None, url="x" * 513, style=STYLES.LINK)),
            "menu line link: 513 characters, the limit is 512",
        ),
        (
            menu(line(url="https://x.y")),
            "a line of a menu with a url needs "
            "style=models.MenuActionItemStyle.LINK",
        ),
    ],
)
def test_it_has_limits(bad, problem) -> None:
    lines = [layouts.layout(layouts.row(bad))]
    if len(bad.groups) > 8:  # All other limits hold one group too many.
        assert problem in problems(lines[0])
    else:
        assert problems(lines[0]) == (problem,)


def test_the_limits_together_and_in_two_groups() -> None:
    groups = tuple(
        models.OverflowMenuGroup(components=tuple(number(count, name)))
        for count, name in ((4, "a"), (5, "b"))
    )

    assert problems(
        layouts.layout(layouts.row(models.OverflowMenu(groups=groups)))
    ) == ("overflow menu lines: 9, the limit is 8",)
