"""Finds objects and classes without a partner."""

from collections.abc import Collection, Mapping

from compare_models import library
from compare_models import objects as objects_lib
from compare_models import shapes


class Leftovers:
    """What is left when all classes have their objects."""

    def __init__(
        self,
        discord: shapes.Discord,
        mapped: Collection[str],
        classes: Collection[str],
    ) -> None:
        """Collects everything without a partner.

        Args:
            discord: The documentation and the API description.
            mapped: The addresses that have a class.
            classes: The classes that have an entry.
        """
        self.things = [
            thing
            for address, thing in discord.things.items()
            if address not in mapped and address not in discord.optional
        ]
        self._homeless = {
            f"class:{name}" for name in library.public() if name not in classes
        }
        self._complaints: list[str] = []

    def skip(self, skipped: Mapping[str, str]) -> None:
        """Removes what has a reason to have no partner."""
        for pattern, reason in skipped.items():
            left = [
                thing
                for thing in self.things
                if not objects_lib.covers(pattern, thing.address)
            ]
            is_needed = (
                len(left) < len(self.things) or pattern in self._homeless
            )
            if not is_needed:
                self._complaints.append(
                    f"skipped {pattern!r} is no longer needed. Remove it"
                )
            elif not reason.strip():
                self._complaints.append(f"skipped {pattern!r} has no reason")
            self.things = left
            self._homeless.discard(pattern)

    def complaints(self) -> list[str]:
        """Returns what is wrong with the file of objects."""
        return self._complaints + [
            f"{library.full_name(name.removeprefix('class:'))} has no "
            f'entry. Add one, or skip "{name}" with a reason'
            for name in sorted(self._homeless)
        ]
