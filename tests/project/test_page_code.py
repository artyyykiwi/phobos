"""The code on the pages of the website is right, and it runs."""

import ast
import asyncio
import functools
import inspect
import json
import logging
import os
import pathlib
import re
import socket
import subprocess
import sys
import tomllib

import aiohttp
from aiohttp import web
import pytest

import fake_discord
from fake_discord import oauth as fake_oauth
from phobos import bot
from phobos import gateway
from phobos import oauth
from phobos import restful
from phobos import sharding
from project import page_code
from project import pages

PAGES = pages.read_all()
# This page exists only here. It shows that the tests find mistakes.
MISTAKES = pages.Page(
    "mistakes.md",
    '''\
```python
await rest.send_mesage(channel_id, "hi")
```

```python
@app.command()
async def ping(context: interactions.Context) -> None:
    """Check that the bot is awake."""
    context.respond("Pong!")
    print("done")
```

```python title="bot.py"
app.run()
```

=== "A tab"

    ```python
    role = await rest.modify_guild_role(guild_id, role.id)
    user = "ada"
    ```

```python
role.nam
```

```python
user.id
```

```python
class Ship:
    """What the next block uses."""
```

```python
Ship().fly()
```

```python
print("hello"
```

```python title="ships.py"
NAME = "Phobos"
```

```python title="fly.py"
import ships
from ships import NAME

ships.NAME.fly()
NAME.fly()
```

<!-- unchecked: It only shows what is wrong. -->

```python
this is not Python
```
''',
)
LANGUAGES = {"python", "toml", "json", "bash", "powershell", "text"}
LANGUAGES |= {"ini", "docker", "java", "javascript"}
_connect = aiohttp.ClientSession.ws_connect
PATHS = os.pathsep.join(str(pages.ROOT / name) for name in ("src", "tests"))
PROGRAMS = [
    pytest.param(page, program, id=program.block.place)
    for page in PAGES
    for program in page_code.build(page)
]


@pytest.fixture(scope="module")
def problems(tmp_path_factory) -> dict[str, list[str]]:
    """Lets mypy read all code at once, and sorts what it finds."""
    pytest.importorskip("mypy")
    folder = tmp_path_factory.mktemp("pages")
    programs = {}
    found: dict[str, list[str]] = {}
    for page in (*PAGES, MISTAKES):
        home = folder / re.sub(r"\W", "_", page.name.removesuffix(".md"))
        written = page_code.build(page)
        for program in list(written):
            try:
                ast.parse(program.code)
            except SyntaxError as error:
                # mypy would say nothing about all the others.
                place = program.find_place(error.lineno or 1)
                found.setdefault(page.name, []).append(f"{place}: {error}")
                written.remove(program)
        page_code.write_for_mypy(written, home)
        programs |= {home.name / program.path: program for program in written}
    result = subprocess.run(
        [
            *(sys.executable, "-P", "-m", "mypy", "--strict"),
            *("--config-file", "", "--python-version", "3.12"),
            *("--cache-dir", pages.ROOT / ".mypy_cache" / "pages"),
            *("--explicit-package-bases", "--no-pretty"),
            ".",  # The cache keeps paths, so they must stay the same.
        ],
        cwd=folder,
        env=os.environ | {"MYPYPATH": PATHS},
        check=False,
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    for path, line, text in re.findall(
        r"^(.+?):(\d+): (error: .*)$", result.stdout, re.MULTILINE
    ):
        program = programs[pathlib.PurePath(path)]
        place = program.find_place(int(line))
        found.setdefault(program.block.page, []).append(f"{place}: {text}")
    return found


def test_the_type_checker_finds_every_mistake(problems) -> None:
    expected = {
        "mistakes.md:2": '"RESTClient" has no attribute "send_mesage"',
        "mistakes.md:9": "must be used",  # The `await` is missing.
        "mistakes.md:14": 'Name "app" is not defined',
        "mistakes.md:25": '"Role" has no attribute "nam"',
        "mistakes.md:29": '"str" has no attribute "id"',
        "mistakes.md:38": '"Ship" has no attribute "fly"',
        "mistakes.md:42": "was never closed",
        "mistakes.md:53": '"str" has no attribute "fly"',
        "mistakes.md:54": '"str" has no attribute "fly"',
    }
    found = dict(one.split(": ", 1) for one in problems[MISTAKES.name])

    assert found.keys() == expected.keys()
    for place, text in expected.items():
        assert text in found[place]


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_the_code_has_the_right_types(problems, page) -> None:
    found = problems.get(page.name, [])

    assert not found, "\n".join(found)


def find_broken_rules(page) -> list[str]:
    problems = []
    if re.search(r'```python.*\n *--8<-- "', page.text):
        problems.append(
            f"{page.name}: Put the path between two lines of --8<--, or "
            "`ruff format` breaks it."
        )
    if re.search(r"^ *(?:~~~|>.*```)", page.text, re.MULTILINE):
        problems.append(
            f"{page.name}: Nobody checks code between ~~~ or in a quote. "
            "Use three backticks."
        )
    for block in page.blocks:
        rules = {
            "This block is empty.": block.lines,
            f"Write one of {sorted(LANGUAGES)} after the backticks.": (
                block.language in LANGUAGES
            ),
            "Say why nobody can check this.": block.unchecked != "",
            "A title is the name of a file.": (
                not block.title or "." in block.title
            ),
            "People copy `type: ignore` too. Make the types right.": (
                "type: ignore" not in block.code
            ),
        }
        problems += [
            f"{block.place}: {rule}"
            for rule, is_kept in rules.items()
            if not is_kept
        ]
        if block.language == "toml" and block.unchecked is None:
            try:
                tomllib.loads(block.code)
            except tomllib.TOMLDecodeError as error:
                problems.append(f"{block.place}: {error}")
        if block.language == "json" and block.unchecked is None:
            try:
                json.loads(block.code)
            except json.JSONDecodeError as error:
                problems.append(f"{block.place}: {error}")
    return problems


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_every_block_follows_the_rules(page) -> None:
    problems = find_broken_rules(page)

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('```python\n--8<-- "examples/ping.py"\n```', "ruff format"),
        ("~~~python\nprint()\n~~~", "backticks"),
        ("> ```python\n> print()\n> ```", "backticks"),
        ("```python\n```", "empty"),
        ("```\nprint()\n```", "after the backticks"),
        ("<!-- unchecked: -->\n\n```python\nprint()\n```", "Say why"),
        ('```python title="bot"\nprint()\n```', "name of a file"),
        ("```python\nint([])  # type: ignore\n```", "types right"),
        ("```toml\nname = Phobos\n```", "Invalid value"),
        ("```json\n{name: 1}\n```", "Expecting property name"),
    ],
)
def test_a_block_that_breaks_a_rule_is_found(text, problem) -> None:
    problems = find_broken_rules(pages.Page("mistakes.md", f"{text}\n"))

    assert len(problems) == 1
    assert problem in problems[0]


