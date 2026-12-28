"""The pages of the website name only what exists, and lead somewhere."""

import contextlib
import functools
import importlib
import inspect
import re
import tomllib
import types
import typing
from xml.etree import ElementTree

import pytest

from phobos import events
from project import page_code
from project import pages
from project import prelude

PAGES = pages.read_all()
REFERENCE = [page for page in PAGES if page.name.startswith("reference/")]
CONFIGURATION = pages.ROOT.joinpath("mkdocs.yml").read_text(encoding="utf-8")
STYLE = pages.DOCS.joinpath("assets", "phobos.css").read_text(encoding="utf-8")
DRAWINGS = sorted(pages.DOCS.joinpath("assets", "diagrams").glob("*.svg"))
# A page can write `guild.name` without saying where the guild is from.
OBJECTS = {"app", "rest", "context", "event", "guild", "channel", "message"}
OBJECTS |= {"member", "role", "user"}
FILES = (".py", ".toml", ".md", ".service", ".json", ".log", ".db", ".yml")
# What a drawing is made of, and what would not fit light and dark.
SHAPES = {"svg", "g", "path", "rect", "circle", "text", "tspan"}
LOOKS = {"style", "id", "fill", "stroke", "font-size", "font-family"}
# Where GitHub keeps the files of this project.
REPOSITORY = "https://github.com/artyyykiwi/phobos/"
# This page exists only here. It shows that the tests find mistakes.
MISTAKES = pages.Page(
    "mistakes.md",
    """\
# Mistakes

`rest.send_message`, ``app.strat()``, `event.emoji`, `event.emojy` and
`await event.respnd("x")`. Also `events.MessageCreated` and `phobos.gate`.

[One][phobos.events.MessageCreate] and [two][phobos.events.MessageCreated].

[Here](index.md), [gone](gone.md),
[here](https://github.com/artyyykiwi/phobos/blob/main/examples/ping.py) and
<https://github.com/artyyykiwi/phobos/blob/main/examples/gone.py>.
""",
)

each_page = pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)


def find(path: str) -> object:
    """Returns what a name such as `events.MessageCreate.author` means.

    The result is the thing itself, or its type if only a running bot
    has the thing. `Any` stands for a type that nobody can tell.

    Raises:
        AttributeError: Nothing has this name.
    """
    first, *others = path.removeprefix("phobos.").split(".")
    if first == "event":
        return find_in_events(".".join(others))
    if first in OBJECTS:
        found = getattr(prelude, first)
    elif first in page_code.PARTS:
        found = importlib.import_module(f"phobos.{first}")
    else:
        raise AttributeError(f"Phobos has no part {first!r}.")
    for name in others:
        if found is typing.Any:
            return found
        if name.startswith("_"):
            raise AttributeError(f"{name!r} in `{path}` is private.")
        found = find_inside(found, name)
    return found


def find_in_events(name: str) -> object:
    """Returns what `event.emoji` means. Each page has other events."""
    for kind in events.KINDS.values():
        with contextlib.suppress(AttributeError):
            return find(f"events.{kind.__name__}.{name}")
    raise AttributeError(f"No event has {name!r}.")


def find_inside(owner: object, name: str) -> object:
    """Returns an attribute, or its type if only a running bot has it."""
    if inspect.ismodule(owner):
        return getattr(owner, name)
    kind = owner if inspect.isclass(owner) else type(owner)
    static = inspect.getattr_static(kind, name, None)
    if isinstance(static, property):
        return find_type(static.fget, "return")
    if isinstance(static, functools.cached_property):
        return find_type(static.func, "return")
    if any(
        name in getattr(base, "__annotations__", ()) for base in kind.__mro__
    ):
        return find_type(kind, name)
    if owner is kind and static is None and is_set_later(kind, name):
        return typing.Any
    return getattr(owner, name)


def find_type(owner: object, name: str) -> object:
    """Returns the type behind a colon or an arrow."""
    try:
        return simplify(typing.get_type_hints(owner)[name])
    except NameError:  # Only a type checker can read some modules.
        return typing.Any


def simplify(hint: object) -> object:
    """Returns the class in a type such as `User | None`."""
    if isinstance(hint, typing.TypeAliasType):
        return simplify(hint.__value__)
    choices = [one for one in typing.get_args(hint) if one is not type(None)]
    is_union = typing.get_origin(hint) in {typing.Union, types.UnionType}
    return simplify(choices[0]) if is_union else hint


