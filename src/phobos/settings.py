"""Reads a TOML file into a class of your own.

Describe the settings with a `models.Model`. A mistake in the file is an
error that names the setting, and it never shows a value.
"""

from collections.abc import Mapping, Sequence
import os
import pathlib
import re
import tomllib
from typing import Final, TypeGuard

import msgspec
import msgspec.inspect

from phobos import errors
from phobos import models

_CLASSES: Final = (
    msgspec.inspect.StructType,
    msgspec.inspect.DataclassType,
    msgspec.inspect.TypedDictType,
)
"""What msgspec calls a class with fields."""

_VARIABLE: Final = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

# What msgspec writes, such as: Expected `int` - at `$.database.pool`
_MISTAKE: Final = re.compile(
    r"(?P<text>.*?)( - at (?P<key>`key` in )?`\$\.?(?P<place>[^`]*)`)?",
    re.DOTALL,
)
_MISSING: Final = re.compile(r"Object missing required field `(.*)`")


def load[T: msgspec.Struct](path: str | os.PathLike[str], kind: type[T]) -> T:
    """Reads the settings.

    `${DISCORD_TOKEN}` in a text stands for that environment variable.
    Give every secret the type `models.Secret`. Then nobody sees it when
    the settings are printed.

    Args:
        path: The TOML file.
        kind: A class of your own that extends `models.Model`.

    Raises:
        errors.SettingsError: The file is wrong, or a variable is
            missing. A name that the class does not have is wrong too,
            because it is mostly a typing mistake. The error lists every
            such name and every missing variable, but only the first of
            all other mistakes.
    """
    reader = _Reader()
    settings = reader.read(path, kind)
    # The values are in no variable here, because some tools write all
    # variables of a failed function into the log.
    if settings is None or reader.problems:
        raise errors.SettingsError(os.fspath(path), reader.problems)
    return settings


