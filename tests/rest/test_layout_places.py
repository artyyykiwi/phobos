"""Phobos looks at every part, wherever it stands."""

import pytest

from phobos import errors
from phobos import layouts
from phobos import models


def button(custom_id: str = "read", label: str = "Read") -> models.Button:
    return models.Button(custom_id=custom_id, label=label)


def problems(message: layouts.Message) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    return caught.value.problems


def fold(*parts: models.Component) -> models.Collapsible:
    """Hides parts below a title."""
    item = models.CollapsibleItem(label="More", components=parts)
    return models.Collapsible(items=(item,))


def fold_in_a_box(*parts: models.Component) -> models.Container:
    return layouts.box(fold(*parts))


PICTURE = layouts.picture("https://x.y/z.png")
FRAMES = [layouts.box, fold, fold_in_a_box]


@pytest.mark.parametrize("frame", FRAMES)
@pytest.mark.parametrize(
    ("parts", "problem"),
    [
        (
            [layouts.text("x" * 2000), layouts.text("x" * 2001)],
            "text in the layout: 4001 characters, the limit is 4000",
        ),
        (
            [layouts.row(button("a", "One")), layouts.row(button("a", "Two"))],
            "custom_id: button 1 and button 2 have the same, but each needs "
            "its own",
        ),
        (
            [layouts.row(*(button(str(number)) for number in range(6)))],
            "parts in a row: 6, the limit is 5",
        ),
        ([layouts.row(button(""))], "button data: it cannot be empty"),
        ([layouts.text("")], "layouts.text: it cannot be empty"),
        (
            [
                layouts.section(
                    "x",
                    beside=layouts.picture(
                        "https://x.y/z.png", description="x" * 1025
                    ),
                )
            ],
            "picture description: 1025 characters, the limit is 1024",
        ),
        (
            [layouts.section("x", beside=layouts.text("y"))],
            "layouts.text cannot stand in layouts.section(beside=...), only "
            "in layouts.layout, layouts.box, models.CollapsibleItem or "
            "layouts.section",
        ),
    ],
)
def test_a_part_inside_others_is_checked_too(frame, parts, problem) -> None:
    assert problems(layouts.layout(frame(*parts))) == (problem,)


@pytest.mark.parametrize(
    ("frame", "others"),
    # The frames count too, but not the item with the title.
    [(layouts.box, 39), (fold, 39), (fold_in_a_box, 38)],
)
def test_parts_inside_others_count(frame, others) -> None:
    line = layouts.separator()

    layouts.check(layouts.layout(frame(*[line] * others)))
    assert problems(layouts.layout(frame(*[line] * others), line)) == (
        "parts: 41, the limit is 40",
    )


def test_every_title_of_a_collapsible_is_looked_at() -> None:
    twins = [layouts.row(button("a")), layouts.row(button("a"))]
    items = tuple(
        models.CollapsibleItem(label="More", components=(row,))
        for row in twins
    )

    (problem,) = problems(layouts.layout(models.Collapsible(items=items)))
    assert "have the same" in problem


def test_a_collapsible_holds_everything_that_discord_allows() -> None:
    media = models.Media(url="attachment://log.txt")
    parts = (
        layouts.row(button()),
        layouts.section("x", beside=PICTURE),
        layouts.text("x"),
        models.MediaGallery(items=(models.MediaGalleryItem(media=media),)),
        models.File(file=media),
        layouts.separator(),
    )

    layouts.check(layouts.layout(fold(*parts)))
    layouts.check(layouts.layout(fold_in_a_box(*parts)))


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            layouts.layout(fold(button())),
            "a button cannot stand in models.CollapsibleItem, only in "
            "layouts.row or layouts.section(beside=...)",
        ),
        (
            layouts.layout(fold(layouts.box(layouts.text("x")))),
            "layouts.box cannot stand in models.CollapsibleItem, only in "
            "layouts.layout",
        ),
        (
            layouts.layout(fold(fold(layouts.text("x")))),
            "models.Collapsible cannot stand in models.CollapsibleItem, only "
            "in layouts.layout or layouts.box",
        ),
        (
            layouts.Message(content="x", components=[fold(layouts.text("x"))]),
            "models.Collapsible cannot stand in components, only in "
            "layouts.layout or layouts.box",
        ),
    ],
)
def test_a_collapsible_has_its_places(message, problem) -> None:
    assert problems(message) == (problem,)


def test_a_section_needs_something_beside_it() -> None:
    alone = layouts.section("x", beside=None)

    assert problems(layouts.layout(alone)) == (
        "layouts.section: it needs a picture or a button beside it. For "
        "text alone, use layouts.text",
    )


ONE_BY_ONE = "Write {0}(first, second), or put a * in front of the {1}"


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            layouts.layout(layouts.Embed("private")),
            "layouts.layout cannot hold Embed. Use parts such as "
            "layouts.text(...)",
        ),
        (
            layouts.layout(layouts.box(layouts.Embed("private"))),
            "layouts.box cannot hold Embed. Use parts such as "
            "layouts.text(...)",
        ),
        (
            layouts.layout(fold("private")),
            "models.CollapsibleItem cannot hold str. Use parts such as "
            "layouts.text(...)",
        ),
        (
            layouts.layout(layouts.section("x", beside="https://x.y/z.png")),
            "layouts.section(beside=...) cannot hold str. Use parts such as "
            "layouts.picture(...), or what `build` of a button returns",
        ),
        (
            layouts.Message(content="x", components=["private"]),
            "components cannot hold str. Use parts such as layouts.row(...)",
        ),
        (
            layouts.Message(content="x", components=[[button()]]),
            "components cannot hold list. Use parts such as layouts.row(...)",
        ),
        (
            layouts.layout(None),
            "layouts.layout cannot hold NoneType. Use parts such as "
            "layouts.text(...)",
        ),
        (
            layouts.layout({"type": 10, "content": "private"}),
            "layouts.layout cannot hold dict. Use parts such as "
            "layouts.text(...)",
        ),
        (
            layouts.layout(layouts.row("private")),
            "layouts.row cannot hold str. Use parts such as "
            "models.Button(...), or what `build` of a button or a menu "
            "returns",
        ),
        (
            layouts.layout(layouts.row([button()])),
            "layouts.row cannot hold list. "
            + ONE_BY_ONE.format("layouts.row", "list"),
        ),
        (
            layouts.layout(layouts.text(name) for name in "ab"),
            "layouts.layout cannot hold generator. "
            + ONE_BY_ONE.format("layouts.layout", "generator"),
        ),
        (
            layouts.layout(layouts.section(["private"], beside=PICTURE)),
            "layouts.section cannot hold list. "
            + ONE_BY_ONE.format("layouts.section", "list"),
        ),
    ],
)
def test_what_is_no_part_is_named_without_showing_it(message, problem) -> None:
    assert problems(message) == (problem,)
    assert "private" not in problem