def is_set_later(kind: type, name: str) -> bool:
    """Whether the `__init__` of a class gives this to its objects."""
    return any(
        re.search(rf"\bself\.{name}\b.* = ", inspect.getsource(base))
        for base in kind.__mro__
        if base.__module__.startswith("phobos.")
    )


def list_public_names() -> dict[str, object]:
    """Returns everything that `from phobos import ...` gives people."""
    found = {}
    for part in sorted(page_code.PARTS):
        module = importlib.import_module(f"phobos.{part}")
        names = getattr(module, "__all__", None) or [
            name
            for name, value in list(vars(module).items())
            if not name.startswith("_") and is_defined_in(module, name, value)
        ]
        found |= {
            f"phobos.{part}.{name}": find(f"{part}.{name}") for name in names
        }
    return found


def is_defined_in(module, name: str, value: object) -> bool:
    if inspect.ismodule(value):
        return False
    home = getattr(value, "__module__", module.__name__)
    return home == module.__name__ or name in module.__annotations__


def find_wrong_names(page) -> list[str]:
    """Write `<code>commands.Bot</code>` for a name of another library."""
    problems = []
    for text in re.findall(r"`+([^`\n]+)`+", page.prose):
        name = re.fullmatch(r"(?:await |@)?(\w+(?:\.\w+)+)(?:\(.*\))?", text)
        if name is None or name[1].endswith(FILES):
            continue
        if name[1].split(".")[0] not in {"phobos", *OBJECTS, *page_code.PARTS}:
            continue
        try:
            find(name[1])
        except AttributeError as error:
            problems.append(f"`{text}`: {error}")
    return problems


def find_wrong_references(page) -> list[str]:
    problems = []
    for path in re.findall(r"\]\[(phobos\.[^\]]*)\]", page.prose):
        try:
            find(path)
        except AttributeError as error:
            problems.append(f"[{path}]: {error}")
    return problems


def find_dead_links(page) -> list[str]:
    """The build of the website also knows the headings."""
    folder = (pages.DOCS / page.name).parent
    links = [
        link
        for link in re.findall(r"\]\(([^)#\s]+)", page.prose)
        if "://" not in link and not folder.joinpath(link).is_file()
    ]
    # GitHub shows the files of this project under these addresses.
    files = re.findall(
        r"github\.com/artyyykiwi/phobos/(?:blob|tree)/([^)>#\s]+)", page.prose
    )
    return links + [
        file
        for file in files
        if not file.startswith("main/")
        or not pages.ROOT.joinpath(file.removeprefix("main/")).exists()
    ]


@each_page
def test_every_name_on_the_page_exists(page) -> None:
    problems = find_wrong_names(page)

    assert not problems, "\n".join(problems)


@each_page
def test_every_link_to_the_reference_names_something(page) -> None:
    problems = find_wrong_references(page)

    assert not problems, "\n".join(problems)


@each_page
def test_every_link_to_a_file_leads_somewhere(page) -> None:
    problems = find_dead_links(page)

    assert not problems, "\n".join(problems)


def test_a_wrong_name_or_link_is_found() -> None:
    names = [text.split(": ")[0] for text in find_wrong_names(MISTAKES)]

    assert names == [
        "`app.strat()`",
        "`event.emojy`",
        '`await event.respnd("x")`',
        "`events.MessageCreated`",
        "`phobos.gate`",
    ]
    assert len(find_wrong_references(MISTAKES)) == 1
    assert find_dead_links(MISTAKES) == ["gone.md", "main/examples/gone.py"]


@pytest.mark.parametrize("path", DRAWINGS, ids=lambda path: path.name)
def test_everybody_can_read_the_drawing(path) -> None:
    """On a phone, in light and in dark, and with a screen reader."""
    drawing = ElementTree.fromstring(path.read_text(encoding="utf-8"))
    pieces = list(drawing.iter())
    used = {name for one in pieces for name in one.get("class", "").split()}
    drawn = {
        path.partition(":")[0]
        for page in PAGES
        for path in re.findall(
            r'--8<-- "docs/assets/diagrams/(.+?)"', page.text
        )
    }

    assert drawing.get("viewBox", "").startswith("0 0 360 ")
    assert drawing.get("role") == "img"
    assert drawing.get("aria-label")
    assert {one.tag.partition("}")[2] for one in pieces} <= SHAPES
    assert not {name for one in pieces for name in one.keys()} & LOOKS, (
        "The colors come from the classes in phobos.css."
    )
    assert used <= set(
        re.findall(r"^\.diagram \.([a-z]+)", STYLE, re.MULTILINE)
    )
    assert path.name in drawn, "No page includes it."


