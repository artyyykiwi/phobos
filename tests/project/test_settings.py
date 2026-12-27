"""Settings are typed, and a mistake names itself without its value."""

import dataclasses
import datetime
import enum
import pathlib
import sys
import traceback
from typing import Annotated, TypedDict

import msgspec
import pytest

from phobos import errors
from phobos import models
from phobos import settings


class Database(models.Model, frozen=True, kw_only=True):
    url: str
    pool: int = 5


@dataclasses.dataclass(frozen=True)
class Shelf:
    size: int = 1


class Label(TypedDict, total=False):
    color: str


class Mode(enum.Enum):
    QUIET = "quiet"
    LOUD = "loud"


class Config(models.Model, frozen=True, kw_only=True):
    token: models.Secret
    owner: models.Snowflake
    database: Database
    copies: tuple[Database, ...] = ()
    welcome: dict[str, models.Snowflake] = msgspec.field(default_factory=dict)
    names: dict[models.Snowflake, str] = msgspec.field(default_factory=dict)
    places: dict[str, Database] = msgspec.field(default_factory=dict)
    spare: Database | None = None
    pair: tuple[Database, Shelf] | None = None
    spots: frozenset[Database] = frozenset()
    shelf: Shelf = Shelf()
    label: Label = msgspec.field(default_factory=Label)
    main: Annotated[Database | None, msgspec.Meta(title="Main")] = None
    mode: Mode = Mode.QUIET
    volume: Annotated[int, msgspec.Meta(ge=0, le=200)] = 100
    ratio: float = 0.5
    debug: bool = False
    greeting: str = "hello"
    since: datetime.date | None = None
    daily: datetime.time | None = None


GOOD = """
token = "${DISCORD_TOKEN}"
owner = 123456789012345678

[database]
url = "sqlite:///bot.db"
"""


@pytest.fixture(autouse=True)
def environment(monkeypatch) -> None:
    monkeypatch.setenv("DISCORD_TOKEN", "fake-token")
    monkeypatch.delenv("NOT_THERE", raising=False)


@pytest.fixture
def load(tmp_path):
    """Writes a file and loads it."""

    def write_and_load(text: str, kind: type = Config):
        path = tmp_path / "bot.toml"
        path.write_text(text, encoding="utf-8")
        return settings.load(path, kind)

    return write_and_load


@pytest.fixture
def explain(load):
    """Loads a wrong file, and returns what the error says about it."""

    def fail(text: str) -> str:
        with pytest.raises(errors.SettingsError) as caught:
            load(text)
        said = str(caught.value)
        assert "bot.toml: " in said
        # Python prints the errors before this one too, if there are any.
        assert caught.value.__context__ is None
        assert "secret" not in "".join(
            traceback.format_exception(caught.value)
        )
        return said.partition("bot.toml: ")[2]

    return fail


def top(line: str) -> str:
    """Puts a line above the tables of a good file."""
    return line + GOOD


# What works


def test_the_example_from_the_docs(load):
    config = load(GOOD)

    assert config.token.reveal() == "fake-token"
    assert config.owner == 123456789012345678
    assert isinstance(config.owner, models.Snowflake)
    assert config.database == Database(url="sqlite:///bot.db", pool=5)


def test_printing_the_settings_never_shows_the_token(load):
    config = load(GOOD)

    assert "fake-token" not in f"{config} {config!r} {config.token}"
    assert "sqlite" in repr(config)


@pytest.mark.parametrize("kind", [str, pathlib.Path])
def test_a_path_can_be_text_or_an_object(tmp_path, monkeypatch, kind):
    monkeypatch.chdir(tmp_path)
    pathlib.Path("bot.toml").write_text(GOOD, encoding="utf-8")

    assert settings.load(kind("bot.toml"), Config).owner


def test_every_toml_type_arrives(load):
    config = load(
        top("""
since = 2026-12-26
daily = 09:30:00
ratio = 2
debug = true
volume = 7
mode = "loud"
""")
        + """
[welcome]
main = 5
"other" = "6"

[names]
123 = "ada"

[places.home]
url = "x"

[[copies]]
url = "a"

[[copies]]
url = "b"
pool = 1
"""
    )

    assert config.since == datetime.date(2026, 12, 26)
    assert config.daily == datetime.time(9, 30)
    assert (config.ratio, config.debug, config.volume) == (2.0, True, 7)
    assert config.mode is Mode.LOUD
    assert config.welcome == {"main": 5, "other": 6}
    assert config.names == {123: "ada"}
    assert config.places["home"].url == "x"
    assert [each.pool for each in config.copies] == [5, 1]


def test_a_mark_that_some_editors_write_is_ignored(load):
    assert load("\ufeff" + GOOD).owner


# Variables


def test_a_variable_can_stand_inside_a_text(load, monkeypatch):
    monkeypatch.setenv("USER_NAME", "bot")
    monkeypatch.setenv("PASSWORD", "a${USER_NAME}$b\\")
    config = load(
        """
token = "${DISCORD_TOKEN}"
owner = 1
[database]
url = "postgres://${USER_NAME}:${PASSWORD}@home"
[[copies]]
url = "${USER_NAME}"
"""
    )

    # What a variable holds is taken as it is.
    assert config.database.url == "postgres://bot:a${USER_NAME}$b\\@home"
    assert config.copies[0].url == "bot"


