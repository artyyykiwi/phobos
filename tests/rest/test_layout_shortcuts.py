"""What you can leave out, and what Phobos says about a wrong kind."""

import pathlib

import msgspec
import pytest

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.layouts import payloads


def write(message: layouts.Message) -> dict:
    layouts.check(message)
    payload = payloads.MessagePayload.new(message)
    return msgspec.json.decode(models.encode(payload))


def find_problems(message: layouts.Message) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message)
    return caught.value.problems


@pytest.mark.parametrize(
    ("short", "long"),
    [
        (
            layouts.Embed("Title", "Text"),
            layouts.Embed(title="Title", description="Text"),
        ),
        (layouts.Message("Hi"), layouts.Message(content="Hi")),
        (
            layouts.Field("Speed", "4 cm/s"),
            layouts.Field(name="Speed", value="4 cm/s"),
        ),
        (
            layouts.File("map.png", b"1"),
            layouts.File(name="map.png", data=b"1"),
        ),
        (
            layouts.Poll("Where?", ["Here"]),
            layouts.Poll(question="Where?", answers=["Here"]),
        ),
    ],
)
def test_the_first_words_need_no_name(short, long) -> None:
    assert short == long


@pytest.mark.parametrize(
    "make",
    [
        lambda: layouts.Embed("Title", "Text", "https://x.y"),
        lambda: layouts.Message("Hi", [layouts.Embed("Hi")]),
        lambda: layouts.Field("Speed", "4 cm/s", True),
        lambda: layouts.File("map.png", b"1", "A map"),
        lambda: layouts.Poll("Where?", ["Here"], 24),
    ],
)
def test_all_other_words_need_one(make) -> None:
    with pytest.raises(TypeError):
        make()


def test_a_footer_and_an_author_can_be_only_text() -> None:
    short = layouts.Embed("x", footer="From orbit", author="Ada")
    long = layouts.Embed(
        "x",
        footer=layouts.Footer(text="From orbit"),
        author=layouts.Author(name="Ada"),
    )

    sent = write(layouts.Message(embeds=[short, long]))
    assert sent["embeds"][0] == sent["embeds"][1]
    assert sent["embeds"][0]["footer"] == {"text": "From orbit"}
    assert sent["embeds"][0]["author"] == {"name": "Ada"}


def test_the_limits_hold_for_short_texts_too() -> None:
    embed = layouts.Embed("x", footer="x" * 2049, author="x" * 257)

    assert find_problems(layouts.Message(embeds=[embed])) == (
        "embed author: 257 characters, the limit is 256",
        "embed footer: 2049 characters, the limit is 2048",
    )


def test_a_color_has_a_name_or_is_a_number() -> None:
    for color in (layouts.Color.RED, 0xED4245):
        embed = layouts.Embed("x", color=color)
        assert write(layouts.Message(embeds=[embed]))["embeds"] == [
            {"title": "x", "color": 0xED4245}
        ]
    assert all(0 <= color <= 0xFFFFFF for color in layouts.Color)
    assert len(set(layouts.Color)) == len(layouts.Color.__members__)


def find_color_problem(color: object) -> str:
    """Returns the same sentence for an embed and for a box."""
    embed = layouts.Embed("x", color=color)
    (first,) = find_problems(layouts.Message(embeds=[embed]))
    box = layouts.box("x", color=color)
    (second,) = find_problems(layouts.layout(box))
    assert first.startswith("embed color: ")
    assert second == first.replace("embed", "layouts.box")
    return first.removeprefix("embed color: ")


@pytest.mark.parametrize("color", ["#ff0000", "5865f2", "red"])
def test_a_color_as_text_shows_how_to_write_it(color) -> None:
    problem = find_color_problem(color)

    # Somebody may have entered it, and this goes into the log.
    assert color not in problem.lower()
    assert problem == (
        f"this text of {len(color)} characters is no color. Write a number "
        "such as 0x57F287, or layouts.Color.GREEN. Of a text such as "
        "'#57F287', int(text.lstrip('#'), 16) makes one"
    )
    assert int("#57F287".lstrip("#"), 16) == 0x57F287


