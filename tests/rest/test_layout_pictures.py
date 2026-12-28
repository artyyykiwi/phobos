"""The picture of an embed is an address, or a file of the message."""

import io
import pathlib

import pytest

from phobos import errors
from phobos import layouts
from phobos import models

PICTURE = layouts.File("hi.png", b"1")


def put(where: str, address: str) -> layouts.Embed:
    """Makes an embed with a picture in one of its four places."""
    if where == "author icon_url":
        author = layouts.Author(name="Ada", icon_url=address)
        return layouts.Embed("x", author=author)
    if where == "footer icon_url":
        footer = layouts.Footer(text="Bye", icon_url=address)
        return layouts.Embed("x", footer=footer)
    return layouts.Embed("x", **{where: address})


def problems(message: layouts.Message, **kind) -> tuple[str, ...]:
    with pytest.raises(errors.InvalidMessageError) as caught:
        layouts.check(message, **kind)
    return caught.value.problems


WHERE = ["image", "thumbnail", "author icon_url", "footer icon_url"]


@pytest.mark.parametrize("where", WHERE)
def test_a_picture_has_an_address(where) -> None:
    for address in (
        "https://example.com/a.png",
        "http://example.com/a.png",
        "HTTPS://EXAMPLE.COM/A.PNG",
        "attachment://hi.png",
        "",
    ):
        layouts.check(
            layouts.Message(embeds=[put(where, address)], files=[PICTURE])
        )


@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("address", ["hunter2", "hi.png", "/tmp/a.png"])
def test_all_else_is_no_address(where, address) -> None:
    (problem,) = problems(
        layouts.Message(embeds=[put(where, address)], files=[PICTURE])
    )

    assert problem == (
        f"embed {where}: this text of {len(address)} characters is no "
        "address. It has to start with https:// or attachment://. For the "
        "picture of a person, write user.avatar_url"
    )


@pytest.mark.parametrize("where", WHERE)
def test_a_file_must_be_in_the_same_message(where) -> None:
    card = put(where, "attachment://hunter2.png")

    (wrong,) = problems(layouts.Message(embeds=[card], files=[PICTURE]))
    (missing,) = problems(layouts.Message(embeds=[card]))
    # An edit replaces the files too, so the old ones are no help.
    assert problems(layouts.Message(embeds=[card]), edits="message") == (
        missing,
    )

    assert wrong == (
        f"embed {where}: no file of this message has the name behind "
        "attachment://. It must be the same as in layouts.File(name, data)"
    )
    assert missing == (
        f"embed {where}: attachment:// needs a file in the same message, so "
        "add files=[layouts.File(name, data)]"
    )
    assert "hunter2" not in wrong


@pytest.mark.parametrize(
    ("name", "address"),
    [
        # Discord writes such names in its own way, and people copy that.
        ("my map.png", "attachment://my_map.png"),
        ("my map.png", "attachment://my map.png"),
        ("my map.png", "attachment://my%20map.png"),
        ("Map (1).PNG", "attachment://Map_1.PNG"),
        ("größe.png", "attachment://größe.png"),
        ("map.png", "attachment://SPOILER_map.png"),
        ("SPOILER_map.png", "attachment://SPOILER_map.png"),
    ],
)
def test_a_name_can_have_strange_signs(name, address) -> None:
    layouts.check(
        layouts.Message(
            embeds=[layouts.Embed("x", image=address)],
            files=[PICTURE, layouts.File(name, b"1")],
        )
    )


def test_every_embed_is_looked_at() -> None:
    cards = [layouts.Embed("x"), layouts.Embed("x", image="abc")]

    (problem,) = problems(layouts.Message(embeds=cards))

    assert problem.startswith("embed 2 image: ")


async def test_the_picture_of_a_person_works() -> None:
    user = models.User(id=models.Snowflake(5), username="a", avatar="abc")
    card = layouts.Embed("x", thumbnail=user.avatar_url)

    layouts.check(layouts.Message(embeds=[card]))
    with pytest.raises(errors.InvalidMessageError, match=r"user\.avatar_url"):
        layouts.check(
            layouts.Message(embeds=[layouts.Embed("x", thumbnail="abc")])
        )


# The data of a file.


@pytest.mark.parametrize(
    ("data", "advice"),
    [
        (io.BytesIO(b"1"), "BytesIO, but it has to be bytes. Write "
         "buffer.getvalue()"),
        ("Hi", "str, but it has to be bytes. For a text, write "
         "text.encode()"),
        (pathlib.PurePosixPath("a.txt"), "PurePosixPath, but it has to be "
         "bytes. Write layouts.File.from_path(path)"),
    ],
)  # fmt: skip
def test_wrong_data_shows_how_to_get_bytes(data, advice) -> None:
    message = layouts.Message(files=[layouts.File("a.txt", data)])

    assert problems(message) == (f"file 1 data: it is {advice}",)


def test_an_open_file_shows_how_to_get_bytes(tmp_path) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(b"1")

    with path.open("rb") as file:
        (problem,) = problems(
            layouts.Message(files=[layouts.File("a.txt", file)])
        )

    assert problem == (
        "file 1 data: it is BufferedReader, but it has to be bytes. Write "
        "file.read(), or layouts.File.from_path(path)"
    )