def test_a_variable_can_be_a_number_or_an_id(load, monkeypatch):
    monkeypatch.setenv("POOL", "9")
    monkeypatch.setenv("OWNER", "123456789012345678")
    monkeypatch.setenv("DEBUG", "true")
    text = top('debug = "${DEBUG}"') + 'pool = "${POOL}"'
    config = load(text.replace("123456789012345678", '"${OWNER}"'))

    assert config.database.pool == 9
    assert config.owner == 123456789012345678
    assert config.debug is True


def test_an_empty_variable_is_an_empty_text(load, monkeypatch):
    monkeypatch.setenv("GREETING", "")

    assert load(top('greeting = "${GREETING}"')).greeting == ""


@pytest.mark.parametrize("text", ["5$", "$HOME", "$", "$$", "{x}", "a$ {b}"])
def test_a_dollar_sign_alone_is_only_a_dollar_sign(load, text):
    assert load(top(f'greeting = "{text}"')).greeting == text


def test_a_missing_variable_names_itself_and_its_setting(explain):
    assert explain(GOOD.replace("DISCORD_TOKEN", "NOT_THERE")) == (
        "`token` needs the environment variable NOT_THERE, but it is not set."
    )


def test_a_missing_variable_is_the_only_problem_of_its_setting(explain):
    said = explain(GOOD + 'pool = "${NOT_THERE}"')

    assert said.count("database.pool") == 1


def test_all_missing_variables_are_named_at_once(explain, monkeypatch):
    monkeypatch.delenv("DISCORD_TOKEN")
    text = GOOD + '[[copies]]\nurl = "x"\n[[copies]]\nurl = "a ${NOT_THERE}"'

    said = explain(text)

    assert "`token` needs the environment variable DISCORD_TOKEN" in said
    assert "`copies[1].url` needs the environment variable NOT_THERE" in said


@pytest.mark.parametrize("text", ["${", "${}", "${A B}", "a ${TOKEN", "${1}"])
def test_a_broken_variable_names_its_setting(explain, text):
    said = explain(top(f'greeting = "{text}"'))

    assert said.startswith("`greeting` has a `${`")
    assert "such as ${DISCORD_TOKEN}" in said


# Mistakes


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ('volume = "secret"', "`volume`: Expected `int`, got `str`."),
        ("volume = 201", "`volume`: Expected `int` <= 200."),
        ("volume = 1.5", "`volume`: Expected `int`, got `float`."),
        ('spare = "secret"', "`spare`: Expected"),
        ('mode = "secret"', "`mode` cannot have this value."),
        ('since = "secret"', "`since`: Invalid RFC3339 encoded date."),
        ("daily = 2026-12-26", "`daily`: Expected"),
        ("greeting = 5", "`greeting`: Expected `str`, got `int`."),
        ('names = {secret = "x"}', "A name in `names`: Expected an ID."),
        ("welcome = {main = true}", "`welcome[...]`: Expected an ID."),
        ("copies = [{pool = 1}]", "`copies[0].url` is missing."),
    ],
)
def test_a_wrong_setting_names_itself_and_hides_its_value(explain, line, said):
    assert explain(top(line)).startswith(said)


def test_a_wrong_setting_in_a_table_names_itself(explain):
    assert explain(GOOD + 'pool = "secret"') == (
        "`database.pool`: Expected `int`, got `str`."
    )
    assert explain(GOOD.replace("url", "uri")).startswith(
        "`database.url` is missing."
    )
    assert explain('token = "secret"') == "`owner` is missing."
    assert explain(GOOD.replace('"${DISCORD_TOKEN}"', "5")).startswith(
        "`token`: Expected text."
    )


def test_a_wrong_variable_names_the_setting_and_hides_its_value(
    explain, monkeypatch
):
    monkeypatch.setenv("POOL", "secret")

    assert explain(GOOD + 'pool = "${POOL}"').startswith("`database.pool`:")


def test_an_unknown_name_is_an_error_with_a_suggestion(explain):
    # Otherwise the bot would run with the default, and nobody would know.
    said = explain(top('volumne = "secret"') + "poool = 3\n[other]\nx = 1")

    assert "`volumne` is unknown. Did you mean volume?" in said
    assert "`database.poool` is unknown. Did you mean pool?" in said
    assert said.endswith("`other` is unknown.")