@pytest.mark.parametrize("color", [0xFF57F287, 0x1000000, -1])
def test_a_color_has_only_three_parts(color) -> None:
    problem = find_color_problem(color)

    assert problem == (
        "this number is no color. They go from 0x000000 to 0xFFFFFF, "
        "without an alpha part as in 0xFF57F287"
    )


def test_the_first_and_the_last_color_are_fine() -> None:
    for color in (0, 0xFFFFFF, None):
        embed = layouts.Embed("x", color=color)
        layouts.check(layouts.Message(embeds=[embed]))
        layouts.check(layouts.layout(layouts.box("x", color=color)))


def test_yes_is_no_color() -> None:
    assert find_color_problem(True) == (
        "it is bool, but it has to be a number"
    )


def test_a_color_is_no_other_thing() -> None:
    for wrong in ((255, 0, 0), 0.5):
        embed = layouts.Embed("x", color=wrong)
        (problem,) = find_problems(layouts.Message(embeds=[embed]))
        assert type(wrong).__name__ in problem


def test_a_text_is_a_part_of_a_layout() -> None:
    line = layouts.separator()

    assert layouts.layout("a", line, layouts.box("b")) == layouts.layout(
        layouts.text("a"), line, layouts.box(layouts.text("b"))
    )
    assert find_problems(layouts.layout("a", ["b"])) == (
        "layouts.layout cannot hold list. Write layouts.layout(first, "
        "second), or put a * in front of the list",
    )


def test_a_link_is_a_button() -> None:
    link = layouts.link("The rules", "https://x.y")
    sent = write(layouts.Message("x", components=[link]))

    assert sent["components"][0]["components"] == [
        {"type": 2, "style": 5, "label": "The rules", "url": "https://x.y"}
    ]


def test_a_button_with_an_address_says_what_it_needs() -> None:
    for custom_id in (None, "a"):
        wrong = models.Button(
            label="x", url="https://x.y", custom_id=custom_id
        )
        message = layouts.Message("x", components=[wrong])
        (problem,) = find_problems(message)
        assert "layouts.link(label, url)" in problem
        assert "ButtonStyle.LINK" in problem


# Files.


def test_a_file_can_come_from_the_disk(tmp_path: pathlib.Path) -> None:
    path = tmp_path / "map.png"
    path.write_bytes(b"pixels")

    assert layouts.File.from_path(path) == layouts.File("map.png", b"pixels")
    assert layouts.File.from_path(
        str(path), name="mars.png", description="A map", spoiler=True
    ) == layouts.File("mars.png", b"pixels", description="A map", spoiler=True)
    with pytest.raises(FileNotFoundError):
        layouts.File.from_path(tmp_path / "nothing.png")


def test_a_file_can_hide_until_a_click() -> None:
    files = [
        layouts.File("a.png", b"1"),
        layouts.File("b.png", b"1", spoiler=True),
    ]

    plain, hidden = write(layouts.Message(files=files))["attachments"]
    assert plain == {"id": 0, "filename": "a.png"}
    assert hidden == {"id": 1, "filename": "b.png", "is_spoiler": True}


@pytest.mark.parametrize("data", ["text", None, 5])
def test_a_file_needs_bytes(data) -> None:
    files = [msgspec.structs.replace(layouts.File("a.txt", b""), data=data)]

    (problem,) = find_problems(layouts.Message(files=files))
    assert type(data).__name__ in problem
    assert "text.encode()" in problem


def test_every_kind_of_bytes_is_fine() -> None:
    for data in (b"1", bytearray(b"1"), memoryview(b"1")):
        layouts.check(layouts.Message(files=[layouts.File("a.txt", data)]))


# What a type checker would refuse, for people without one.