class _Reader:
    """Reads one file, and collects what is wrong."""

    def __init__(self) -> None:
        self.problems: list[str] = []

    def read[T: msgspec.Struct](
        self, path: str | os.PathLike[str], kind: type[T]
    ) -> T | None:
        """Returns the settings, or `None` if they cannot be read."""
        values = self._fill(self._parse(path), "")
        settings = None if self.problems else self._convert(values, kind)
        self._find_unknown(values, msgspec.inspect.type_info(kind), "")
        return settings

    def _parse(self, path: str | os.PathLike[str]) -> object:
        """Reads the file as plain data."""
        try:
            # Some editors start a file with an invisible mark.
            return tomllib.loads(pathlib.Path(path).read_text("utf-8-sig"))
        except OSError as error:
            self.problems.append(
                f"{error.strerror}. Phobos looked in {pathlib.Path.cwd()}."
            )
        except UnicodeDecodeError:
            self.problems.append("This is not a text in UTF-8.")
        except (ValueError, RecursionError) as error:
            # Not only a `TOMLDecodeError`. A number can be too long,
            # and lists can be too deep.
            self.problems.append(f"Nobody can read this as TOML. {error}.")
        return None

    def _fill(self, value: object, place: str) -> object:
        """Puts the environment variables into every text."""
        if isinstance(value, str):
            return self._fill_text(value, place)
        if _is_table(value):
            return {
                name: self._fill(each, _join(place, name))
                for name, each in value.items()
            }
        if _is_list(value):
            return [
                self._fill(each, f"{place}[{index}]")
                for index, each in enumerate(value)
            ]
        return value

    def _fill_text(self, text: str, place: str) -> str:
        """Puts the environment variables into one text."""
        if "${" in _VARIABLE.sub("", text):
            self.problems.append(
                f"`{place}` has a `${{` that names no variable. Write the "
                "name and a }, such as ${DISCORD_TOKEN}."
            )
        for name in _VARIABLE.findall(text):
            if name not in os.environ:
                self.problems.append(
                    f"`{place}` needs the environment variable {name}, but "
                    "it is not set."
                )
        return _VARIABLE.sub(lambda found: os.environ.get(found[1], ""), text)

    def _convert[T: msgspec.Struct](
        self, values: object, kind: type[T]
    ) -> T | None:
        """Builds the class, or explains why that is impossible."""
        try:
            return models.convert(values, kind)
        except msgspec.ValidationError as error:
            self.problems.append(_explain(str(error)))
            return None

    def _find_unknown(
        self, value: object, kind: msgspec.inspect.Type, place: str
    ) -> None:
        """Looks for names in the file that no class has.

        msgspec ignores them. Then a typing mistake would leave the
        default in place, and nobody would know.
        """
        if isinstance(kind, _CLASSES) and _is_table(value):
            self._check_names(value, kind, place)
        elif isinstance(kind, msgspec.inspect.DictType) and _is_table(value):
            for name, each in value.items():
                self._find_unknown(each, kind.value_type, _join(place, name))
        elif isinstance(kind, msgspec.inspect.CollectionType) and _is_list(
            value
        ):
            for index, each in enumerate(value):
                self._find_unknown(each, kind.item_type, f"{place}[{index}]")
        elif isinstance(kind, msgspec.inspect.TupleType) and _is_list(value):
            pairs = zip(value, kind.item_types, strict=False)
            for index, (each, item_type) in enumerate(pairs):
                self._find_unknown(each, item_type, f"{place}[{index}]")
        elif isinstance(kind, msgspec.inspect.UnionType):
            if _lacks_tag(value, kind):
                return  # Nobody knows which names belong there.
            for choice in kind.types:
                self._find_unknown(value, choice, place)
        elif isinstance(kind, msgspec.inspect.Metadata):
            self._find_unknown(value, kind.type, place)

    def _check_names(
        self,
        table: Mapping[str, object],
        kind: msgspec.inspect.StructType
        | msgspec.inspect.DataclassType
        | msgspec.inspect.TypedDictType,
        place: str,
    ) -> None:
        """Compares the names in a table with those of its class."""
        fields = {field.encode_name: field.type for field in kind.fields}
        if isinstance(kind, msgspec.inspect.StructType) and kind.tag_field:
            if table.get(kind.tag_field, kind.tag) != kind.tag:
                return  # The table is for another class of the same `|`.
            fields[kind.tag_field] = msgspec.inspect.AnyType()
        for name, each in table.items():
            if name in fields:
                self._find_unknown(each, fields[name], _join(place, name))
            else:
                self.problems.append(
                    f"`{_join(place, name)}` is unknown."
                    f"{errors.did_you_mean(name, fields)}"
                )


def _explain(mistake: str) -> str:
    """Turns a sentence of msgspec into one that names the setting."""
    found = _MISTAKE.fullmatch(mistake)
    text = found["text"] if found else mistake
    place = (found and found["place"]) or ""
    if missing := _MISSING.fullmatch(text):
        return f"`{_join(place, missing[1])}` is missing."
    if text.startswith(("Invalid enum value", "Invalid value")):
        return f"`{place}` cannot have this value."  # It would show it.
    if place:
        where = "A name in " if found and found["key"] else ""
        text = f"{where}`{place}`: {text}"
    return text.rstrip(".") + "."


def _lacks_tag(value: object, kind: msgspec.inspect.UnionType) -> bool:
    """Whether a table does not say which class of a `|` it is for.

    With only one class in it, msgspec needs no tag.
    """
    classes = [
        choice
        for choice in kind.types
        if isinstance(choice, msgspec.inspect.StructType)
    ]
    # msgspec makes sure that all of them have the same `tag_field`.
    return (
        len(classes) > 1
        and _is_table(value)
        and classes[0].tag_field not in value
    )


def _join(place: str, name: str) -> str:
    """Writes the way to a setting, such as `database.pool`."""
    return f"{place}.{name}" if place else name


def _is_table(value: object) -> TypeGuard[Mapping[str, object]]:
    """Whether this is a table of TOML."""
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[Sequence[object]]:
    """Whether this is a list of TOML."""
    return isinstance(value, list)
