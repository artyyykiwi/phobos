"""Messages are easy to build, and mistakes show before sending."""

import datetime

import msgspec
import pytest

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.layouts import payloads


def button(custom_id: str = "read", label: str = "Read") -> models.Button:
    return models.Button(custom_id=custom_id, label=label)


def new(message: layouts.Message) -> dict:
    layouts.check(message)
    raw = models.encode(payloads.MessagePayload.new(message))
    return msgspec.json.decode(raw)


def problems(message: layouts.Message) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    assert "; ".join(caught.value.problems) in str(caught.value)
    return caught.value.problems


def test_plain_text_is_small() -> None:
    assert new(layouts.Message(content="Hello!")) == {
        "content": "Hello!",
        "allowed_mentions": {"parse": ["users"]},
    }


@pytest.mark.parametrize(
    "wrong", [layouts.Embed(title="Hi"), models.Draft(), ["Hi"], None]
)
def test_something_else_is_no_message(wrong) -> None:
    (problem,) = problems(wrong)

    assert type(wrong).__name__ in problem
    assert "layouts.Message(...)" in problem


def test_an_embed_with_a_picture() -> None:
    sent = new(
        layouts.Message(
            content="This week",
            embeds=[
                layouts.Embed(
                    title="Sales",
                    color=0x5865F2,
                    author=layouts.Author(name="Ada"),
                    footer=layouts.Footer(text="Bye"),
                    timestamp=datetime.datetime(
                        2026, 12, 26, tzinfo=datetime.UTC
                    ),
                    fields=(
                        layouts.Field(name="Orders", value="8", inline=True),
                        layouts.Field(name="Returns", value="3"),
                    ),
                    image="attachment://chart.png",
                )
            ],
            files=[
                layouts.File(name="chart.png", data=b"1", description="Up")
            ],
        )
    )

    assert sent["embeds"] == [
        {
            "title": "Sales",
            "color": 0x5865F2,
            "author": {"name": "Ada"},
            "footer": {"text": "Bye"},
            "timestamp": "2026-12-26T00:00:00Z",
            "fields": [
                {"name": "Orders", "value": "8", "inline": True},
                {"name": "Returns", "value": "3"},
            ],
            "image": {"url": "attachment://chart.png"},
        }
    ]
    assert sent["attachments"] == [
        {"id": 0, "filename": "chart.png", "description": "Up"}
    ]


def test_a_poll() -> None:
    poll = layouts.Poll(
        question="Which day?", answers=["Friday", "Saturday"], hours=48
    )

    assert new(layouts.Message(poll=poll))["poll"] == {
        "question": {"text": "Which day?"},
        "answers": [
            {"poll_media": {"text": "Friday"}},
            {"poll_media": {"text": "Saturday"}},
        ],
        "duration": 48,
        "allow_multiselect": False,
    }


def test_the_layout_from_the_docs() -> None:
    news = layouts.layout(
        layouts.box(
            layouts.text("## Version 2 is out"),
            layouts.section(
                "Commands can now be classes or functions.",
                beside=layouts.picture("https://example.com/logo.png"),
            ),
            layouts.separator(),
            layouts.row(button()),
            color=0x57F287,
        )
    )

    sent = new(news)
    assert sent["flags"] == 1 << 15
    assert "content" not in sent
    box = sent["components"][0]
    assert (box["type"], box["accent_color"]) == (17, 0x57F287)
    text, section, line, row = box["components"]
    assert text == {"type": 10, "content": "## Version 2 is out"}
    assert section["type"] == 9
    assert section["components"][0]["type"] == 10
    assert section["accessory"] == {
        "type": 11,
        "media": {"url": "https://example.com/logo.png"},
    }
    assert line == {"type": 14}
    assert row["type"] == 1
    assert row["components"][0]["custom_id"] == "read"


