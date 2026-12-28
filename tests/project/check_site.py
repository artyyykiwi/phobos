r"""The whole website can be built, and it shows what it should.

The build takes some seconds and needs more packages than Phobos. So a
normal test run leaves this file out. This checks a page completely:

    uv run --all-extras --group docs pytest -q tests/project/test_pages.py \
        tests/project/test_page_code.py tests/project/check_site.py

The finished website is in site/ after that.
"""

import collections
import html
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse

import msgspec
import pytest

from project import pages
from project import test_pages

SITE = pages.ROOT / "site"
HOME = "https://phobos.artykiwi.dev/"
COMMENT = re.compile(r"/\*.*?\*/|<!--.*?-->", re.DOTALL)
# A browser loads what these name. An `<a>` needs a click first.
TAG = re.compile(r"<(?!a\b)[a-z][^>]*>")
ADDRESS = re.compile(r"(?:https?:)?//[\w.-]+\.\w[^\s\"')]*")
# Our own, the name of a format, and a note about a license.
HARMLESS = (HOME, "http://www.w3.org/", "https://fontawesome.com")
# Zensical loads these only for a page that uses them, from a server
# that is not ours.
LOADED_LATER = re.compile(
    r'class="(?:mermaid|glightbox)|data-md-component="source"'
)


@pytest.fixture(scope="module")
def output() -> str:
    """Builds the website, and returns what the builder has said."""
    if importlib.util.find_spec("zensical") is None:
        pytest.fail("Start this with `uv run --group docs`, as above.")
    result = subprocess.run(
        [sys.executable, "-m", "zensical", "build", "--clean", "--strict"],
        cwd=pages.ROOT,
        env=os.environ | {"NO_COLOR": "1"},
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
    )
    written = re.sub(r"\x1b\[[\d;]*m", "", result.stdout + result.stderr)
    assert result.returncode == 0, written.partition("Traceback")[0]
    return written


@pytest.fixture(scope="module")
def built(output) -> dict[str, str]:
    """Returns the text of every file that a browser shows or obeys."""
    return {
        path.relative_to(SITE).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(SITE.rglob("*"))
        if path.suffix in {".html", ".css", ".json", ".xml", ".svg"}
    }


def test_the_build_has_no_warning(output) -> None:
    assert "No issues found" in output


def test_every_page_is_there(built) -> None:
    expected = {
        page.name.removesuffix(".md").removesuffix("index").strip("/")
        for page in pages.read_all()
    }

    assert {f"{name}/index.html".strip("/") for name in expected} | {
        "404.html"
    } == {name for name in built if name.endswith(".html")}


def test_every_link_leads_somewhere(built) -> None:
    ids = {
        name: re.findall(r'\bid="([^"]+)"', text)
        for name, text in built.items()
        if name.endswith(".html")
    }
    problems = [
        f"{name}: {place} is there twice."
        for name, places in ids.items()
        for place, count in collections.Counter(places).items()
        if count > 1
    ]
    for name in ids:
        here = HOME + name.removesuffix("index.html")
        # In code on a page, the `<` of a tag is written `&lt;`.
        links = re.findall(r'<[a-z][^<>]*\bhref="([^"]*)"', built[name])
        for link in set(links):
            url = urllib.parse.urlsplit(
                urllib.parse.urljoin(here, html.unescape(link))
            )
            if not HOME.startswith(f"{url.scheme}://{url.netloc}/"):
                continue
            page = url.path.removeprefix("/")
            if not page or page.endswith("/"):
                page += "index.html"
            place = urllib.parse.unquote(url.fragment)
            if not SITE.joinpath(page).is_file() or (
                place and place not in ids[page]
            ):
                problems.append(f"{name}: {link} leads nowhere.")

    assert not problems, "\n".join(problems)


