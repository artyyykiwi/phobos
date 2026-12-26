"""What people send where the object of Discord does not fit."""

from collections.abc import Mapping

import msgspec

from phobos.models.basics import base
from phobos.models.basics import snowflakes
from phobos.models.games import lobbies

type Maybe[T] = T | msgspec.UnsetType
"""A value that people can leave out. `None` is something else: it tells
Discord to delete what is there.
"""


class _Ids(base.Model, frozen=True, kw_only=True):
    """Takes plain numbers as IDs. Discord wants them as text."""

    def __post_init__(self) -> None:
        for name in ("id", "parent_id", "emoji_id"):
            number = getattr(self, name, None)
            if isinstance(number, int):
                number = snowflakes.Snowflake(number)
                msgspec.structs.force_setattr(self, name, number)


class NewForumTag(_Ids, frozen=True, kw_only=True):
    """A new label for the posts in a forum. Discord gives it an ID."""

    name: str
    """Up to 20 characters."""

    moderated: bool = False
    """Whether only those with the right to manage threads can add it to
    a post, or remove it.
    """

    emoji_id: int | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one. Then there is no ID."""


class ChannelPosition(_Ids, frozen=True, kw_only=True):
    """Where a channel goes. What you leave out stays as it is."""

    id: int
    """The channel."""

    position: Maybe[int | None] = msgspec.UNSET
    """Its place in the list. 0 is at the top."""

    parent_id: Maybe[int | None] = msgspec.UNSET
    """The category to move it to. None takes it out. Only one channel
    at a time can move like this.
    """

    lock_permissions: Maybe[bool | None] = msgspec.UNSET
    """Whether it takes over the permissions of the new category. The
    bot needs MANAGE_ROLES for that.
    """


class RolePosition(_Ids, frozen=True, kw_only=True):
    """Where a role goes."""

    id: int
    """The role."""

    position: int
    """Its place. The highest number is at the top, and 0 is the role
    that everyone has.
    """


class LobbyMemberUpdate(_Ids, frozen=True, kw_only=True):
    """What happens to one player. What you leave out stays as it is."""

    id: int
    """The person."""

    metadata: Maybe[Mapping[str, str] | None] = msgspec.UNSET
    """Notes of the game about this person."""

    flags: Maybe[lobbies.LobbyMemberFlags] = msgspec.UNSET
    additional_name: Maybe[str | None] = msgspec.UNSET
    """Another name, such as the one of their character. None removes
    it.
    """

    remove_member: Maybe[bool] = msgspec.UNSET
    """Whether the person has to leave."""