@pytest.mark.parametrize(
    ("message", "problem"),
    [
        (
            layouts.Message(embeds=[models.Embed(title="private")]),
            "embed: this Embed came from Discord, and nobody can send it "
            "again as it is. Give a layouts.Embed",
        ),
        (
            layouts.Message(embeds=[layouts.Embed("x"), "private"]),
            "embed 2: it is str, but it has to be a layouts.Embed",
        ),
        (
            layouts.Message(embeds=layouts.Embed("x")),
            "embeds: it has to be a list, so write embeds=[...]",
        ),
        (
            layouts.Message(
                "x", components=layouts.row(layouts.link("x", "y"))
            ),
            "components: it has to be a list, so write components=[...]",
        ),
        (
            layouts.Message(files=layouts.File("a.txt", b"")),
            "files: it has to be a list, so write files=[...]",
        ),
        (
            layouts.Message(files=["private.txt"]),
            "file 1: it is str, but it has to be a layouts.File, such as "
            "layouts.File.from_path(path)",
        ),
        (
            layouts.Message(files=[layouts.File(pathlib.Path("a.txt"), b"")]),
            "file 1 name: it is PosixPath, but it has to be a text",
        ),
        (
            layouts.Message(embeds=[layouts.Embed("x", fields=[("a", "b")])]),
            "embed field 1: it is tuple, but it has to be a "
            "layouts.Field(name, value)",
        ),
        (
            layouts.Message(embeds=[layouts.Embed("x", fields="private")]),
            "embed fields: it has to be a list, so write fields=[...]",
        ),
        (
            layouts.Message(embeds=[layouts.Embed("x", footer=5)]),
            "embed footer: it is int, but it has to be a text or a "
            "layouts.Footer",
        ),
        (
            layouts.Message(embeds=[layouts.Embed("x", timestamp=5)]),
            "embed timestamp: it is int, but it has to be a datetime",
        ),
        (
            layouts.Message(
                embeds=[layouts.Embed("x", image=layouts.File("a", b""))]
            ),
            "embed image: it is File, but it has to be a web address",
        ),
        (
            layouts.Message(embeds=[layouts.Embed(5)]),
            "embed title: it is int, but it has to be a text",
        ),
        (
            layouts.Message(5),
            "content: it is int, but it has to be a text",
        ),
        (
            layouts.Message("x", poll="Where?"),
            "poll: it is str, but it has to be a layouts.Poll",
        ),
        (
            layouts.Message("x", poll=layouts.Poll("Where?", "Here")),
            "poll answers: it has to be a list, so write answers=[...]",
        ),
        (
            layouts.Message("x", poll=layouts.Poll("Where?", [5])),
            "poll answer 1: it is int, but it has to be a text",
        ),
        (
            layouts.Message(
                "x", poll=layouts.Poll("Where?", ["x"], hours="1")
            ),
            "poll hours: it is str, but it has to be a number",
        ),
        (
            layouts.layout(layouts.text(5)),
            "layouts.text: it is int, but it has to be a text",
        ),
        (
            # A text is always true, so this one would ping everyone.
            layouts.Message("x", mentions=layouts.Mentions(everyone="no")),
            "mentions everyone: it is str, but it has to be True or False",
        ),
        (
            layouts.Message("x", mentions=layouts.Mentions(roles=5)),
            "mentions roles: it has to be a list, so write roles=[...]",
        ),
        (
            layouts.Message(
                "x",
                mentions=layouts.Mentions(users=(one for one in (5, 6))),
            ),
            "mentions users: it has to be a list, so write users=[...]",
        ),
        (
            layouts.Message(
                "x", mentions=layouts.Mentions(roles=[models.Role(id=5)])
            ),
            "mentions roles: it is Role, but it has to be an ID, such as "
            "role.id",
        ),
        (
            layouts.Message("x", mentions=False),
            "mentions: it is bool, but it has to be a layouts.Mentions",
        ),
        (
            layouts.Message(
                "x",
                components=[
                    layouts.row(models.Button(custom_id="a", label=5))
                ],
            ),
            "button label: it is int, but it has to be a text",
        ),
    ],
)
def test_a_wrong_kind_gets_a_sentence(message, problem) -> None:
    problems = find_problems(message)

    assert problems == (problem,)
    assert "private" not in problem