def test_a_picture_may_also_stand_alone() -> None:
    # Discord wants a gallery there, because the small kind of picture
    # only goes beside a section.
    picture = layouts.picture("attachment://a.png", description="A cat")
    gallery = {
        "type": 12,
        "items": [
            {"media": {"url": "attachment://a.png"}, "description": "A cat"}
        ],
    }

    sent = new(layouts.layout(picture, layouts.box(picture)))
    assert sent["components"][0] == gallery
    assert sent["components"][1]["components"] == [gallery]


def test_the_other_settings_of_the_parts() -> None:
    sent = new(
        layouts.layout(
            layouts.separator(line=False, large=True),
            layouts.section(
                "one", layouts.text("two"), beside=button(label="Go")
            ),
            layouts.box(layouts.text("secret"), spoiler=True),
        )
    )

    line, section, box = sent["components"]
    assert line == {"type": 14, "divider": False, "spacing": 2}
    texts = [part["content"] for part in section["components"]]
    assert texts == ["one", "two"]
    assert section["accessory"]["label"] == "Go"
    assert box["spoiler"] is True


def test_every_part_can_be_read_back() -> None:
    news = layouts.layout(
        layouts.section("a", beside=layouts.picture("https://x.y/z.png")),
        layouts.box(layouts.picture("https://x.y/z.png"), color=1),
        layouts.separator(),
    )

    raw = models.encode(news.layout)
    assert models.decode(raw, tuple[models.Component, ...]) == news.layout


def test_a_message_pings_people_but_nobody_else() -> None:
    sent = new(layouts.Message(content="@everyone <@&5> <@6>"))
    layout = new(layouts.layout(layouts.text("@everyone")))

    assert sent["allowed_mentions"] == {"parse": ["users"]}
    assert layout["allowed_mentions"] == {"parse": ["users"]}


def test_more_pings_take_an_explicit_setting() -> None:
    mentions = layouts.Mentions(everyone=True, roles=[5])
    both = layouts.Message(content="x", mentions=mentions)
    nobody = layouts.layout(
        layouts.text("x"), mentions=layouts.Mentions(users=False)
    )

    assert new(both)["allowed_mentions"] == {
        "parse": ["users", "everyone"],
        "roles": ["5"],
    }
    assert new(nobody)["allowed_mentions"] == {"parse": []}


def test_a_message_can_name_the_people_to_ping() -> None:
    # Discord refuses "users" in `parse` together with a list of them.
    named = layouts.Mentions(users=[6, 7], roles=[5])
    empty = layouts.Mentions(users=[])

    assert new(layouts.Message(content="x", mentions=named))[
        "allowed_mentions"
    ] == {"parse": [], "users": ["6", "7"], "roles": ["5"]}
    assert new(layouts.Message(content="x", mentions=empty))[
        "allowed_mentions"
    ] == {"parse": []}


def test_someone_named_twice_is_sent_once() -> None:
    # Discord's API description wants unique IDs in both lists.
    twice = layouts.Mentions(users=[7, 6, 7], roles=[5, 5])
    many = layouts.Mentions(users=[7] * 101, roles=[5] * 101)

    assert new(layouts.Message(content="x", mentions=twice))[
        "allowed_mentions"
    ] == {"parse": [], "users": ["7", "6"], "roles": ["5"]}
    layouts.check(layouts.Message(content="x", mentions=many))


def test_a_reply_names_the_message_and_does_not_need_it() -> None:
    message = layouts.Message(content="x")
    payload = payloads.MessagePayload.new(message, reply_to=5)

    raw = msgspec.json.decode(models.encode(payload))
    assert raw["message_reference"] == {
        "message_id": "5",
        "fail_if_not_exists": False,
    }
    assert "message_reference" not in new(message)


def test_an_edit_names_everything_so_the_old_parts_go_away() -> None:
    message = layouts.Message(content="New")
    raw = models.encode(payloads.MessagePayload.edit(message))

    assert msgspec.json.decode(raw) == {
        "content": "New",
        "embeds": [],
        "components": [],
        "attachments": [],
        "allowed_mentions": {"parse": ["users"]},
    }