@pytest.fixture
async def small_discord(monkeypatch):
    """Leads every client to a Discord on this computer."""
    async with (
        fake_discord.FakeGateway() as discord,
        fake_discord.FakeREST() as api,
    ):
        for client, url in (
            (gateway.GatewayClient, discord.url),
            (sharding.ShardedGateway, discord.url),
            (restful.RESTClient, api.url),
            (oauth.OAuthClient, api.url),
        ):
            monkeypatch.setitem(client.__init__.__kwdefaults__, "url", url)
        # A program without Phobos writes Discord's address itself.
        monkeypatch.setattr(
            aiohttp.ClientSession,
            "ws_connect",
            functools.partialmethod(connect_here, discord.url),
        )
        monkeypatch.setenv("DISCORD_TOKEN", discord.token)
        monkeypatch.setenv("WEBHOOK_URL", api.webhook_url)
        monkeypatch.setenv("DISCORD_CLIENT_ID", f"{fake_oauth.CLIENT_ID}")
        monkeypatch.setenv("DISCORD_CLIENT_SECRET", fake_oauth.SECRET)
        monkeypatch.setenv("COOKIE_KEY", "k" * 43)
        monkeypatch.setenv("OLD_COOKIE_KEY", "o" * 43)
        monkeypatch.setattr(socket, "getaddrinfo", only_this_computer)
        yield discord