def test_nothing_comes_from_another_server(built) -> None:
    foreign = set()
    for name, text in built.items():
        if not name.endswith((".html", ".css")):
            continue
        loads = COMMENT.sub("", text)
        if name.endswith(".html"):
            loads = "\n".join(TAG.findall(loads))
        foreign |= {
            f"{name}: {address}"
            for address in ADDRESS.findall(loads)
            if not address.startswith(HARMLESS)
        }

    assert not foreign, "\n".join(foreign)


def test_the_browser_would_refuse_another_server(built) -> None:
    wrong = [
        name
        for name, text in built.items()
        if name.endswith(".html")
        and (
            "Content-Security-Policy\" content=\"default-src 'self'"
            not in text
            or LOADED_LATER.search(text)
        )
    ]

    assert not wrong, "\n".join(wrong)


def test_nothing_private_is_on_the_website(built) -> None:
    private = (str(pages.ROOT), str(pathlib.Path.home()), "site-packages")
    wrong = [
        name
        for name, text in built.items()
        if any(place in text for place in private)
    ]

    assert not wrong, "\n".join(wrong)


def test_no_template_has_left_its_code_behind(built) -> None:
    wrong = [
        name
        for name, text in built.items()
        if name.endswith(".html")
        and re.search(
            r"--8&lt;--|<p>:::|\{\{ |&lt;autoref"
            r"|<i> = (?:msgspec\.field|\w+_lib)",
            text,
        )
    ]

    assert not wrong, "\n".join(wrong)


def test_every_signature_can_be_read(built) -> None:
    """The template can hide a sign two times, and then it shows `&#39;`."""
    wrong = [name for name, text in built.items() if "&amp;#" in text]
    section = find_sections(built)["phobos.oauth.OAuthClient"]

    assert not wrong, "\n".join(wrong)
    assert 'url: str = "https://discord.com/api/v10",\n' in strip_tags(section)


def test_every_default_is_something_that_people_can_look_up(built) -> None:
    """A name such as `restful.base.URL` is only for Phobos itself."""
    names = {
        name
        for section in find_sections(built).values()
        for code in re.findall(r"<pre>.*?</pre>", section, re.DOTALL)
        for name in re.findall(
            r" = ([a-zA-Z_.]*[A-Z_]{3,})\b", strip_tags(code)
        )
    }

    public = {
        path.removeprefix("phobos.") for path in test_pages.list_public_names()
    } | {"msgspec"}
    wrong = [
        name
        for name in names
        if name not in public and name.rpartition(".")[0] not in public
    ]

    assert "models.ButtonStyle.SECONDARY" in names
    assert not wrong, "\n".join(wrong)


def test_the_text_about_an_answer_is_in_one_piece(built) -> None:
    """Without a setting, each line of it would be a text of its own."""
    texts = [
        text
        for page in built.values()
        for text in re.findall(
            r'<p class="doc-title">Returns</p>\s*((?:<p>.*?</p>\s*)+)',
            page,
            re.DOTALL,
        )
    ]
    torn = [strip_tags(text) for text in texts if text.count("<p>") > 1]

    assert len(texts) > 40
    assert not torn, "\n\n".join(torn)


def test_no_text_is_made_paler(built) -> None:
    """The theme shows `<small>` so pale that it is hard to read."""
    wrong = [
        name
        for name, text in built.items()
        if name.endswith(".html") and "<small" in text
    ]

    assert not wrong, "\n".join(wrong)


def test_every_class_shows_all_that_it_can_do(built) -> None:
    """Also what it has from another class, public or not."""
    sections = find_sections(built)
    problems = []
    for path, value in test_pages.list_public_names().items():
        if not isinstance(value, type) or path not in sections:
            continue  # Another test wants a place for every name.
        # A link leads to the class that a member is from.
        shown = set(
            re.findall(r'(?:id="|#)phobos\.[\w.]+\.(\w+)"', sections[path])
        )
        problems += [
            f"{path}.{name}"
            for name in list_members(value)
            if name not in shown
        ]

    assert not problems, "\n".join(problems)