def test_an_edit_into_a_layout_empties_the_classic_parts() -> None:
    message = layouts.layout(layouts.text("New"))
    raw = models.encode(payloads.MessagePayload.edit(message))

    sent = msgspec.json.decode(raw)
    assert sent["content"] is None
    assert sent["embeds"] == []
    assert sent["flags"] == 1 << 15


def test_all_problems_are_named_at_once() -> None:
    message = layouts.Message(
        content="x" * 2100, embeds=[layouts.Embed(title="x" * 300)]
    )

    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    assert (
        "embed title: 300 characters, the limit is 256; "
        "content: 2100 characters, the limit is 2000"
    ) in str(caught.value)


def test_every_limit_of_an_embed() -> None:
    too_big = layouts.Embed(
        title="x" * 257,
        description="x" * 4097,
        author=layouts.Author(name="x" * 257),
        footer=layouts.Footer(text="x" * 2049),
        fields=[
            layouts.Field(name="x" * 257, value="x" * 1025),
            *[layouts.Field(name="x", value="x")] * 25,
        ],
    )

    assert problems(layouts.Message(embeds=[too_big])) == (
        "embed title: 257 characters, the limit is 256",
        "embed description: 4097 characters, the limit is 4096",
        "embed author: 257 characters, the limit is 256",
        "embed footer: 2049 characters, the limit is 2048",
        "embed fields: 26, the limit is 25",
        "embed field 1 name: 257 characters, the limit is 256",
        "embed field 1 value: 1025 characters, the limit is 1024",
        "embeds together: 7992 characters, the limit is 6000",
    )


def test_the_largest_embed_is_fine_and_outer_spaces_do_not_count() -> None:
    layouts.check(
        layouts.Message(
            content="x" * 2000,
            embeds=[
                layouts.Embed(
                    title="x" * 256 + " " * 50, description="x" * 4096
                ),
                layouts.Embed(footer=layouts.Footer(text="x" * 1648)),
            ],
        )
    )


def test_several_embeds_are_told_apart() -> None:
    embeds = [layouts.Embed(title="x"), layouts.Embed(title="x" * 257)]

    assert problems(layouts.Message(embeds=embeds)) == (
        "embed 2 title: 257 characters, the limit is 256",
    )
    assert problems(layouts.Message(embeds=embeds[:1] * 11)) == (
        "embeds: 11, the limit is 10",
    )


def test_a_time_needs_a_zone() -> None:
    embed = layouts.Embed(timestamp=datetime.datetime(2026, 1, 1))

    assert problems(layouts.Message(embeds=[embed])) == (
        "embed timestamp: it has no time zone",
    )


def test_the_limits_of_a_layout() -> None:
    # A box, a section, its text and its picture are four parts.
    box = layouts.box(
        layouts.section("x", beside=layouts.picture("https://x.y/z.png"))
    )
    line = layouts.separator()

    layouts.check(layouts.layout(box, *[line] * 36))
    assert problems(layouts.layout(box, *[line] * 37)) == (
        "parts: 41, the limit is 40",
    )
    layouts.check(layouts.layout(*[layouts.text("x" * 2000)] * 2))
    assert problems(
        layouts.layout(
            layouts.text("x" * 2000), layouts.box(layouts.text("x" * 2001))
        )
    ) == ("text in the layout: 4001 characters, the limit is 4000",)


def test_the_limits_of_rows_and_sections() -> None:
    rows = [layouts.row(button(str(number))) for number in range(6)]
    picture = layouts.picture("https://x.y/z.png", description="x" * 1025)

    assert problems(layouts.Message(content="x", components=rows)) == (
        "rows: 6, the limit is 5",
    )
    assert problems(
        layouts.Message(
            content="x",
            components=[layouts.row(*(button(str(n)) for n in range(6)))],
        )
    ) == ("parts in a row: 6, the limit is 5",)
    assert problems(
        layouts.layout(layouts.section("a", "b", "c", "d", beside=picture))
    ) == (
        "texts in a section: 4, the limit is 3",
        "picture description: 1025 characters, the limit is 1024",
    )


