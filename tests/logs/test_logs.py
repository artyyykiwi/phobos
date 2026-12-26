"""The log is easy to read, and nobody can fake a line in it."""

import datetime
import inspect
import io
import logging
import re
import sys
import threading

import pytest

from logs import consoles
from phobos import logs

NOON = datetime.datetime(2026, 12, 27, 12, 31, 5).timestamp()
GREY, PINK = "\x1b[38;5;244m", "\x1b[38;5;133m"
END = "\x1b[0m"


def make_record(
    message: str,
    *arguments: object,
    name: str = "phobos.gateway.connection",
    level: int = logging.INFO,
    error: BaseException | None = None,
) -> logging.LogRecord:
    trace = error and (type(error), error, error.__traceback__)
    record = logging.LogRecord(
        name, level, "file.py", 1, message, arguments, trace
    )
    record.created = NOON
    return record


def write(*args, color: bool = False, **more) -> str:
    return logs.Formatter(color=color).format(make_record(*args, **more))


def fail(text: str) -> Exception:
    """Returns an error with a traceback."""
    try:
        raise LookupError(text)
    except LookupError as error:
        return error


# One line for each record.


@pytest.mark.parametrize(
    ("name", "level", "line"),
    [
        (
            "phobos.gateway.connection",
            logging.INFO,
            "2026-12-27 12:31:05 INFO    phobos.gateway   It works",
        ),
        (
            "phobos.bot",
            logging.WARNING,
            "2026-12-27 12:31:05 WARNING phobos.bot       It works",
        ),
        (
            "my_bot.plugins.reports",
            logging.ERROR,
            "2026-12-27 12:31:05 ERROR   my_bot.plugins.reports It works",
        ),
        (
            "phobos",
            logging.CRITICAL,
            "2026-12-27 12:31:05 CRITICAL phobos           It works",
        ),
    ],
)
def test_a_record_is_one_line_with_aligned_columns(name, level, line) -> None:
    assert write("It %s", "works", name=name, level=level) == line


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("phobos.plugins.running.uses", "phobos.plugins"),
        ("phobos.logs", "phobos.logs"),
        ("phobos", "phobos"),
        ("phobos_music.players.queue", "phobos_music.players.queue"),
        ("my.phobos.part", "my.phobos.part"),
        ("aiohttp.access", "aiohttp.access"),
    ],
)
def test_only_loggers_of_phobos_are_shown_by_their_part(name, shown) -> None:
    assert write("x", name=name).split()[3] == shown


def test_a_traceback_is_set_apart_below_its_line() -> None:
    first, *others = write("/x failed", error=fail("no row")).splitlines()

    assert first.endswith("/x failed")
    assert others[0] == "    Traceback (most recent call last):"
    assert others[-1] == "    LookupError: no row"
    assert all(line.startswith("    ") for line in others)


def test_the_stack_is_shown_if_somebody_asks_for_it() -> None:
    record = make_record("Here")
    record.stack_info = "Stack (most recent call last):\n  File x"

    text = logs.Formatter().format(record)

    assert text.splitlines()[1:] == [
        "    Stack (most recent call last):",
        "      File x",
    ]


# Nobody can fake a line, or change the terminal.


def test_text_with_line_breaks_cannot_look_like_another_line() -> None:
    fake = "hi\n2026-12-27 12:31:05 ERROR   phobos.bot       I was hacked"

    for text in (
        write("%s", fake),
        write("x", error=fail(fake)),
        write("x", name=fake),
    ):
        first, *others = text.split("\n")
        assert first.startswith("2026-12-27 12:31:05 INFO")
        assert others
        assert all(line.startswith("    ") for line in others)


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("\x1b[2J\x1b[31mred", r"\x1b[2J\x1b[31mred"),
        ("\x9b31mred", r"\x9b31mred"),  # C1 is one letter for the same.
        ("real\rfake", r"real\rfake"),
        (
            "\x00\x07\x08\x0b\x0c\x7f\x80\x85",
            r"\x00\x07\x08\x0b\x0c\x7f\x80\x85",
        ),
        ("gpj.\u202eexe", r"gpj.\u202eexe"),
        (
            "\u061c\u200e\u200f\u202a\u202d\u2066\u2069",
            r"\u061c\u200e\u200f\u202a\u202d\u2066\u2069",
        ),
        ("a\u2028b\u2029c", r"a\u2028b\u2029c"),  # Some viewers break.
        ("half \ud83d", r"half \ud83d"),  # No file can take it.
    ],
)
def test_control_characters_are_shown_as_text(text, shown) -> None:
    for line in (
        write("%s", text),
        write("%s", text, color=True),
        write("x", error=fail(text)),
        write("x", name=text),
    ):
        assert shown in line
        assert consoles.CODES.sub("", line).replace("\n", "").isprintable()


