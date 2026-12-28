"""The examples for moderators and for music run, as real programs do."""

from collections.abc import AsyncIterator
import pathlib

import pytest

from bot import bot_room
from bot import programs
import fake_discord
from voice import tones
from voice import towns

EXAMPLES = pathlib.Path(__file__).parents[2] / "examples"
SERVER, LOG, HALL = towns.GUILD, 6, 5
MEMBER = f"/guilds/{SERVER}/members/12"
MANAGE_CHANNELS, MANAGE_SERVER, TIMEOUT = 1 << 4, 1 << 5, 1 << 40
SEE_WRITE_EMBED = 1 << 10 | 1 << 11 | 1 << 14
PRIVATE = 1 << 6


@pytest.fixture
async def room() -> AsyncIterator[bot_room.Room]:
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST(seconds=60) as api,
    ):
        yield bot_room.Room(discord, api)


def make_person(room, *, may: int = 0) -> fake_discord.FakePerson:
    return fake_discord.FakePerson(
        room.api, guild_id=SERVER, channel_id=HALL, permissions=may
    )


def make_server(*channels: str, **more: object) -> dict[str, object]:
    """Returns a server whose log, if it has one, is channel 6."""
    everyone = {"id": str(SERVER), "name": "@everyone", "permissions": "0"}
    mods = {"id": "7", "name": "Mods", "permissions": "0", "position": 1}
    return {
        "id": str(SERVER),
        "name": "Mars",
        "owner_id": "3",
        "roles": [everyone, mods],
        "channels": [
            {"id": str(number), "name": name, "type": 0}
            for number, name in enumerate(channels, HALL)
        ],
    } | more


# Moderation.


async def test_the_log_shows_what_was_there(room) -> None:
    ada = make_person(room)
    async with programs.running(room, EXAMPLES / "moderation.py") as program:
        await fake_discord.until(room.uploads, seconds=20)
        await room.discord.send("GUILD_CREATE", make_server("hall", "mod-log"))
        first, second = ada.write("*First*"), ada.write("Second")
        for message in (first, second):
            await room.discord.send("MESSAGE_CREATE", message)
        # A new preview of a link changes nothing that people wrote.
        await room.discord.send("MESSAGE_UPDATE", first)
        await room.discord.send(
            "MESSAGE_UPDATE", first | {"content": "Better"}
        )
        gone = {
            "id": second["id"],
            "channel_id": str(HALL),
            "guild_id": str(SERVER),
        }
        await room.discord.send("MESSAGE_DELETE", gone)
        await fake_discord.until(lambda: len(room.api.channels[LOG]) == 2)

    cards = [message["embeds"][0] for message in room.api.channels[LOG]]
    seen = {card["title"]: card["description"] for card in cards}
    assert seen == {"Changed. It was": r"\*First\*", "Deleted": "Second"}
    assert cards[0]["fields"][0]["value"] == f"<@{ada.id}>"
    assert not room.api.pings
    # What people wrote is in Discord only, and not in the terminal.
    assert "First" not in program.written
    assert "ERROR" not in program.written


async def test_nobody_else_sees_the_channel_of_the_log(room) -> None:
    admin = make_person(room, may=MANAGE_SERVER)
    async with programs.running(room, EXAMPLES / "moderation.py"):
        await fake_discord.until(room.uploads, seconds=20)
        new = {"id": str(LOG), "name": "mod-log", "type": 0}
        room.api.reply_next(make_server(), [], new)
        await room.do(
            admin.use("modlog") | {"app_permissions": str(MANAGE_CHANNELS)}
        )

    (made,) = find_calls(room, "POST", f"/guilds/{SERVER}/channels")
    everyone, itself = made.json["permission_overwrites"]
    assert (everyone["id"], everyone["type"]) == (str(SERVER), 0)
    assert int(everyone["deny"]) == int(itself["allow"]) == SEE_WRITE_EMBED


async def test_a_moderator_can_mute_only_people_below_them(room) -> None:
    ada = make_person(room, may=TIMEOUT)
    async with programs.running(room, EXAMPLES / "moderation.py"):
        await fake_discord.until(room.uploads, seconds=20)

        async def mute(rank: list[str]) -> str:
            """Lets Ada use the command, and returns what she reads."""
            raw = ada.use("mute", who="12", time="2h", why="Spam")
            raw["member"]["roles"] = rank
            raw["app_permissions"] = str(TIMEOUT)
            answer = (await room.do(raw))["message"]
            assert answer["flags"] == PRIVATE
            return answer["content"]

        room.api.reply_next(make_server())
        refusal = await mute([])
        assert not find_calls(room, "PATCH", MEMBER)

        room.api.reply_next(make_server(), {"user": {"id": "12"}})
        done = await mute(["7"])

    assert refusal == "You can only do this to somebody who stands below you."
    assert done.startswith("<@12> is quiet. It ends <t:")
    (call,) = find_calls(room, "PATCH", MEMBER)
    assert list(call.json) == ["communication_disabled_until"]
    assert "Spam" in call.headers["X-Audit-Log-Reason"]


def find_calls(room, method: str, path: str) -> list:
    """Returns every call of the bot to one place."""
    return [
        call
        for call in room.api.calls
        if (call.method, call.path) == (method, path)
    ]


# Music.


async def test_songs_play_one_after_the_other(
    room, tmp_path, monkeypatch
) -> None:
    folder = tmp_path / "music"
    folder.mkdir()
    for name in ("Dust", "Rust"):
        tones.write_sound(folder / f"{name}.wav", seconds=20)
    monkeypatch.chdir(tmp_path)
    ada = make_person(room)
    lounge = {"channel_id": str(towns.LOUNGE), "user_id": str(ada.id)}
    async with fake_discord.FakeChannels(SERVER, towns.LOUNGE) as channels:
        room.discord.voice = channels
        async with (
            programs.running(room, EXAMPLES / "music.py") as program,
            towns.visit(channels.rooms[towns.LOUNGE]) as listener,
            towns.listening(listener) as heard,
        ):
            await fake_discord.until(room.uploads, seconds=20)
            found = await room.do(ada.type("play", "song", "rus"))
            assert [one["name"] for one in found["data"]["choices"]] == [
                "Rust"
            ]
            wrong = await room.do(ada.use("play", song="../secret"))
            assert "no song" in wrong["message"]["content"]

            room.api.reply_next(lounge)
            await room.do(ada.use("play", song="Dust"))
            await fake_discord.until(lambda: heard, seconds=20)
            buttons = room.api.answers[ada.tokens[-1]]["message"]
            again = await room.do(ada.use("play", song="Rust"))
            assert again["message"]["content"] == "**Rust** is in the queue."

            async def press(label: str, answer: str) -> None:
                """Clicks, and waits for what the bot says about it."""
                await room.do(ada.press(label, buttons))
                await fake_discord.until(
                    lambda: room.answers_to_clicks()[-1:] == [answer]
                )

            await press("Pause or go on", "ada: pause.")
            await press("Pause or go on", "ada: go on.")
            await press("Next", "ada: next one.")
            assert channels.place == towns.LOUNGE
            await press("Stop", "ada: stop.")
            await fake_discord.until(lambda: channels.place is None)
            await press("Next", "Nothing plays here now.")

    assert channels.wishes == [None, towns.LOUNGE, None]
    assert "ERROR" not in program.written