def test_a_gallery_holds_ten_pictures() -> None:
    item = models.MediaGalleryItem(media=models.Media(url="https://x.y/z"))

    layouts.check(layouts.layout(models.MediaGallery(items=(item,) * 10)))
    assert problems(
        layouts.layout(models.MediaGallery(items=(item,) * 11))
    ) == ("pictures in a gallery: 11, the limit is 10",)


def test_the_limits_of_a_button() -> None:
    wrong = button("x" * 101, "x" * 81)
    long_link = models.Button(style=models.ButtonStyle.LINK, url="x" * 513)
    row = layouts.row(wrong, long_link)

    assert (
        problems(layouts.Message(content="x", components=[row]))
        == problems(layouts.layout(row))
        == (
            "button data: 101 characters, the limit is 100",
            "button label: 81 characters, the limit is 80",
            "button link: 513 characters, the limit is 512",
        )
    )


def test_the_limits_of_a_poll() -> None:
    long = layouts.Poll(
        question="x" * 301, answers=["x" * 56, *"abcdefghij"], hours=769
    )
    empty = layouts.Poll(question="", answers=[], hours=0)
    silent = layouts.Poll(question="Why?", answers=["Because", ""])

    assert problems(layouts.Message(poll=long)) == (
        "poll question: 301 characters, the limit is 300",
        "poll answers: 11, the limit is 10",
        "poll answer 1: 56 characters, the limit is 55",
        "poll hours: 769, the limit is 768",
    )
    assert problems(layouts.Message(poll=silent)) == (
        "poll answer 2: it cannot be empty",
    )
    assert problems(layouts.Message(poll=empty)) == (
        "poll question: it cannot be empty",
        "poll answers: it cannot be empty",
        "poll hours: 0, but one hour is the shortest",
    )


def test_the_limits_of_files_and_mentions() -> None:
    file = layouts.File(name="a.txt", data=b"", description="x" * 1025)
    broken = layouts.File(name='a"\r\nX: y', data=b"")

    assert problems(layouts.Message(files=[file])) == (
        "file 1 description: 1025 characters, the limit is 1024",
    )
    assert problems(layouts.Message(files=[broken] * 11)) == (
        "files: 11, the limit is 10",
        *(
            f"file {number} name: it is empty or has a line break"
            for number in range(1, 12)
        ),
    )
    many = layouts.Mentions(roles=range(1, 102), users=range(1, 102))
    assert problems(layouts.Message(content="x", mentions=many)) == (
        "roles to mention: 101, the limit is 100",
        "people to mention: 101, the limit is 100",
    )


@pytest.mark.parametrize("message", ["", " \n"])
def test_an_empty_message_is_a_mistake(message) -> None:
    (problem,) = problems(layouts.Message(content=message))

    assert "it is empty" in problem


def test_the_limits_of_stickers() -> None:
    text = layouts.Message(content="x")
    layouts.check(layouts.Message(), stickers=[1])
    layouts.check(text, stickers=[1, 2, 3])

    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(text, stickers=[1, 2, 3, 4])
    assert caught.value.problems == ("stickers: 4, the limit is 3",)
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(layouts.layout(layouts.text("x")), stickers=[1])
    assert caught.value.problems == (
        "a layout cannot come with stickers, so send them in a message of "
        "their own",
    )


def test_a_layout_and_classic_content_cannot_mix() -> None:
    parts = layouts.layout(layouts.text("x")).layout
    mixed = layouts.Message(
        content="x", embeds=[layouts.Embed(title="x")], layout=parts
    )

    (problem,) = problems(mixed)
    assert "content, embeds" in problem
    assert "layouts.text" in problem