def test_tabs_line_breaks_and_all_languages_stay() -> None:
    text = "a\tb\n\n  c 你好 مرحبا שלום 👩‍🚀 é \\x1b"

    assert write("%s", text).endswith("a\tb\n\n      c" + text.split("c")[1])


# Colors.


@pytest.mark.parametrize(
    ("level", "code"),
    [
        (5, GREY),
        (logging.DEBUG, GREY),
        (logging.INFO, "\x1b[32m"),
        (25, "\x1b[32m"),
        (logging.WARNING, "\x1b[33m"),
        (logging.ERROR, "\x1b[31m"),
        (logging.CRITICAL, "\x1b[1;97;41m"),
        (99, "\x1b[1;97;41m"),
    ],
)
def test_each_level_has_its_color(level, code) -> None:
    name = logging.getLevelName(level)
    line = write("It works", level=level, color=True)

    assert line == (
        f"{GREY}2026-12-27 12:31:05{END} {code}{name:<7}{END} "
        f"{PINK}phobos.gateway  {END} It works"
    )


def test_the_words_are_readable_on_black_and_on_white() -> None:
    line = write("It works", color=True)

    used = [int(number) for number in re.findall(r"38;5;(\d+)m", line)]
    assert len(used) == 2
    assert all(consoles.contrast(color) > 3.9 for color in used)


def test_without_its_colors_a_line_is_the_plain_line() -> None:
    settings = {"error": fail("a\nb"), "level": logging.ERROR}
    painted = write("a\nb", color=True, **settings)

    assert consoles.CODES.sub("", painted) == write("a\nb", **settings)


@pytest.mark.parametrize("is_painted_first", [True, False])
def test_other_handlers_get_no_colors_and_lose_nothing(
    is_painted_first,
) -> None:
    record = make_record("x", error=fail("no row"))
    other = logging.Formatter("%(message)s")
    plain = other.format(make_record("x", error=record.exc_info[1]))
    formatters = [logs.Formatter(color=True), other]
    if not is_painted_first:
        formatters.reverse()

    texts = {type(each): each.format(record) for each in formatters}

    assert texts[logging.Formatter] == plain
    assert "LookupError: no row" in texts[logs.Formatter]
    assert texts[logs.Formatter].count("Traceback") == 1


def test_a_handler_finds_no_traceback_that_this_one_has_kept() -> None:
    # Another formatter would show that one, and not write its own.
    record = make_record("x", error=fail("no row"))

    logs.Formatter().format(record)

    assert record.exc_text is None


def test_a_record_that_came_from_another_process_keeps_its_traceback() -> None:
    # `SocketHandler` sends the text, because no traceback can travel.
    record = make_record("x")
    record.exc_text = "Traceback\nLookupError: no row"

    assert (
        logs.Formatter()
        .format(record)
        .endswith("x\n    Traceback\n    LookupError: no row")
    )


# Where colors work.

PROGRAM = """
import logging
from phobos import logs
logs.setup()
logging.getLogger("phobos.bot.bots").info("It works")
"""
ON_WINDOWS = f"import sys; sys.platform = 'win32'\n{PROGRAM}"


@pytest.mark.parametrize(
    ("variables", "has_colors"),
    [
        ({}, True),
        ({"NO_COLOR": "1"}, False),
        ({"NO_COLOR": ""}, True),  # no-color.org: empty means nothing.
        ({"NO_COLOR": "1", "FORCE_COLOR": "1"}, False),
        ({"TERM": "dumb"}, False),
        ({"TERM": "dumb", "FORCE_COLOR": "1"}, False),
        ({"NO_COLOR": "1", "PYCHARM_HOSTED": "1"}, False),
    ],
)
def test_a_terminal_shows_colors_unless_it_must_not(
    variables, has_colors
) -> None:
    pytest.importorskip("pty")
    screen = consoles.run_in_terminal(PROGRAM, **variables)

    assert ("\x1b" in screen) == has_colors
    assert consoles.CODES.sub("", screen).endswith(
        " INFO    phobos.bot       It works\n"
    )