@pytest.fixture
def folder(monkeypatch, tmp_path):
    """An empty folder for the files of one page.

    Another page can have files with the same names. So Python forgets
    these after the test.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(tmp_path)
    yield tmp_path
    for name, module in list(sys.modules.items()):
        places = [
            getattr(module, "__file__", ""),
            *getattr(module, "__path__", []),
        ]
        if any(str(place).startswith(str(tmp_path)) for place in places):
            del sys.modules[name]


@pytest.fixture
def same_log():
    """Gives the log back as it was, whatever a page does to it.

    Without this, a page that asks for `DEBUG` changes what the tests
    after it find in the log.
    """
    before = {logger: read_log(logger) for logger in list_loggers()}
    yield
    for logger in list_loggers():
        level, handlers = before.get(logger, (logging.NOTSET, []))
        logger.setLevel(level)
        for handler in read_log(logger)[1]:
            if handler not in handlers:
                logger.removeHandler(handler)
                handler.close()


def list_loggers() -> list[logging.Logger]:
    names = list(logging.Logger.manager.loggerDict)
    return [logging.getLogger(), *map(logging.getLogger, names)]


def read_log(logger) -> tuple[int, list[logging.Handler]]:
    return logger.level, logger.handlers.copy()


def connect_here(http, home, url, **options):
    """Opens a web socket to this computer and not to Discord."""
    return _connect(
        http, url.replace("wss://gateway.discord.gg", home), **options
    )


def only_this_computer(host, *_, **__):
    raise AssertionError(f"A page must not call {host} in a test.")


@pytest.fixture
def run(small_discord, monkeypatch, folder, same_log):
    """Returns a function that runs one program of a page."""

    async def run(page, program) -> None:
        if program.is_waiting:
            compile(program.code, program.block.place, "exec")
            return
        for block in page.blocks:
            if block.title and block.unchecked is None:
                path = folder / block.title
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(block.code, encoding="utf-8")
        loop = asyncio.get_running_loop()

        def wait_for(work):
            work = run_until_connected(small_discord, work)
            return asyncio.run_coroutine_threadsafe(work, loop).result()

        monkeypatch.setattr(
            bot.Bot,
            "run",
            lambda app, prepare=None: wait_for(app.start(prepare)),
        )
        monkeypatch.setattr(asyncio, "run", wait_for)
        monkeypatch.setattr(web, "run_app", lambda *_, **__: None)
        # Every program gets an `app` of its own.
        monkeypatch.delitem(sys.modules, "project.prelude", raising=False)
        file = str(folder / program.path)
        names = {"__name__": "__main__", "__file__": file}

        # It has a thread of its own. So it can wait for one answer and
        # go on, while the small Discord works here.
        code = compile(program.code, program.block.place, "exec")
        await asyncio.to_thread(exec, code, names)
        for name, function in names.items():
            if name.startswith("test_") and inspect.isfunction(function):
                await run_test(function)

    return run


async def run_until_connected(discord, work) -> object:
    """Runs a program until it hears events, or until it is done."""
    count = len(discord.sessions)
    task = asyncio.ensure_future(work)
    try:
        await fake_discord.until(
            lambda: task.done() or len(discord.sessions) > count
        )
        return task.result() if task.done() else None
    finally:
        task.cancel()
        await asyncio.wait([task])


async def run_test(function) -> None:
    """Calls a test that stands on a page, `async` or not."""
    assert not inspect.signature(function).parameters, (
        f"Only pytest can call {function.__name__}, because it has arguments."
    )
    result = function()
    if inspect.isawaitable(result):
        await result


@pytest.mark.parametrize(("page", "program"), PROGRAMS)
async def test_the_code_runs(run, page, program) -> None:
    await run(page, program)


@pytest.mark.parametrize(
    ("code", "problem"),
    [
        ('int("five")', "invalid literal"),
        ('bot.Bot("wrong").run()', "The token is wrong"),
        ('def test_it() -> None:\n    int("five")', "invalid literal"),
        ('async def test_it() -> None:\n    int("five")', "invalid literal"),
        ("def test_it(one: int) -> None:\n    print(one)", "has arguments"),
    ],
)
async def test_code_that_fails_is_found(run, code, problem) -> None:
    page = pages.Page("mistakes.md", f"```python\n{code}\n```\n")

    with pytest.raises(Exception, match=problem):
        await run(page, page_code.build(page)[0])


async def test_a_test_on_a_page_can_be_a_plain_function(run) -> None:
    code = "def test_it() -> None:\n    assert 1 + 1 == 2"
    page = pages.Page("tests.md", f"```python\n{code}\n```\n")

    await run(page, page_code.build(page)[0])


PAGE_WITH_A_LOG = pages.Page(
    "log.md",
    """\
```python title="bot.py"
import logging

logging.getLogger("phobos.restful").setLevel("DEBUG")
logging.getLogger("only_on_this_page").setLevel("DEBUG")
logging.getLogger().addHandler(logging.FileHandler("bot.log"))
```
""",
)


@pytest.fixture
def log_around_a_page():
    """Fails if the log is not the same after the test as before it."""
    before = read_log(logging.getLogger())
    yield
    assert read_log(logging.getLogger()) == before
    assert logging.getLogger("phobos.restful").level == logging.NOTSET
    assert logging.getLogger("only_on_this_page").level == logging.NOTSET


async def test_a_page_leaves_the_log_as_it_was(log_around_a_page, run) -> None:
    page = PAGE_WITH_A_LOG

    await run(page, page_code.build(page)[0])

    assert logging.getLogger("phobos.restful").level == logging.DEBUG


async def test_the_tiny_gateway_client_stays_connected(
    small_discord, monkeypatch, capsys
) -> None:
    """The page says that this program does all that Discord wants."""
    (program,) = [
        program
        for page in PAGES
        for program in page_code.build(page)
        if program.block.title == "tiny_gateway.py"
    ]
    started = []
    monkeypatch.setattr(asyncio, "run", started.append)
    small_discord.heartbeat_interval = 0.1

    exec(program.code, {"__name__": "__main__"})
    task = asyncio.ensure_future(started[0])
    await small_discord.send("GUILD_CREATE", {"id": "10"})
    beats = functools.partial(
        small_discord.connection.payloads, fake_discord.Opcode.HEARTBEAT
    )
    await fake_discord.until(lambda: beats().count(2) >= 5)
    await small_discord.connection.close(4000)
    await task

    assert len(small_discord.connections) == 1
    assert "Discord: 0 GUILD_CREATE 2\n" in capsys.readouterr().out