def test_a_misspelt_name_is_found_beside_another_mistake(explain):
    assert explain(GOOD.replace("url", "urll")) == (
        "`database.url` is missing. "
        "`database.urll` is unknown. Did you mean url?"
    )
    for line, problem in (
        ("volume = 201", "`volume`: Expected"),
        ('greeting = "${NOT_THERE}"', "`greeting` needs the environment"),
    ):
        said = explain(top(line) + "poool = 3")
        assert said.startswith(problem)
        assert "`database.poool` is unknown. Did you mean pool?" in said


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ('[[copies]]\nurl = "a"\n[[copies]]\nurl = "b"\nx = 1', "copies[1].x"),
        ('[places.home]\nurl = "a"\nx = 1', "places.home.x"),
        ('[spare]\nurl = "a"\nx = 1', "spare.x"),
        ('[[pair]]\nurl = "a"\n[[pair]]\nx = 1', "pair[1].x"),
        ('[[spots]]\nurl = "a"\nx = 1', "spots[0].x"),
        ("[shelf]\nx = 1", "shelf.x"),
        ("[label]\nx = 1", "label.x"),
        ('[main]\nurl = "a"\nx = 1', "main.x"),
    ],
)
def test_an_unknown_name_is_found_everywhere(explain, text, name):
    assert explain(GOOD + text) == f"`{name}` is unknown."


def test_a_name_of_your_own_and_a_choice_of_classes_work(load):
    class Lite(models.Model, frozen=True, tag="lite", tag_field="kind"):
        """One of two."""

        path: str

    class Big(models.Model, frozen=True, tag="big", tag_field="kind"):
        """The other one."""

        max_size: int = msgspec.field(name="max-size")

    class Shop(models.Model, frozen=True, omit_defaults=True):
        """Has both."""

        store: Lite | Big
        size: int = 5

    shop = load('size = 5\n[store]\nkind = "big"\nmax-size = 3', Shop)

    assert shop.store == Big(max_size=3)
    # Only the chosen class counts, and `max_size` is not its name.
    with pytest.raises(errors.SettingsError) as caught:
        load('[store]\nkind = "big"\nmax_size = 3\npath = "x"', Shop)
    assert caught.value.problems == (
        "`store.max-size` is missing.",
        "`store.max_size` is unknown. Did you mean max-size?",
        "`store.path` is unknown.",
    )
    with pytest.raises(errors.SettingsError) as caught:
        load('[store]\npath = "x"', Shop)
    # Nobody knows which class was meant, so `path` may be right.
    assert caught.value.problems == ("`store.kind` is missing.",)


def test_a_single_class_needs_no_tag_and_a_wrong_name_is_still_found(load):
    class Lite(models.Model, frozen=True, tag="lite", tag_field="kind"):
        """The only one."""

        path: str = "bot.db"

    class Shop(models.Model, frozen=True):
        """Has it twice."""

        store: Lite
        spare: Lite | None = None

    text = '[store]\npath = "x"\n[spare]\npath = "y"'
    assert load(text, Shop) == Shop(Lite(path="x"), Lite(path="y"))
    with pytest.raises(errors.SettingsError) as caught:
        load(text.replace("path", "paht"), Shop)
    assert caught.value.problems == (
        "`store.paht` is unknown. Did you mean path?",
        "`spare.paht` is unknown. Did you mean path?",
    )


def test_a_check_of_your_own_names_its_place(load):
    class Range(models.Model, frozen=True):
        """Checks itself."""

        low: int
        high: int

        def __post_init__(self) -> None:
            if self.low > self.high:
                raise ValueError("low must not be above high")

    class Game(models.Model, frozen=True):
        """Has a table."""

        dice: Range

    with pytest.raises(errors.SettingsError, match="`dice`: low must not be"):
        load("dice = {low = 5, high = 1}", Game)
    with pytest.raises(errors.SettingsError, match=r"toml: low must not be"):
        load("low = 5\nhigh = 1", Range)


def test_a_file_that_does_not_exist_says_where_phobos_looked(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(errors.SettingsError) as caught:
        settings.load("bot.toml", Config)

    assert str(caught.value).startswith("bot.toml: ")
    assert str(tmp_path) in str(caught.value)


def test_a_broken_file_names_the_line(load, tmp_path):
    with pytest.raises(errors.SettingsError, match="line 2") as caught:
        load("a = 1\ntoken = secret")
    assert "secret" not in str(caught.value)
    # Since Python 3.14, the error of `tomllib` holds the whole file.
    assert caught.value.__context__ is None

    for text in ("a = " + 5_000 * "9", "a = " + 3_000 * "["):
        with pytest.raises(errors.SettingsError, match="as TOML"):
            load(text)

    (tmp_path / "bot.toml").write_bytes(b"a = '\xff'")
    with pytest.raises(errors.SettingsError, match="UTF-8"):
        settings.load(tmp_path / "bot.toml", Config)


def test_a_tool_that_prints_variables_sees_no_value(load):
    # Some log tools show the local variables of every function.
    with pytest.raises(errors.SettingsError) as caught:
        load(GOOD + 'pool = "very secret"')

    trace = caught.value.__traceback__
    seen = 0
    while trace is not None:
        if trace.tb_frame.f_code.co_filename.endswith("settings.py") and (
            "phobos" in trace.tb_frame.f_globals["__name__"]
        ):
            seen += 1
            assert "fake-token" not in repr(trace.tb_frame.f_locals)
            assert "very secret" not in repr(trace.tb_frame.f_locals)
        trace = trace.tb_next
    assert seen
    assert sys.exc_info()[0] is None
