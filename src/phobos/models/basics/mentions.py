"""What an object from Discord looks like in a text."""

from typing import override


class Mentionable:
    """The base of everything that a message can link to.

    `str` gives the mention, so `f"Hello {user}"` greets a person. The
    whole object could show everybody something private. It is only in
    `repr`.
    """

    __slots__ = ()

    @property
    def mention(self) -> str | None:
        """Text that becomes a link in a message, if there is one."""
        raise NotImplementedError

    @override
    def __str__(self) -> str:
        return self.mention or self._describe()

    def _describe(self) -> str:
        """Says what this is when nothing can mention it."""
        return type(self).__name__