@pytest.mark.parametrize(
    ("variables", "has_colors"),
    [
        ({}, False),
        ({"FORCE_COLOR": "1"}, True),
        ({"FORCE_COLOR": ""}, False),
        ({"FORCE_COLOR": "1", "NO_COLOR": "1"}, False),
        ({"FORCE_COLOR": "1", "TERM": "dumb"}, False),
        ({"PYCHARM_HOSTED": "1"}, True),
        ({"WT_SESSION": "x"}, False),
    ],
)
def test_a_pipe_gets_no_colors_unless_somebody_wants_them(
    variables, has_colors
) -> None:
    written = consoles.run_in_pipe(PROGRAM, **variables)

    assert ("\x1b" in written) == has_colors
    assert consoles.CODES.sub("", written).endswith("It works\n")


@pytest.mark.parametrize(
    ("variables", "has_colors"),
    [
        ({}, False),
        ({"WT_SESSION": "x"}, True),
        ({"ANSICON": "x"}, True),
        ({"TERM_PROGRAM": "vscode"}, True),
        ({"PYCHARM_HOSTED": "1"}, True),
        ({"WT_SESSION": "x", "NO_COLOR": "1"}, False),
    ],
)
def test_windows_shows_colors_only_where_codes_work(
    variables, has_colors
) -> None:
    pytest.importorskip("pty")
    screen = consoles.run_in_terminal(ON_WINDOWS, **variables)

    assert ("\x1b" in screen) == has_colors


@pytest.mark.parametrize("color", [True, False])
def test_the_program_can_choose_the_colors_itself(color) -> None:
    program = PROGRAM.replace("setup()", f"setup(color={color})")

    written = consoles.run_in_pipe(program, FORCE_COLOR="" if color else "1")

    assert ("\x1b" in written) == color


# Setting it up.


def test_setup_writes_to_stderr_and_leaves_stdout_clean(capsys) -> None:
    with consoles.new_program():
        logs.setup()
        logging.getLogger("my_bot").info("It works")
        logging.getLogger("my_bot").debug("Nobody asked")

    out, err = capsys.readouterr()
    assert out == ""
    assert err.endswith(" INFO    my_bot           It works\n")
    assert err.count("\n") == 1


def test_a_second_setup_changes_nothing(capsys) -> None:
    with consoles.new_program() as root:
        logs.setup("DEBUG")
        logs.setup("ERROR")
        logging.getLogger("my_bot").debug("It works")

        assert len(root.handlers) == 1
        assert root.level == logging.DEBUG
    assert capsys.readouterr().err.count("It works") == 1


def test_a_program_with_its_own_logging_keeps_it() -> None:
    own = logging.StreamHandler(io.StringIO())
    formatter = logging.Formatter("mine: %(message)s")
    own.setFormatter(formatter)
    with consoles.new_program() as root:
        root.addHandler(own)
        root.setLevel(logging.ERROR)

        logs.setup("DEBUG")

        assert root.handlers == [own]
        assert own.formatter is formatter
        assert root.level == logging.ERROR


def test_a_handler_for_phobos_alone_counts_too(monkeypatch) -> None:
    # Otherwise each line of Phobos would be there twice.
    own = logging.NullHandler()
    monkeypatch.setattr(logging.getLogger("phobos"), "handlers", [own])
    with consoles.new_program() as root:
        logs.setup()

        assert root.handlers == []


@pytest.mark.parametrize(
    ("level", "number"),
    [
        ("DEBUG", 10),
        ("INFO", 20),
        ("WARNING", 30),
        ("ERROR", 40),
        ("CRITICAL", 50),
        ("debug", 10),
        (logging.ERROR, 40),
        (5, 5),
    ],
)
def test_setup_takes_the_levels_of_python(level, number) -> None:
    with consoles.new_program() as root:
        logs.setup(level)

        assert root.level == number


