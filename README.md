# Phobos

An async Discord framework for Python 3.12, 3.13 and 3.14. It is one package, and every part also works alone: only the gateway, only REST, only voice, or only the events.

**Phobos is being written, and most parts are still missing.** It is not on PyPI, and the `phobos` package there is a different project.

## What works today

The parts below work alone, without a bot around them. They are tested against a small Discord that runs on the same computer, and not yet against the real one.

| Part | What it does |
| --- | --- |
| `models` | Every object that Discord sends, as a typed class with helpers such as `user.avatar_url` |
| `gateway` | Connects, stays connected, and yields typed events |
| `restful` | Sends messages and makes any other call, within Discord's limits |
| `layouts` | Builds embeds, polls and layouts, and checks them before they leave |
| `listeners` | Sends events to your functions and classes, in any of six styles |
| `commands` | Slash commands and right clicks, as classes or functions, with checks, cooldowns and answers in time |
| `components` | Buttons, menus, forms and pages that still work after a restart |
| `chat` | The same commands as `!name` in a chat message, with a prefix or a mention of the bot |
| `endpoint` | Takes commands and clicks from your web server, and lets in only what Discord has signed |
| `sharding` | Splits a big bot between several connections, which look like one |
| `cache` | Remembers servers, channels, roles, threads, members or messages, as you choose |
| `tasks` | Runs a function every few minutes, or each day at nine |
| `voice` | Plays and hears sound in a voice channel, always end-to-end encrypted |
| `audio` | Turns a sound file into what `voice` plays |

These small programs show the parts without a bot around them:

- [`examples/parts_alone.py`](examples/parts_alone.py) answers a message, with only `gateway` and `restful`.
- [`examples/chat_alone.py`](examples/chat_alone.py) answers chat commands.
- [`examples/buttons.py`](examples/buttons.py) shows a button, a menu, a form and pages.
- [`examples/endpoint_alone.py`](examples/endpoint_alone.py) answers a slash command over HTTP, without a gateway connection.
- [`examples/voice_alone.py`](examples/voice_alone.py) plays a file in a voice channel.

## Work on Phobos

You need [uv](https://docs.astral.sh/uv/). It creates the virtual environment and installs the exact versions from `uv.lock`.

```bash
uv sync --all-extras
```

Run it again after you pull, or after you change `pyproject.toml` or `uv.lock`.

Run the full check before you call any work done:

```bash
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pyright && uv run lint-imports && uv run pytest -q
```

Run the tests on every supported version of Python:

```bash
(set -e; for version in 3.12 3.13 3.14; do uv run --isolated --all-extras --python $version pytest -q; done)
```

### Check the models

The classes in `phobos.models` are written by hand. A script compares them with Discord's documentation and its API description. It lists every missing field, wrong type and forgotten object:

```bash
git clone --depth 1 https://github.com/discord/discord-api-docs ../discord-api-docs
git clone --depth 1 https://github.com/discord/discord-api-spec ../discord-api-spec
uv run python tools/compare_models --docs ../discord-api-docs --api ../discord-api-spec
```

[`tools/discord_objects.toml`](tools/discord_objects.toml) says which class stands for which object. When Phobos differs on purpose, the reason is there too.
