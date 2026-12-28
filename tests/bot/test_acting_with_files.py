"""A bot loads files and shows that it types, in every style."""

from collections.abc import AsyncIterator
from typing import override

import pytest

import fake_discord
from fake_discord import files as fake_files
from phobos import commands
from phobos import components
from phobos import events
from phobos import interactions
from phobos import models
from phobos.restful import downloads

CAT = b"\x89PNG\r\n\x1a\nmeow"


@pytest.fixture
async def files(monkeypatch) -> AsyncIterator[fake_files.FakeFiles]:
    async with fake_files.FakeFiles() as server:
        monkeypatch.setattr(downloads, "ORIGINS", {server.url})
        server.files["/attachments/cat.png"] = CAT
        yield server


def put(server: fake_files.FakeFiles, raw: dict) -> dict:
    """Gives the attachments of a person a real address."""
    data = raw.get("data", raw)
    found = data.get("attachments") or [
        *data["resolved"]["attachments"].values()
    ]
    for one in found:
        one["url"] = f"{server.url}/attachments/cat.png"
    return raw


async def test_a_command_reads_a_file_with_a_slash_and_in_a_chat(
    room, files
) -> None:
    app = room.make_bot(prefix="!")

    @app.command()
    async def size(
        context: interactions.Context, picture: models.Attachment
    ) -> None:
        """Count the bytes of a picture."""
        await context.respond(f"function: {len(await picture.read())}")

    class Measure(commands.Command):
        name = "measure"
        description = "Count them too"
        picture = commands.attachment("Which one")

        @override
        async def run(self, context: interactions.Context) -> None:
            data = await self.picture.read()
            await context.respond(f"class: {len(data)}")

    app.add(Measure())

    ada = fake_discord.FakePerson(room.api)
    answers = []
    async with room.running(app):
        await fake_discord.until(room.uploads)
        for name in ("size", "measure"):
            raw = put(files, ada.use(name, picture="1"))
            answers.append((await room.do(raw))["message"]["content"])
            count = len(room.said())
            await room.discord.send(
                "MESSAGE_CREATE",
                put(files, ada.write(f"!{name}", files=["x.png"])),
            )
            await fake_discord.until(lambda c=count: len(room.said()) > c + 1)

    expected = [f"function: {len(CAT)}", f"class: {len(CAT)}"]
    assert answers == expected
    assert room.said()[1::2] == expected
    assert len(files.asked) == 4
    assert not any("Authorization" in each for each in files.headers)


async def test_a_form_reads_a_file(room, files) -> None:
    app = room.make_bot()

    class Upload(components.Form[components.Empty]):
        name = "upload"
        title = "Upload"
        state_type = components.Empty
        pictures = components.FileField("Your picture")

        @override
        async def submit(
            self, context: interactions.Context, state: components.Empty
        ) -> None:
            (picture,) = self.pictures
            await context.respond(f"{len(await picture.read())} bytes")

    app.add_component(Upload())

    @app.command()
    async def upload(context: interactions.InteractionContext) -> None:
        """Open the form."""
        await context.open_form(Upload.build(components.Empty()))

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        await fake_discord.until(room.uploads)
        await room.do(ada.use("upload"))
        answer = await room.do(put(files, ada.fill(pictures=["a.png"])))

    assert answer["message"]["content"] == f"{len(CAT)} bytes"


async def test_a_listener_reads_a_file_and_types(room, files) -> None:
    app = room.make_bot()

    @app.listen()
    async def answer(event: events.MessageCreate) -> None:
        if event.author.bot:
            return
        async with event.typing():
            await fake_discord.until(lambda: room.api.typing)
            (picture,) = event.attachments
            data = await picture.read()
        await event.respond(f"{len(data)} bytes")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app):
        raw = put(files, ada.write("look", files=["x.png"]))
        await room.discord.send("MESSAGE_CREATE", raw)
        await fake_discord.until(lambda: len(room.said()) == 2)

    assert room.said() == ["look", f"{len(CAT)} bytes"]
    assert room.api.typing == [5]