def test_the_drawing_of_the_parts_has_every_layer() -> None:
    drawing = pages.DOCS / "assets" / "diagrams" / "parts-layers.svg"
    texts = ElementTree.parse(drawing).iterfind(".//*[@class='code']")
    drawn = " ".join(str(one.text) for one in texts).replace("·", " ").split()
    project = tomllib.loads(pages.ROOT.joinpath("pyproject.toml").read_text())
    layers = project["tool"]["importlinter"]["contracts"][0]["layers"]

    for layer in layers:
        names = re.findall(r"\w+", layer)
        assert set(drawn[: len(names)]) == set(names)
        del drawn[: len(names)]
    assert not drawn


def test_every_page_is_in_the_navigation_once() -> None:
    _, _, navigation = CONFIGURATION.partition("\nnav:\n")
    listed = re.findall(
        r"- (?:[^:\n]+: )?(\S+\.md)$", navigation, re.MULTILINE
    )

    assert sorted(listed) == sorted(page.name for page in PAGES)


def test_the_icons_exist_in_both_builders() -> None:
    """Zensical is new. If it ends, mkdocs-material reads the same file."""
    icons = re.findall(r"\bicon: (\w+)/", CONFIGURATION)

    assert icons
    assert set(icons) <= {"material", "fontawesome", "octicons", "simple"}


def test_every_page_starts_with_its_title() -> None:
    wrong = [
        page.name for page in PAGES if not re.match(r"# [^\n]+\n\n", page.text)
    ]

    assert not wrong, "\n".join(wrong)


def find_placed() -> list[str]:
    """Returns every name that the reference explains."""
    return [
        path
        for page in REFERENCE
        for path in re.findall(r"^#+ ::: (\S+)$", page.text, re.MULTILINE)
    ]


def test_the_reference_has_a_place_for_every_public_name() -> None:
    """If this fails, add the line that it names to the right page.

    Some things have two names, such as `commands.string` and
    `options.string`. One place is enough for both, and it belongs where
    people meet it.
    """
    placed = find_placed()
    public = list_public_names()
    things = [
        (path.rpartition(".")[2], id(public.get(path))) for path in placed
    ]

    problems = [
        f"{path} is not public." for path in placed if path not in public
    ]
    problems += [
        f"{path} is there twice."
        for path, thing in zip(placed, things, strict=True)
        if things.count(thing) > 1
    ]
    problems += [
        f"Nothing explains {path}. Its line is: ### ::: {path}"
        for path, value in public.items()
        if (path.rpartition(".")[2], id(value)) not in things
    ]

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("theme", ["default", "slate"])
@pytest.mark.parametrize(
    "text",
    [
        "default-fg-color",
        "default-fg-color--light",
        "code-fg-color",
        "primary-fg-color",
        "accent-fg-color",
        "code-hl-comment-color",
        "code-hl-constant-color",
        "code-hl-function-color",
        "code-hl-keyword-color",
        "code-hl-number-color",
        "code-hl-special-color",
        "code-hl-string-color",
    ],
)
def test_every_color_is_easy_to_read(theme, text) -> None:
    # WCAG 2.2 wants a contrast of 4.5 for normal text, at level AA.
    _, _, rest = STYLE.partition(f'[data-md-color-scheme="{theme}"]')
    rules = rest.partition("}")[0]
    colors = dict(re.findall(r"--md-([\w-]+): (#[0-9a-f]{6});", rules))

    for background in (
        "default-bg-color",
        "code-bg-color",
        "accent-fg-color--transparent",
    ):
        assert find_contrast(colors[text], colors[background]) >= 4.5


def find_contrast(one: str, other: str) -> float:
    """Returns the contrast of two colors, as WCAG defines it."""
    darker, lighter = sorted((find_luminance(one), find_luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


def find_luminance(color: str) -> float:
    parts = [int(color[start : start + 2], 16) / 255 for start in (1, 3, 5)]
    red, green, blue = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
        for part in parts
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue
