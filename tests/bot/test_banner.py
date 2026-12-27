"""People see a moon, then the log, and never lose a mistake under it."""

import getpass
import io
import logging
import os
import pathlib
import platform
import re
import signal
import sys
import tomllib

import pytest

from bot import bot_room
from bot import programs
from bot import screens
import fake_discord
from logs import consoles
import phobos
from phobos import bot
from phobos import errors
from phobos.bot import banners

PLAIN = """\
         :-=++**#
      ..:==+*##%%%%%@
    ...:::-=###%%@@@@@@     phobos 0.0.2
  ...-**=:...=@%%@@@@@@     an async discord framework for python
  ...@@%#=:...#%%%@@@@@
  ...-#%#+-:.-####%@@@%     python   3.12.3
   .....--::=+-+*=.=%%#     system   Linux x86_64
    ......:-==-*@%=:#*      docs     phobos.artykiwi.dev
      .....::----===+       code     github.com/artyyykiwi/phobos
        .......::-"""
MOON = "...-**=:...=@%%@@@@@@"
"""One line of it."""

PROGRAM = """
import logging
import os

from phobos import bot
from phobos import events
from phobos import interactions

app = bot.Bot(os.environ["DISCORD_TOKEN"]SETTINGS)


@app.command()
async def ping(context: interactions.Context) -> None:
    '''Answer.'''


MORE
print("What the bot prints", flush=True)
app.run(PREPARE)
print("The program goes on", flush=True)
"""


OWN_LOOP = """
import asyncio


async def work():
    task = asyncio.create_task(app.start())
    await app.dispatcher.wait_for(events.Ready, seconds=20)
    task.cancel()
    await asyncio.wait([task])
    print(logging.getLogger().handlers)


asyncio.run(work())
raise SystemExit
"""


@pytest.fixture
def write_program(tmp_path):
    """Returns a function that writes a bot into a file."""

    def write(settings: str = "", more: str = "", prepare: str = "") -> str:
        file = tmp_path / "program.py"
        text = PROGRAM.replace("SETTINGS", settings).replace("MORE", more)
        file.write_text(text.replace("PREPARE", prepare), encoding="utf-8")
        return str(file)

    return write


# The picture.


def test_the_banner_is_the_moon_with_facts_beside_it(monkeypatch) -> None:
    monkeypatch.setattr(phobos, "__version__", "0.0.2")
    monkeypatch.setattr(platform, "python_version", lambda: "3.12.3")
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")

    assert str(banners.Banner()) == PLAIN


def test_without_its_colors_the_banner_is_the_plain_one() -> None:
    painted = str(banners.Banner(color=True))

    assert consoles.CODES.sub("", painted) == str(banners.Banner())


def test_the_moon_uses_only_the_256_colors_and_every_color_ends() -> None:
    painted = str(banners.Banner(color=True))

    codes = re.findall(r"\x1b[^m]*m", painted)
    assert set(codes[1::2]) == {"\x1b[0m"}
    starts = [code for code in codes[::2] if code != "\x1b[32m"]
    assert all(re.fullmatch(r"\x1b\[38;5;\d+m", start) for start in starts)


def test_the_words_have_colors_for_dark_and_for_light_terminals() -> None:
    painted = str(banners.Banner(color=True))

    assert f"\x1b[32mphobos {phobos.__version__}\x1b[0m" in painted
    (grey,) = {
        int(found) for found in re.findall(r"38;5;(\d+)m[a-z]+ +\x1b", painted)
    }
    assert consoles.contrast(grey) > 3.9


def test_each_kind_of_letter_has_its_color_and_the_edge_is_pink() -> None:
    line = str(banners.Banner(color=True)).splitlines()[4]

    assert line == (
        "  \x1b[38;5;23m...\x1b[0m\x1b[38;5;194m@@\x1b[0m"
        "\x1b[38;5;78m%#\x1b[0m"
        "\x1b[38;5;29m=\x1b[0m\x1b[38;5;23m:...\x1b[0m\x1b[38;5;78m#%%%\x1b[0m"
        "\x1b[38;5;194m@@@@\x1b[0m\x1b[38;5;176m@\x1b[0m"
    )