PICTURE = layouts.picture("https://x.y/z.png")


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            layouts.Message(content="x", components=[layouts.text("y")]),
            "layouts.text cannot stand in components, only in "
            "layouts.layout, layouts.box, models.CollapsibleItem or "
            "layouts.section",
        ),
        (
            layouts.layout(button()),
            "a button cannot stand in layouts.layout, only in layouts.row or "
            "layouts.section(beside=...)",
        ),
        (
            layouts.layout(layouts.box(button())),
            "a button cannot stand in layouts.box, only in layouts.row or "
            "layouts.section(beside=...)",
        ),
        (
            layouts.layout(layouts.box(layouts.box(layouts.text("x")))),
            "layouts.box cannot stand in layouts.box, only in layouts.layout",
        ),
        (
            layouts.Message(
                content="x", components=[layouts.row(layouts.text("x"))]
            ),
            "layouts.text cannot stand in layouts.row, only in "
            "layouts.layout, layouts.box, models.CollapsibleItem or "
            "layouts.section",
        ),
        (
            layouts.layout(layouts.row(PICTURE)),
            "a small picture cannot stand in layouts.row, only in "
            "layouts.section(beside=...)",
        ),
        (
            layouts.layout(layouts.section("x", beside=layouts.text("y"))),
            "layouts.text cannot stand in layouts.section(beside=...), only "
            "in layouts.layout, layouts.box, models.CollapsibleItem or "
            "layouts.section",
        ),
    ],
)
def test_every_part_has_its_places(message, problem) -> None:
    assert problems(message) == (problem,)


def test_an_empty_part_is_a_mistake() -> None:
    message = layouts.layout(
        layouts.text(""),
        layouts.row(),
        layouts.box(),
        layouts.section(beside=PICTURE),
        models.MediaGallery(),
    )

    assert problems(message) == (
        "layouts.text: it cannot be empty",
        "layouts.row: it cannot be empty",
        "layouts.box: it cannot be empty",
        "layouts.section: it cannot be empty",
        "gallery: it cannot be empty",
    )


@pytest.mark.parametrize("style", [1, 2, 3, 4])
@pytest.mark.parametrize("data", [None, ""])
def test_a_button_needs_data_or_a_link(style, data) -> None:
    useless = models.Button(
        style=models.ButtonStyle(style), label="x", custom_id=data
    )
    nowhere = models.Button(style=models.ButtonStyle.LINK, label="x")

    assert problems(layouts.layout(layouts.row(useless, nowhere))) == (
        "button data: it cannot be empty",
        "button link: it cannot be empty",
    )


def test_two_buttons_cannot_have_the_same_data() -> None:
    twins = layouts.row(button("a"), button("b"), button("a"))
    classic = layouts.Message(content="x", components=[twins])
    layout = layouts.layout(
        layouts.box(layouts.row(button("a"))),
        layouts.section("x", beside=button("a")),
    )

    for message, last in ((classic, 3), (layout, 2)):
        assert problems(message) == (
            f"custom_id: button 1 and button {last} have the same, but each "
            "needs its own",
        )


def test_the_problem_with_twins_does_not_show_their_data() -> None:
    # Nor what people read there, because somebody may have entered it.
    menu = models.UserSelect(custom_id="private", placeholder="Who?")
    twins = layouts.layout(
        layouts.row(menu), layouts.row(button("private", "Ada"))
    )

    assert problems(twins) == (
        "custom_id: menu 1 and button 1 have the same, but each needs its own",
    )


def test_twins_are_counted_as_people_see_them() -> None:
    # The link has no data, but it stands there too.
    link = models.Button(
        style=models.ButtonStyle.LINK, label="Site", url="https://x.y"
    )
    twins = layouts.Message(
        content="x",
        components=[layouts.row(link, button("a")), layouts.row(button("a"))],
    )

    assert problems(twins) == (
        "custom_id: button 2 and button 3 have the same, but each needs its "
        "own",
    )


