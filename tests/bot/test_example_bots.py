"""The examples with a whole bot run, each in a process of its own."""

import os
import signal
import subprocess
import sys

from examples.my_bot.plugins import reports
import pytest

from bot import programs
import fake_discord
from phobos import tasks

EXAMPLES = programs.ROOT / "examples"


def say(room, person: fake_discord.FakePerson, text: str) -> dict:
    """Writes a message. Discord lists whom it mentions."""
    raw = person.write(text)
    if "<@1>" in text:
        raw["mentions"] = [{"id": "1", "username": "bot", "member": {}}]
    return raw


async def stop(program: programs.Program, room) -> None:
    """Ends the program as Docker does, and expects a clean end."""
    program.send_signal(signal.SIGTERM)
    assert await program.wait() == 0, program.written
    assert "Traceback" not in program.written
    assert room.discord.connection.close_code == 1000


async def test_the_smallest_bot_answers_a_command_and_a_mention(room) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, EXAMPLES / "ping.py") as program:
        await fake_discord.until(room.uploads, seconds=20)
        answer = await room.do(ada.use("ping"))
        for text in ("hello", "<@1> hello"):
            await room.discord.send("MESSAGE_CREATE", say(room, ada, text))
        await fake_discord.until(lambda: len(room.said()) == 3)
        await stop(program, room)

    assert answer["message"]["content"] == "Pong!"
    assert room.said() == ["hello", "<@1> hello", "Pong!"]


async def test_one_message_reaches_every_style(room) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, EXAMPLES / "every_style.py") as program:
        await fake_discord.until(room.uploads, seconds=20)
        await room.do(ada.use("wait"))
        await room.do(ada.use("collect"))  # Until then, `wait` listens.
        await room.discord.send("MESSAGE_CREATE", ada.write("hello"))
        for way in (
            "A decorator with the event",
            "A decorator with an annotation",
            "A marked method",
            "A method with a name",
            "A class for one event",
            "A plain function",
            "wait_for",
            "A stream",
        ):
            await program.read_until(f"{way} heard ada")
        for name in ("roll", "throw", "toss", "spin"):
            answer = await room.do(ada.use(name, sides=1))
            assert answer["message"]["content"] == "1"
        for text in ("!roll 1", "!throw 1", "!toss 1", "!spin 1"):
            await room.discord.send("MESSAGE_CREATE", ada.write(text))
        await fake_discord.until(lambda: room.said().count("1") == 4)
        await stop(program, room)

    looks = [
        {**command, "name": ""}
        for command in room.api.commands
        if command["name"] in {"roll", "throw", "toss", "spin"}
    ]
    assert len(looks) == 4
    assert all(look == looks[0] for look in looks)


async def test_waiting_for_a_message_ends_with_a_sentence(
    room, tmp_path
) -> None:
    ada = fake_discord.FakePerson(room.api)
    text = EXAMPLES.joinpath("every_style.py").read_text(encoding="utf-8")
    assert text.count("seconds=60") == text.count("timeout(60)") == 1
    quick = tmp_path / "every_style.py"
    text = text.replace("=60", "=0.1").replace("(60)", "(0.1)")
    quick.write_text(text, encoding="utf-8")
    async with programs.running(room, quick) as program:
        await fake_discord.until(room.uploads, seconds=20)
        for name in ("wait", "collect"):
            await room.do(ada.use(name))
        await fake_discord.until(lambda: len(room.answers_to_clicks()) == 2)
        await stop(program, room)

    assert sorted(room.answers_to_clicks()) == [
        "That took too long.",
        "The minute is over.",
    ]
    assert "ERROR" not in program.written


async def test_a_bot_with_a_plugin_runs_from_start_to_finish(room) -> None:
    ada = fake_discord.FakePerson(room.api)
    async with programs.running(room, "-m", "my_bot") as program:
        await fake_discord.until(room.uploads, seconds=20)
        raw = ada.use("report", member="123", note="spam")
        shown = (await room.do(raw))["message"]
        await room.do(ada.press("Explain why", shown))
        done = await room.do(ada.fill(text="Bad words"))
        await room.discord.send("MESSAGE_CREATE", ada.write("!rep 123"))
        await fake_discord.until(lambda: ada.id in room.api.direct)
        # The command is private, so its answer is a direct message.
        direct = room.api.channels[room.api.direct[ada.id]]
        await fake_discord.until(lambda: direct)
        await stop(program, room)

    assert direct[0]["content"].strip() == "Reporting <@123>."
    assert shown["content"] == "Reporting <@123>. spam"
    assert done["message"]["content"] == "<@123> was reported: Bad words"


async def test_the_plugin_of_that_bot_counts_and_reminds(room, caplog) -> None:
    app = room.make_bot()

    async def prepare() -> None:
        await app.plugins.load_folder("examples.my_bot.plugins")

    ada = fake_discord.FakePerson(room.api)
    async with room.running(app, prepare):
        plugin = app.plugins.loaded["reports"]
        for text in ("hello", "bye"):
            await room.discord.send("MESSAGE_CREATE", ada.write(text))
        await fake_discord.until(lambda: plugin.messages_seen == 2)

    (timer,) = tasks.find_timers(reports.create(app))
    assert timer.name == "Reports.remind"


BOTS = [["ping.py"], ["every_style.py"], ["-m", "my_bot"]]


def start(command: list[str], **more: str) -> subprocess.CompletedProcess:
    """Runs an example as people do, in the folder of the examples."""
    environment = {k: v for k, v in os.environ.items() if k != "DISCORD_TOKEN"}
    environment["PYTHONPATH"] = str(programs.ROOT / "src")
    return subprocess.run(
        [sys.executable, *command],
        cwd=EXAMPLES,
        env=environment | more,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize("command", BOTS, ids=" ".join)
def test_a_missing_token_is_explained_at_once(command) -> None:
    result = start(command)
    last = result.stderr.strip().splitlines()[-1]

    assert result.returncode == 1
    assert "DISCORD_TOKEN" in last

    result = start(command, DISCORD_TOKEN="")

    assert result.returncode == 1
    assert "DISCORD_TOKEN" in result.stderr.strip().splitlines()[-1]