def test_no_line_is_wider_than_72_columns_or_ends_with_a_space() -> None:
    for line in str(banners.Banner()).splitlines():
        assert len(line) <= 72
        assert line == line.rstrip()
        assert line.isascii()


def test_the_banner_says_nothing_private() -> None:
    # The addresses of the project can contain the name of its author.
    text = str(banners.Banner())
    for address in ("phobos.artykiwi.dev", "github.com/artyyykiwi/phobos"):
        assert address in text
        text = text.replace(address, "")

    assert str(pathlib.Path.home()) not in text
    assert str(programs.ROOT) not in text
    assert platform.node() not in text
    assert getpass.getuser() not in text


def test_the_version_is_the_one_of_the_package() -> None:
    text = programs.ROOT.joinpath("pyproject.toml").read_text(encoding="utf-8")

    assert phobos.__version__ == tomllib.loads(text)["project"]["version"]


class BrokenTerminal(io.StringIO):
    """A terminal that somebody has just closed."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self._error = error

    def isatty(self) -> bool:
        return True

    def write(self, text: str) -> int:
        raise self._error


@pytest.mark.parametrize(
    "error",
    [
        OSError(5, "Input/output error"),
        ValueError("I/O operation on closed file"),
        UnicodeEncodeError("charmap", "x", 0, 1, "no such character"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_terminal_that_breaks_does_not_stop_a_bot(
    monkeypatch, error
) -> None:
    monkeypatch.setattr(sys, "stderr", BrokenTerminal(error))

    banners.show()


class Terminal(io.StringIO):
    """A terminal that somebody looks at."""

    def isatty(self) -> bool:
        return True


def test_the_banner_goes_where_the_log_goes(monkeypatch) -> None:
    printed, logged = Terminal(), Terminal()
    monkeypatch.setattr(sys, "stdout", printed)
    monkeypatch.setattr(sys, "stderr", logged)

    banners.show()

    assert printed.getvalue() == ""
    assert consoles.CODES.sub("", logged.getvalue()) == (
        f"\n{banners.Banner()}\n\n"
    )


def test_a_program_without_stderr_shows_no_banner(monkeypatch) -> None:
    monkeypatch.setattr(sys, "stderr", None)

    banners.show()


def test_a_stderr_that_can_only_write_gets_no_banner(monkeypatch) -> None:
    window = consoles.Window()
    monkeypatch.setattr(sys, "stderr", window)

    banners.show()

    assert window.text == ""


@pytest.mark.parametrize(
    ("missing", "is_shown"),
    [(0, True), (1, False), (None, True)],
    ids=["wide enough", "too narrow", "says no width"],
)
def test_a_narrow_terminal_shows_no_moon_in_pieces(
    monkeypatch, missing, is_shown
) -> None:
    termios = pytest.importorskip("termios")
    widest = max(map(len, str(banners.Banner()).splitlines()))
    columns = 0 if missing is None else widest - missing
    screen, inside = os.openpty()
    termios.tcsetwinsize(inside, (24, columns))
    with open(inside, "w", encoding="utf-8") as stream:
        monkeypatch.setattr(sys, "stderr", stream)
        banners.show()
    written = consoles.read_all(screen).decode()
    os.close(screen)

    assert (MOON in consoles.CODES.sub("", written)) == is_shown
    assert bool(written) == is_shown


# A real process.


async def test_a_terminal_shows_the_banner_and_then_the_log(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    async with screens.showing(room, write_program()) as screen:
        await screen.wait_for("Uploaded 1 command")
        screen.send_signal(signal.SIGINT)
        assert await screen.wait() == 0

    first, empty, *lines = screen.lines
    banner, log = lines[:10], lines[11:]
    assert (first, empty, lines[10]) == ("What the bot prints", "", "")
    assert banner == str(banners.Banner()).splitlines()
    assert [line[20:] for line in log[:-1]] == [
        f"INFO    phobos.bot       Phobos {phobos.__version__} on Python "
        f"{platform.python_version()}",
        "INFO    phobos.gateway   Connecting to Discord",
        "INFO    phobos.gateway   Connected to Discord",
        "INFO    phobos.bot       Online as bot in 0 servers",
        "INFO    phobos.bot       Uploaded 1 command",
        "INFO    phobos.bot       The bot ends. Press Ctrl+C again to stop it "
        "at once",
        "INFO    phobos.bot       The bot has ended",
    ]
    assert log[-1] == "The program goes on"
    assert str(banners.Banner(color=True)) in screen.text


async def test_a_pipe_gets_one_line_and_no_escape_code(
    room, write_program
) -> None:
    async with programs.running(room, write_program()) as program:
        await program.read_until("Uploaded 1 command")
        program.send_signal(signal.SIGTERM)
        assert await program.wait() == 0

    assert MOON not in program.written
    assert "\x1b" not in program.written
    assert program.written.splitlines()[1].endswith(
        f"INFO    phobos.bot       Phobos {phobos.__version__} on Python "
        f"{platform.python_version()}"
    )


@pytest.mark.parametrize("name", ["NO_COLOR", "TERM"])
async def test_the_banner_has_colors_only_if_the_log_has(
    room, write_program, name
) -> None:
    pytest.importorskip("pty")
    program = write_program()
    async with screens.showing(room, program, **{name: "dumb"}) as screen:
        await screen.wait_for("Uploaded")

    assert str(banners.Banner()) in screen.text
    assert "\x1b" not in screen.text


async def test_a_bot_that_cannot_start_shows_its_mistakes_and_no_picture(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(
        more="@app.listen()\n"
        "async def on_join(event: events.GuildMemberAdd) -> None: ..."
    )
    async with screens.showing(room, program) as screen:
        assert await screen.wait() == 1

    assert MOON not in screen.plain
    assert screen.lines[1].endswith(f"on Python {platform.python_version()}")
    assert "on_join would never hear" in screen.lines[-1]
    assert "The bot has ended" not in screen.text  # It never began.


async def test_a_mistake_after_the_banner_is_the_last_thing_on_the_screen(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(
        prepare='lambda: app.plugins.load_file("no.such.file")'
    )
    async with screens.showing(room, program) as screen:
        assert await screen.wait() == 1

    assert screen.plain.index(MOON) < screen.plain.index("Traceback")
    assert "There is no such file" in screen.lines[-1]


async def test_what_the_function_of_run_may_still_share_is_no_mistake(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(
        more="from phobos import shared\n"
        "class Database: ...\n"
        "@app.listen()\n"
        "async def hears(event: events.Ready, base: shared.Shared[Database])"
        " -> None: ...\n"
        "async def prepare(): app.share(Database, Database())",
        prepare="prepare",
    )
    async with screens.showing(room, program) as screen:
        await screen.wait_for("Online as")

    assert MOON in screen.plain


async def test_a_refused_token_is_in_the_log_and_at_the_end(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    async with screens.showing(
        room, write_program(), DISCORD_TOKEN="another-token"
    ) as screen:
        assert await screen.wait() == 1

    (line,) = [each for each in screen.lines if " ERROR " in each]
    assert "The gateway stopped. Discord closed the gateway with 4004" in line
    assert "The token is wrong" in screen.lines[-1]
    assert "another-token" not in screen.text


async def test_a_program_can_turn_off_both(room, write_program) -> None:
    pytest.importorskip("pty")
    program = write_program(", logs=None, banner=False")
    async with screens.showing(room, program) as screen:
        await fake_discord.until(room.uploads, seconds=20)
        screen.send_signal(signal.SIGTERM)
        assert await screen.wait() == 0

    assert screen.text == "What the bot prints\nThe program goes on\n"


async def test_the_banner_can_go_and_the_log_stays(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(', logs="DEBUG", banner=False')
    async with screens.showing(room, program) as screen:
        await screen.wait_for("Uploaded")

    text = "\n".join(screen.lines)
    assert MOON not in text
    assert "DEBUG   phobos.gateway   The event READY came" in text


async def test_with_debug_the_banner_still_comes_first(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(', logs="DEBUG"')
    async with screens.showing(room, program) as screen:
        await screen.wait_for("Uploaded")

    assert screen.lines[1:12] == ["", *str(banners.Banner()).splitlines()]


async def test_a_program_with_its_own_logging_keeps_it(
    room, write_program
) -> None:
    own = 'logging.basicConfig(level="INFO", format="mine: %(message)s")'
    program = write_program(', logs="DEBUG"', own)
    async with programs.running(room, program) as running:
        await running.read_until("Uploaded")
        running.send_signal(signal.SIGTERM)
        assert await running.wait() == 0

    printed, *lines, end = running.written.splitlines()
    assert (printed, end) == ("What the bot prints", "The program goes on")
    assert lines
    assert all(line.startswith("mine: ") for line in lines)
    assert "The event" not in running.written


async def test_start_sets_up_no_log_and_shows_no_banner(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    program = write_program(more=OWN_LOOP)
    async with screens.showing(room, program) as screen:
        assert await screen.wait() == 0

    assert screen.lines == ["[]"]


async def test_start_logs_the_version_for_those_who_set_up_a_log(
    room, caplog
) -> None:
    caplog.set_level(logging.INFO)
    async with room.running(room.make_bot()):
        pass

    assert caplog.messages[0] == (
        f"Phobos {phobos.__version__} on Python {platform.python_version()}"
    )


async def test_a_code_page_without_a_character_does_not_stop_the_bot(
    room, write_program
) -> None:
    pytest.importorskip("pty")
    room.discord.ready["user"] = {"id": "1", "username": "kiwi 你好"}
    async with screens.showing(
        room, write_program(), PYTHONIOENCODING="cp437"
    ) as screen:
        await screen.wait_for("Uploaded")
        screen.send_signal(signal.SIGTERM)
        assert await screen.wait() == 0

    assert MOON in screen.plain
    assert "Online as kiwi \\u4f60\\u597d in 0 servers" in screen.text


@pytest.mark.parametrize(
    ("change", "has_log"),
    [
        ("sys.stderr = None", False),
        ("sys.stderr.close()", False),
        ("sys.stderr = Window()", True),
    ],
)
async def test_a_strange_stderr_does_not_stop_a_bot(
    room, write_program, change, has_log
) -> None:
    window = """
import sys
class Window:
    write = sys.stdout.write
    flush = sys.stdout.flush
"""
    program = write_program(more=window + change)
    async with programs.running(room, program) as running:
        await running.read_until("What the bot prints")
        await fake_discord.until(room.uploads, seconds=20)
        running.send_signal(signal.SIGTERM)
        assert await running.wait() == 0

    printed, *lines, end = running.written.splitlines()
    assert (printed, end) == ("What the bot prints", "The program goes on")
    assert bool(lines) == has_log


def test_a_wrong_level_raises_before_the_bot_connects() -> None:
    app = bot.Bot(bot_room.TOKEN, logs="LOUD")

    with pytest.raises(ValueError, match="'LOUD' is no level"):
        app.run()


async def test_run_inside_a_loop_sets_up_nothing(capsys) -> None:
    app = bot.Bot(bot_room.TOKEN)

    with consoles.new_program() as root:
        with pytest.raises(errors.StartError, match=r"await app\.start\(\)"):
            app.run()

        assert root.handlers == []
    assert capsys.readouterr() == ("", "")