def menu(**changes) -> models.StringSelect:
    option = models.SelectOption(label="Red", value="r")
    changes = {"custom_id": "color", "options": (option,)} | changes
    return models.StringSelect(**changes)


MENUS = [
    menu(),
    models.UserSelect(custom_id="x"),
    models.RoleSelect(custom_id="x"),
    models.MentionableSelect(custom_id="x"),
    models.ChannelSelect(custom_id="x"),
]


@pytest.mark.parametrize("part", MENUS)
def test_a_menu_stands_alone_in_a_row(part) -> None:
    alone = "layouts.row: a menu must stand alone in its row"
    other = models.UserSelect(custom_id="other")

    layouts.check(layouts.layout(layouts.box(layouts.row(part))))
    layouts.check(layouts.Message(components=[layouts.row(part)]))
    for wrong in ((part, button()), (button(), part), (part, other)):
        row = layouts.row(*wrong)
        assert problems(layouts.layout(row)) == (alone,)
    for wrong in (
        layouts.layout(part),
        layouts.layout(layouts.box(part)),
        layouts.layout(layouts.section("x", beside=part)),
    ):
        (problem,) = problems(wrong)
        assert problem.startswith("a menu cannot stand in ")
        assert problem.endswith("only in layouts.row")


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        (
            menu(custom_id="x" * 101, placeholder="x" * 151),
            [
                "menu data: 101 characters, the limit is 100",
                "menu placeholder: 151 characters, the limit is 150",
            ],
        ),
        (menu(custom_id=""), ["menu data: it cannot be empty"]),
        (menu(options=()), ["menu options: it cannot be empty"]),
        (menu(min_values=0), ["menu picks: 0 needs required=False too"]),
        *(
            (
                menu(min_values=low, max_values=high),
                [
                    f"menu picks: {low} to {high}, but the most is 25, and "
                    "the first number cannot be larger"
                ],
            )
            for low, high in ((2, 1), (1, 26), (-1, 1))
        ),
        (
            menu(
                options=[
                    models.SelectOption(
                        label="x" * 101, value="x" * 101, description="x" * 101
                    ),
                    models.SelectOption(),
                ]
            ),
            [
                "menu option 1 label: 101 characters, the limit is 100",
                "menu option 1 value: 101 characters, the limit is 100",
                "menu option 1 description: 101 characters, the limit is 100",
                "menu option 2 label: it cannot be empty",
                "menu option 2 value: it cannot be empty",
            ],
        ),
        (
            menu(options=[models.SelectOption(label="x", value="x")] * 2),
            ["menu options: two have the same value, but each needs its own"],
        ),
    ],
)
def test_the_limits_of_a_menu(part, expected) -> None:
    assert list(problems(layouts.layout(layouts.row(part)))) == expected


def test_a_menu_has_up_to_25_options() -> None:
    options = [
        models.SelectOption(label=str(number), value=str(number))
        for number in range(26)
    ]

    for part in (
        menu(options=options[1:], min_values=25, max_values=25),
        menu(min_values=0, required=False),
    ):
        layouts.check(layouts.layout(layouts.row(part)))
    assert problems(layouts.layout(layouts.row(menu(options=options)))) == (
        "menu options: 26, the limit is 25",
    )


def test_an_unknown_part_is_sent_as_it_is() -> None:
    strange = models.UnknownComponent({"type": 99, "color": "red"})

    sent = new(layouts.layout(strange))
    assert sent["components"] == [{"type": 99, "color": "red"}]


def test_a_file_does_not_print_its_data() -> None:
    file = layouts.File(name="a.txt", data=b"private")

    assert "private" not in repr(layouts.Message(files=[file]))
    assert "7 bytes" in repr(file)