def test_every_field_shows_a_type_or_a_value(built) -> None:
    """If this fails, write the type where `__init__` sets the field."""
    fields = find_fields(built)
    wrong = [path for path, text in fields.items() if not {*":="} & {*text}]

    assert not wrong, "\n".join(wrong)
    # `self.rest = rest_client`, and that argument can be None.
    assert fields["phobos.bot.Bot.rest"] == "rest: restful.RESTClient"


def test_every_field_shows_if_people_can_leave_it_out(built) -> None:
    fields = find_fields(built)
    wrong = []
    for path, value in test_pages.list_public_names().items():
        if not (isinstance(value, type) and issubclass(value, msgspec.Struct)):
            continue
        for field in msgspec.structs.fields(value):
            # A field that is from another class has only a link here.
            text = fields.get(f"{path}.{field.name}")
            if text is not None and field.required == (" = " in text):
                wrong.append(f"{path}: {text}")

    assert not wrong, "\n".join(wrong)
    assert fields["phobos.components.TextField.max_length"] == (
        "max_length: int = 4000"
    )


def test_every_type_has_the_name_that_people_write(built) -> None:
    """Without the part, `layouts.Message` would look like another one."""
    names = {
        name
        for text in built.values()
        for code in re.findall(
            r"<pre>.*?</pre>|<p class=\"doc-field\">.*?</p>|<dt>.*?</dt>",
            text,
            re.DOTALL,
        )
        for name in re.findall(
            r'<a [^>]*href="[^"#]*#phobos\.([\w.]+)"[^>]*>([\w.]+)</a>', code
        )
    }

    assert ("layouts.Message", "layouts.Message") in names
    assert ("models.Message", "models.Message") in names
    assert ("errors.CommandError", "errors.CommandError") in names
    # A class can have two names, such as `commands.RoleId` and
    # `options.RoleId`.
    wrong = [
        f"{text} leads to {path}"
        for path, text in names
        if test_pages.find(path) is not test_pages.find(text)
    ]
    assert not wrong, "\n".join(wrong)


@pytest.mark.parametrize(
    ("command", "target"),
    [
        ("UserCommand", "models.User"),
        ("FunctionMessageCommand", "models.Message"),
    ],
)
def test_a_right_click_says_what_it_gets(built, command, target) -> None:
    """It gets a `T`, but only in a base that nobody can look up."""
    section = strip_tags(find_sections(built)[f"phobos.commands.{command}"])

    assert f"target: {target})" in section
    assert "[T]" not in section


def find_sections(built: dict[str, str]) -> dict[str, str]:
    """Returns the part of the reference that belongs to each class."""
    sections = {}
    for name, text in built.items():
        if not name.startswith("reference/"):
            continue
        parts = re.split(r'(?=<h\d id="phobos\.\w+\.\w+" )', text)
        for part in parts[1:]:
            sections[part.partition('id="')[2].partition('"')[0]] = part
    return sections


def find_fields(built: dict[str, str]) -> dict[str, str]:
    """Returns the line of each field, such as `name: str = ''`."""
    return {
        path: strip_tags(line)
        for text in built.values()
        for path, line in re.findall(
            r'<a id="(phobos[\w.]+)"></a>\s*<p class="doc-field">(.*?)</p>',
            text,
            re.DOTALL,
        )
    }


def strip_tags(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def list_members(value: type) -> list[str]:
    """Returns the public names that people can use on a class."""
    names = {}
    for base in value.__mro__:
        if base.__module__.startswith("phobos."):
            names |= dict.fromkeys(vars(base)) | base.__annotations__
    return [name for name in names if not name.startswith("_")]


def test_the_search_finds_every_public_name(built) -> None:
    items = {
        item["location"].rpartition("#")[2]: item
        for item in json.loads(built["search.json"])["items"]
    }
    role = items["phobos.models.Role"]

    assert set(test_pages.find_placed()) - items.keys() == set()
    assert "phobos.restful.RESTClient.create_guild_role" in items
    # What starts with a word comes first, so this is on top for `role`.
    assert strip_tags(role["title"]) == "Role"
    assert strip_tags(role["text"]).startswith("Role models.Role")