@pytest.mark.parametrize(
    "level", ["LOUD", "", "NOTSET", 0, -1, True, False, None, 1.5]
)
@pytest.mark.parametrize("own", [[], [logging.NullHandler()]])
def test_a_wrong_level_names_the_right_ones(level, own) -> None:
    with consoles.new_program() as root:
        root.handlers = [*own]

        with pytest.raises(ValueError, match="DEBUG, INFO, WARNING, ERROR or"):
            logs.setup(level)

        assert root.handlers == own
        assert root.level == logging.WARNING


def test_many_threads_set_it_up_once_and_mix_no_lines(
    capsys, monkeypatch
) -> None:
    meeting = threading.Barrier(8)

    def wait_for_the_others(stream: object) -> bool:
        # Now all of them have seen that there is no handler yet.
        meeting.wait(10)
        return False

    monkeypatch.setattr(
        "phobos.logs.terminals.can_show_colors", wait_for_the_others
    )

    def work(number: int) -> None:
        logs.setup()
        for count in range(100):
            logging.getLogger("my_bot").info("a %d\nb %d", number, count)

    threads = [threading.Thread(target=work, args=[n]) for n in range(8)]
    with consoles.new_program() as root:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len(root.handlers) == 1
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 8 * 100 * 2
    assert all(" INFO    my_bot           a " in line for line in lines[::2])
    assert all(line.startswith("    b ") for line in lines[1::2])


def test_a_terminal_without_a_character_still_gets_the_line() -> None:
    program = PROGRAM.replace("It works", "It works 你好")

    written = consoles.run_in_pipe(program, PYTHONIOENCODING="cp437")

    assert "It works \\u4f60\\u597d" in written


def test_a_program_without_stderr_goes_on(monkeypatch) -> None:
    # `pythonw` on Windows has none.
    monkeypatch.setattr(sys, "stderr", None)

    with consoles.new_program():
        logs.setup()
        logging.getLogger("my_bot").info("Nobody can read this")

    assert not logs.is_terminal(None)
    assert not logs.can_show_colors(None)


def test_a_closed_stream_is_no_terminal() -> None:
    stream = io.StringIO()
    stream.close()

    assert not logs.is_terminal(stream)


@pytest.mark.parametrize("is_closed_first", [True, False])
def test_a_closed_stderr_stops_no_program(
    monkeypatch, is_closed_first
) -> None:
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stream)
    if is_closed_first:
        stream.close()

    with consoles.new_program():
        logs.setup()
        stream.close()
        logging.getLogger("my_bot").error("Nobody can read this")


def test_a_stderr_that_can_only_write_gets_a_plain_log(monkeypatch) -> None:
    window = consoles.Window()
    monkeypatch.setattr(sys, "stderr", window)

    with consoles.new_program():
        logs.setup()
        logging.getLogger("my_bot").info("It works")

    assert window.text.endswith(" INFO    my_bot           It works\n")
    assert "\x1b" not in window.text


def test_a_mistake_in_a_line_is_still_shown(capsys) -> None:
    with consoles.new_program():
        logs.setup()
        logging.getLogger("my_bot").info("%d servers", "three")

    assert "Message: '%d servers'" in capsys.readouterr().err


def test_a_formatter_alone_writes_a_clean_file(tmp_path) -> None:
    file = tmp_path / "bot.log"
    handler = logging.FileHandler(file, encoding="utf-8")
    handler.setFormatter(logs.Formatter())

    handler.handle(make_record("half \ud83d \x1b[31m é"))
    handler.close()

    assert file.read_text(encoding="utf-8") == (
        "2026-12-27 12:31:05 INFO    phobos.gateway   "
        "half \\ud83d \\x1b[31m é\n"
    )


def test_the_example_of_the_formatter_fills_the_terminal_and_a_file(
    tmp_path,
) -> None:
    text = inspect.getdoc(logs.Formatter)
    assert text is not None
    example = inspect.cleandoc("\n" + text.partition("Example:")[2])
    program = f"""
import logging, os
from phobos import logs
os.chdir({str(tmp_path)!r})
{example}
logs.setup("ERROR")  # As `app.run()` does it later.
logging.getLogger("phobos.bot").info("It works")
"""
    written = consoles.run_in_pipe(program)

    assert written.endswith(" INFO    phobos.bot       It works\n")
    file = tmp_path / "bot.log"
    assert file.read_text(encoding="utf-8") == written
