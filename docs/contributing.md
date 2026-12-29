# Help with Phobos

This page shows how to report a mistake, and how to change something in Phobos yourself. You do not have to be an expert, and your English does not have to be perfect. A wrong word on this website is a good first change.

| You want to | Go to |
| --- | --- |
| ask something, or tell an idea | the [Discord server of Phobos](https://discord.gg/cQVMqGJdb) |
| report a mistake | [Report a mistake](#report-a-mistake) |
| report something dangerous | [Report a security problem](#report-a-security-problem) |
| change a page of this website | [Change this website](#change-this-website) |
| change the code | [Get the code](#get-the-code), and then read on from there |

## Report a mistake

Open [an issue on GitHub](https://github.com/artyyykiwi/phobos/issues). Look first if somebody has reported the same already. A good report has:

- **The smallest program that shows the mistake.** Take away everything that has nothing to do with it. Often you find the reason while you do this.
- **What you expected, and what happened instead.**
- **The whole error**, as text and not as a picture.
- **The versions** of Phobos and Python, and your system. A bot shows all three beside the moon when it starts.
- **The log**, if there is no error. `logs="DEBUG"` [shows every step](guides/errors-and-logging.md#say-more-or-less).

Reports from the real Discord help the most. The tests of Phobos use a small Discord that is made from Discord's documentation. If we have misunderstood something there, no test notices it.

Never post your token, also not in a picture of your code. Phobos does not write it into the log, but your own code can do that. If somebody has seen the token, [reset it](guides/security.md#the-token) first, and write the report after that.

## Report a security problem

Some mistakes help people to do harm, for example:

- a token stands in a log or in an error
- a message pings `@everyone`, and nobody has allowed it
- a person can use a command without the permission that it needs
- [the endpoint](guides/http-endpoint.md) takes a request that is not from Discord
- sound goes into a call without encryption

Do not write about them in an issue, because everybody can read it. Open the [Security page](https://github.com/artyyykiwi/phobos/security) of the project and press **Report a vulnerability**. Only you and the people of the project can read what you write there.

If you do not see the button, or if you have no account on GitHub, go to the [Discord server](https://discord.gg/cQVMqGJdb). Write only that you have found a security problem, and ask who can take the details in private. Do not say in public which part it is, or how it works.

## Get the code

You need [Git](https://git-scm.com/) and [uv](tutorial/first-bot.md#1-install-uv). You need no bot, no token and no account on Discord, because the tests bring their own small Discord.

```bash
git clone https://github.com/artyyykiwi/phobos.git
cd phobos
uv sync --all-extras
```

The last line makes the folder `.venv` and installs the exact versions from `uv.lock`. Run it again each time after you get newer code. If you do not have Python 3.12, uv downloads it. That is the oldest version that Phobos supports, so you notice at once when you use something too new.

If you want to send a change later, press **Fork** on [the page of the project](https://github.com/artyyykiwi/phobos) first. That gives you a copy of your own on GitHub. Then clone your copy, with your name in the address in the place of `artyyykiwi`.

## The full check

Run this before you call any work done:

```bash
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pyright && uv run lint-imports && uv run pytest -q
```

It stops at the first problem. If your terminal does not know `&&`, as the older PowerShell of Windows, run the commands one after the other.

| Command | What it does |
| --- | --- |
| `ruff format .` | brings the code into the right form, also the Python code on the pages of this website. It changes your files |
| `ruff check .` | finds unused imports, lines that are too long, docstrings that are missing, and more |
| `mypy` and `pyright` | check the types in `src` and `examples`, both in strict mode. They find different mistakes |
| `lint-imports` | checks that no part imports something from [a layer above it](how-it-works/phobos-inside.md#the-rule-of-the-layers) |
| `pytest -q` | runs all tests. This takes some minutes |

While you work, one topic is enough. This runs only the tests of the gateway with the word `resume` in their name, and it needs only a few seconds:

```bash
uv run pytest tests/gateway -k resume
```

Phobos supports Python 3.12, 3.13 and 3.14. This runs the tests with another version, and leaves your `.venv` as it is:

```bash
uv run --isolated --all-extras --python 3.14 pytest -q
```

## Where things are

| Place | What is in it |
| --- | --- |
| `src/phobos/` | the package. Each part is one file or one folder |
| `tests/` | the tests, with a folder for each topic |
| `tests/fake_discord/` | the small Discord |
| `tests/project/` | tests of the project itself: its README, its examples, its types, and this website |
| `examples/` | small bots that run. The tests run them too |
| `docs/` | this website |
| `mkdocs.yml` | the settings of the website, and the list of its pages |
| `pyproject.toml` | the packages that Phobos needs, the settings of all tools, and the list of layers |
| `.github/workflows/` | what GitHub runs for each change |

[Inside Phobos](how-it-works/phobos-inside.md) explains the parts, the layers, and the way of an event through them. Read it before you change something in `src`.

A small part is one file, such as `shared.py`. When it has several jobs, it is a folder with one file for each job, such as `gateway`. In a folder, the file `__init__.py` says what is public: it has only a docstring, the imports of the public names, and the list `__all__`. [The one of `hooks`](https://github.com/artyyykiwi/phobos/blob/main/src/phobos/hooks/__init__.py) is a good example. In a part that is one file, every name without a `_` in front of it is public.

## The rules that no tool checks

The tools find most mistakes in style. They do not find these, or not all of them. So look yourself.

### Names and imports

- **Write names out.** It is `Opcode` and not `Op`, and `frame.payload` and not `frame.d`. Where Discord uses short names in its JSON, the short name goes into `msgspec.field(name="d")`.
- **Import modules, and no classes or functions.** Write `from phobos import gateway` and then `gateway.GatewayClient`. So everybody sees where a name is from. Only `typing` and `collections.abc` are different, and the `__init__.py` of a part.
- **Use other parts from outside.** Inside of `gateway`, a file may write `from phobos.gateway import frames`. All other parts use only what `gateway` makes public.
- **Use `if`, and no `match` statements.** Often an early `return` makes the rest shorter.

### What the code does

- **Objects from Discord are frozen.** Never change a model or an event. Make a new one with [`models.replace`][phobos.models.replace].
- **An error says how to fix it.** It names the function or the file, says what is wrong, and what to write instead. Raise a subclass of [`errors.PhobosError`][phobos.errors.PhobosError], and a `ValueError` only for a wrong argument.
- **The log stays clean.** It never holds a token, the text of a message, or what people enter.
- **A new feature works in every style.** Handlers and commands can be functions or classes. All of them end in the same two calls, and [Inside Phobos](how-it-works/phobos-inside.md#the-way-of-an-event) names them.
- **After the first one or two, parameters need their names.** A `*` in the function does that. So a call explains itself, and new parameters break nothing.

This is an error as it should be:

```text
'LOUD' is no level for the log. Write DEBUG, INFO, WARNING, ERROR or CRITICAL.
```

### Text

- **Plain English.** Many people who read a docstring or an error are not native speakers. Write short sentences and common words.
- **A comment says why.** The code says already what it does.

## Write a test

Every change in the code needs a test, and a corrected mistake needs one that shows the mistake. The test goes into the folder of its topic, this one into `tests/models/`. Its name says what is true, and it checks only that:

```python title="test_names.py"
from phobos import models


def test_people_see_the_name_that_a_user_has_chosen() -> None:
    raw = b'{"id": "7", "username": "ada", "global_name": "Ada"}'

    user = models.decode(raw, models.User)

    assert user.display_name == "Ada"
```

- **Look at it failing.** Write the test before the code. Or break the code on purpose, see the test turn red, and undo it. A test that has never failed may test nothing.
- **Take the small Discord and no mock.** `fake_discord.FakeGateway`, `fake_discord.FakeREST` and `fake_discord.FakeVoice` are servers on your computer. They speak the real protocol, and they refuse a lot of what Discord would refuse. [The tests of the gateway](https://github.com/artyyykiwi/phobos/blob/main/tests/gateway/test_gateway.py) show how to use one.
- **Never wait for a fixed time.** A slow computer needs longer. Wait for what must happen, with `await fake_discord.until(...)`. It takes a function that returns whether it has happened, and gives up after 5 seconds.
- **Run it often.** If a new test fails one time in twenty, there is a reason. Find it, and do not make the test weaker.

## Add a new part

This is rare, so talk about it in an issue first. As an example, take a part `moons` that uses only `errors`:

1. Write `src/phobos/moons.py`, or a folder `src/phobos/moons/` with an `__init__.py`.
2. Open `pyproject.toml` and find `layers`. Each line is one layer, and the highest one is on top. Put the part into a line that is above everything that it imports, for example like this:

    ```text
    "(models) | (shared) | (moons)",
    ```

    Parts in the same line do not know each other. So this `moons` can import `errors`, but neither `models` nor `shared`.

3. Run `uv run lint-imports`.
4. Make a page `docs/reference/moons.md`, and add it to `nav` in `mkdocs.yml`. For each public name, it needs a line like this:

    ```text
    ## ::: phobos.moons.find_planet
    ```

5. Does the part need a package that others do not need? Then it has to be an extra, and `MAY_LOAD` in `tests/project/test_imports.py` says which parts may load it.
6. Add the part to the tables in `README.md` and in [Inside Phobos](how-it-works/phobos-inside.md#the-parts). There, it also belongs into the drawing.

If the part needs something from a layer above it, do not import that. Describe it in a small `Protocol`, as [How parts meet](how-it-works/phobos-inside.md#how-parts-meet) shows.

## Change this website

Each page is a Markdown file in `docs/`. Only the reference is different: its text comes from the docstrings in `src/phobos`, so change it there. This shows the website while you write:

```bash
uv run --group docs zensical serve
```

Open `http://localhost:8000` in your browser. When you save a page, the browser shows the new one by itself. After a change in a docstring it takes some seconds longer. Ctrl+C ends it.

This checks one page. Put a part of its file name after `-k`:

```bash
uv run pytest -q tests/project/test_pages.py tests/project/test_page_code.py -k first-bot
```

And this checks all pages, builds the website, and follows every link in it:

```bash
uv run --all-extras --group docs pytest -q tests/project/test_pages.py tests/project/test_page_code.py tests/project/check_site.py
```

### Pages

- The first line is `# ` and the title. After an empty line, one or two sentences say what the page gives.
- A new page also needs a line in `nav` in `mkdocs.yml`.
- A name between backticks must exist, such as `bot.Bot`. The tests look it up. Write a name from another library as `<code>commands.Bot</code>`.
- Link a class to the reference with `` [`bot.Bot`][phobos.bot.Bot] ``. Link a page with its file, such as `[events](guides/events.md)`.

### Code

People copy the code on these pages, so the tests check the types in all Python code, and they run it. The small Discord answers it, so nothing reaches the real one.

- **A block with a file name is a whole program.** The first line is then ```` ```python title="bot.py" ````. It has all its imports, and it runs as it stands.
- **A block without one is a piece.** The tests put in front of it what it uses: the imports, what the blocks above it have defined, and names such as `app`, `rest` and `context`. [prelude.py](https://github.com/artyyykiwi/phobos/blob/main/tests/project/prelude.py) has the list. A piece with an `await` outside of a function is checked for types, but it does not run.
- **Some code cannot be checked**, because it is wrong on purpose, or because it belongs to another library. Then say why. Put this above the block, with an empty line between them:

    ```text
    <!-- unchecked: It is wrong on purpose. -->
    ```

- **Say after the backticks which language it is.** The tests know `python`, `toml`, `json`, `bash`, `powershell`, `text`, `ini` and `docker`.
- **Write no `type: ignore`.** People would copy that too.
- **Read the token from the environment**, with `os.environ["DISCORD_TOKEN"]`. Never write one down, also not an old one.

### Drawings

A drawing is an SVG file in `docs/assets/diagrams`, written by hand. The page includes the file itself, so it gets the colors of the light or the dark theme. The best start is [one that exists](https://github.com/artyyykiwi/phobos/blob/main/docs/assets/diagrams/error-way.svg), and [the page around it](https://github.com/artyyykiwi/phobos/blob/main/docs/guides/errors-and-logging.md).

| Rule | Why |
| --- | --- |
| It is 360 wide: `viewBox="0 0 360 200"`. Only the last number is yours. | It fits on a phone. |
| It has `role="img"`, and an `aria-label` that tells everything in words. | Some people hear the page and do not see it. |
| It has no colors and no fonts of its own, only classes from `docs/assets/phobos.css`. | It is easy to read in light and in dark. |
| The classes `bot`, `discord`, `person` and `problem` stand for the same on every drawing. | People know the colors from the other ones. |

Nothing on this website may come from another server, no picture, no font and no script. So Mermaid does not work here.

## Send your change

Make a branch, and give the commit one short sentence that says what it does:

```bash
git switch -c fix-a-typo
git add docs/faq.md
git commit -m "Fix a typo in the answers"
git push -u origin fix-a-typo
```

The first time, Git may ask who you are. A commit shows your name and your email address to everybody. If you do not want that, GitHub can [give you another address](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) for this.

Then open your copy on GitHub. It offers to make a pull request. Say in it what was wrong and what is different now, and name the issue if there is one.

- **One pull request does one thing.** A small one is easier to read, and it is done sooner.
- **Open an issue before big work.** Do the same before you add or change a public name, and before you need a package that everybody would have to install.
- **Leave the version alone.** It changes only when a new version comes out, and the owner of Phobos does that.

GitHub checks every pull request:

| Name | What it does |
| --- | --- |
| Tests | runs all tests on Linux, with Python 3.12, 3.13 and 3.14. "The whole check" beside them runs everything else from [the full check](#the-full-check) |
| Website | checks every page and builds the website. It is published only when the change is in `main` |

A new push to the same branch starts the checks again.

## License

Phobos has [the MIT license](https://github.com/artyyykiwi/phobos/blob/main/LICENSE), and what you send gets the same one. So send only what you have written yourself. You can learn from other libraries, but do not copy their code.

## What goes wrong

### `Failed to spawn: pytest`

The packages for the tests are missing. Run `uv sync --all-extras`.

### `1 file would be reformatted`

The check on GitHub does not change your files, it only complains. Run `uv run ruff format .` and make another commit.

### `The following modules are not listed as layers`

There is a new part, and `layers` in `pyproject.toml` does not name it. [Add a new part](#add-a-new-part) shows where it belongs.

### `phobos.moons is not allowed to import phobos.events`

An import points up. Move the part to a higher line, if that is right for it. If not, describe what it needs in [a `Protocol`](how-it-works/phobos-inside.md#how-parts-meet).

### `Nothing explains phobos.moons.find_planet. Its line is: ### ::: phobos.moons.find_planet`

The function is public, but the reference does not have it. Copy the line into the right page in `docs/reference`. If people should not use the function, take it out of `__all__`, or give it a `_` in front.

### ``The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.``

You have changed the packages in `pyproject.toml`. Run `uv lock`, and put `uv.lock` into your commit too. With `uv add` and `uv remove`, this happens by itself.

### `Address already in use`

Something else uses this port, often a preview that still runs in another terminal. Take another port with `uv run --group docs zensical serve --dev-addr localhost:8001`.

### A test fails, but I have not touched that code

Run it alone, with its name after `-k`. If it also fails without your change, open an issue with everything that pytest has written.

### The checks of my pull request do not start

If it is your first one, they wait until somebody from the project has looked at it and starts them.

## Next

- [Inside Phobos](how-it-works/phobos-inside.md) shows how the parts work together.
- [Testing](guides/testing.md) is about tests for your own bot.
- [The Discord server](https://discord.gg/cQVMqGJdb) is the place for every other question.
