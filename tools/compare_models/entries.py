"""Finds what the file of objects means: its classes and addresses."""

from collections.abc import Iterator, Mapping, Sequence
import difflib

import msgspec

from compare_models import library
from compare_models import objects as objects_lib
from compare_models import pictures
from compare_models import shapes

type Json = shapes.Json


class Entries:
    """The file of objects, with every name looked up."""

    def __init__(
        self, discord: shapes.Discord, objects: objects_lib.Objects
    ) -> None:
        """Looks up every class and every address.

        Args:
            discord: The documentation and the API description.
            objects: The file of objects.
        """
        self.discord = discord
        """Both sources, after one has explained the other."""

        self._objects = objects
        self.complaints: list[str] = []
        """What is wrong with the file."""

        self.kinds = dict(self._find_classes())
        self._addresses: dict[str, dict[str, list[str]]] = {
            name: {
                "docs": self._look_up(name, "docs", entry.docs),
                "api": self._look_up(name, "api", entry.api),
                "partial_of": self._look_up(name, "docs", entry.partial_of),
            }
            for name, entry in objects.classes.items()
            if name in self.kinds
        }
        self._find_copies()
        self.discord = self._explain()

    def classes_for(self, *groups: str) -> Mapping[str, tuple[type, ...]]:
        """Returns the classes for each address.

        An event has all fields of its object, but a field never holds
        an event. So a model wins when both stand for the same thing.

        Args:
            groups: `docs`, `api` or `partial_of`.
        """
        found: dict[str, list[str]] = {}
        for name, addresses in self._addresses.items():
            for group in groups:
                for address in addresses[group]:
                    found.setdefault(address, []).append(name)
        return {
            address: tuple(
                self.kinds[name]
                for name in [n for n in names if not n.startswith("events.")]
                or names
            )
            for address, names in found.items()
        }

    def mapped(self) -> set[str]:
        """Returns every address that has a class."""
        found = set(self.classes_for("docs", "api"))
        for entry in self._objects.classes.values():
            for text in entry.examples:
                title = text.partition(" -> ")[0]
                found.update(self.discord.names.get(f"examples:{title}", ()))
        return found

    def lists(self, name: str) -> list[shapes.Values]:
        """Returns the lists of values for an enum."""
        addresses = self._addresses[name]
        found: list[shapes.Values] = []
        for address in (*addresses["docs"], *addresses["api"]):
            if one := self.discord.values(address):
                found.append(one)
            else:
                self.complaints.append(
                    f"{name}: {address} is not a list of values"
                )
        return found

    def subject(self, name: str, kind: library.Fields) -> pictures.Subject:
        """Returns everything that a class with fields stands for."""
        return pictures.Subject(
            name=name,
            kind=kind,
            docs=self._structures(name, "docs"),
            api=self._structures(name, "api"),
            partial_of=self._structures(name, "partial_of"),
            examples=tuple(self._examples(name)),
        )

    def _find_copies(self) -> None:
        """Complains when two classes stand for the same thing.

        Then the script would accept either of them everywhere. Mostly
        somebody copied an entry and forgot to change a line. A class
        may extend the other one, and events may share an object.
        """
        for address, kinds in self.classes_for("docs", "api").items():
            names = [
                name
                for name, kind in self.kinds.items()
                if kind in kinds and not set(kind.__mro__[1:]) & set(kinds)
            ]
            if len(names) > 1 and not names[0].startswith("events."):
                self.complaints.append(
                    f"{address} cannot stand for both {' and '.join(names)}. "
                    "Use partial_of for a class with a part of it"
                )

    def _explain(self) -> shapes.Discord:
        """Lets the documentation explain the schemas of each class.

        It cannot wait until a class is checked, because the same schema
        can also be a part of another one.
        """
        things = dict(self.discord.things)
        for addresses in self._addresses.values():
            docs = [
                *filter(None, map(self.discord.structure, addresses["docs"]))
            ]
            for address in addresses["api"]:
                if schema := self.discord.structure(address):
                    things[address] = pictures.sharpen(schema, docs)
        return msgspec.structs.replace(self.discord, things=things)

    def _find_classes(self) -> Iterator[tuple[str, type]]:
        for name in self._objects.classes:
            kind = library.find(name)
            if kind is None:
                self.complaints.append(
                    f"{name}: there is no class {library.full_name(name)}"
                )
            elif library.is_enum(kind) or library.is_struct(kind):
                yield name, kind
            else:
                self.complaints.append(
                    f"{name}: it has no fields and no values to compare"
                )

    def _look_up(
        self, name: str, group: str, texts: Sequence[str]
    ) -> list[str]:
        """Finds addresses, and complains when one is unclear."""
        found: list[str] = []
        for text in texts:
            known = self.discord.names.get(f"{group}:{text}", ())
            if len(known) == 1:
                found += known
            elif known:
                clear = ", ".join(a.partition(":")[2] for a in known)
                self.complaints.append(
                    f"{name}: {group} {text!r} can mean {len(known)} "
                    f"things. Write one of: {clear}"
                )
            else:
                self.complaints.append(
                    f"{name}: {group} {text!r} names nothing. "
                    f"{self._suggest(f'{group}:{text}')}"
                )
        return found

    def _suggest(self, address: str) -> str:
        close = difflib.get_close_matches(address, self.discord.names, 1)
        return f"Did you mean {close[0]}?" if close else "Did it move?"

    def _structures(
        self, name: str, group: str
    ) -> tuple[shapes.Structure, ...]:
        found: list[shapes.Structure] = []
        for address in self._addresses[name][group]:
            if one := self.discord.structure(address):
                found.append(one)
            else:
                self.complaints.append(f"{name}: {address} is not an object")
        return tuple(found)

    def _examples(self, name: str) -> Iterator[shapes.Example]:
        """Finds the examples of a class, and the part it stands for."""
        for text in self._objects.classes[name].examples:
            title, _, path = text.partition(" -> ")
            for address in self._look_up(name, "examples", [title]):
                example = self.discord.things[address]
                assert isinstance(example, shapes.Example)
                if example.is_broken:
                    self.complaints.append(
                        f"{name}: {address} is not valid JSON"
                    )
                    continue
                value, is_there = _follow(example.value, path)
                if is_there:
                    yield shapes.Example(address, value)
                else:
                    self.complaints.append(
                        f"{name}: {address} has nothing at {path!r}"
                    )


def _follow(value: Json, path: str) -> tuple[Json, bool]:
    """Goes into an example, such as `d.members.0`."""
    for step in filter(None, path.strip().split(".")):
        if isinstance(value, dict) and step in value:
            value = value[step]
        elif isinstance(value, list) and step in map(str, range(len(value))):
            value = value[int(step)]
        else:
            return None, False
    return value, True
