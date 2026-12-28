"""One class for each kind of thing that people pick from a list."""

from collections.abc import Mapping, Sequence
import mimetypes
import re
from typing import Any, ClassVar, Final, TypeGuard, cast, override

import msgspec

from phobos import errors
from phobos import models
from phobos.options import base
from phobos.options import ids

_LARGEST_ID = 2**64 - 1
_MOST_FILE_TYPES: Final = 10
_FILE_GROUPS: Final = ("image", "video", "audio")
_FILE_TYPE: Final = re.compile(rf"{'|'.join(_FILE_GROUPS)}|\..{{1,15}}")


class WholeOption[T](base.Option[T], frozen=True, kw_only=True):
    """Something that Discord sends as an ID, with the object beside it.

    The command gets the object. A subclass says where to find it.
    """

    whole: ClassVar[type[Any]]
    """The class of the object."""

    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, T]:
        """Returns all such objects that Discord has sent, by their ID.

        Args:
            resolved: What came with the interaction.
        """
        raise NotImplementedError

    @override
    def from_json(self, value: object) -> T:
        if not isinstance(value, self.whole):
            raise ValueError("Expected the object, and no ID")
        return cast(T, value)

    @override
    def from_text(self, text: str) -> T:
        raise ValueError("Text is no such object")


class UserOption(base.Option[ids.UserId], frozen=True, kw_only=True):
    """A person."""

    kind = models.OptionType.USER
    wanted = "a person"

    @override
    def from_json(self, value: object) -> ids.UserId:
        return ids.UserId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.UserId:
        return ids.UserId(_find_id(r"<@!?([0-9]+)>", text))


class WholeUserOption(WholeOption[models.User], frozen=True, kw_only=True):
    """A person, with their name and picture."""

    kind = models.OptionType.USER
    maker = "whole_user"
    wanted = "a person"
    whole = models.User

    @override
    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.User]:
        return resolved.users


class MemberOption(WholeOption[models.Member], frozen=True, kw_only=True):
    """A person, with everything that the server knows about them.

    For somebody who is not in the server, Discord sends no member.
    """

    kind = models.OptionType.USER
    maker = "member"
    wanted = "a person from this server"
    whole = models.Member

    @override
    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Member]:
        return resolved.members


class ChannelLimits[T](base.Option[T], frozen=True, kw_only=True):
    """An option that can ask for some kinds of channels only."""

    channel_types: tuple[models.ChannelType, ...] = ()
    """Empty means all."""

    def check_channel(self, name: str, channel: models.Channel | None) -> None:
        """Refuses a channel of another kind.

        Args:
            name: The name of the option, for the error.
            channel: What Discord says about it. `None` is nothing, so
                nobody knows its kind.

        Raises:
            errors.BadValueError: It is not one of `channel_types`.
        """
        if problem := self._find_wrong_kind(channel):
            raise errors.BadValueError(f"`{name}` {problem}.")

    def _find_wrong_kind(self, channel: models.Channel | None) -> str | None:
        """Returns what is wrong with a channel, or nothing."""
        kinds = self.channel_types
        if not kinds or (channel is not None and channel.type in kinds):
            return None
        names = ", ".join(map(_describe_kind, kinds))
        return f"must be one of these kinds of channels: {names}"

    @override
    def to_model(self, name: str) -> models.CommandOption:
        return msgspec.structs.replace(
            super().to_model(name), channel_types=self.channel_types
        )


class ChannelOption(ChannelLimits[ids.ChannelId], frozen=True, kw_only=True):
    """A channel."""

    kind = models.OptionType.CHANNEL
    wanted = "a channel"

    @override
    def from_json(self, value: object) -> ids.ChannelId:
        return ids.ChannelId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.ChannelId:
        return ids.ChannelId(_find_id(r"<#([0-9]+)>", text))


class WholeChannelOption(
    ChannelLimits[models.Channel],
    WholeOption[models.Channel],
    frozen=True,
    kw_only=True,
):
    """A channel, with its name and its kind."""

    kind = models.OptionType.CHANNEL
    maker = "whole_channel"
    wanted = "a channel"
    whole = models.Channel

    @override
    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Channel]:
        return resolved.channels

    @override
    def find_problem(self, value: models.Channel) -> str | None:
        return self._find_wrong_kind(value)


class RoleOption(base.Option[ids.RoleId], frozen=True, kw_only=True):
    """A role."""

    kind = models.OptionType.ROLE
    wanted = "a role"

    @override
    def from_json(self, value: object) -> ids.RoleId:
        return ids.RoleId.from_json(value)

    @override
    def from_text(self, text: str) -> ids.RoleId:
        return ids.RoleId(_find_id(r"<@&([0-9]+)>", text))


class WholeRoleOption(WholeOption[models.Role], frozen=True, kw_only=True):
    """A role, with its name, color and permissions."""

    kind = models.OptionType.ROLE
    maker = "whole_role"
    wanted = "a role"
    whole = models.Role

    @override
    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Role]:
        return resolved.roles


class AttachmentOption(
    WholeOption[models.Attachment], frozen=True, kw_only=True
):
    """A file."""

    kind = models.OptionType.ATTACHMENT
    wanted = "a file"
    whole = models.Attachment

    file_types: tuple[str, ...] = ()
    """Such as `image` or `.pdf`. Empty means all."""

    @override
    def list_found(
        self, resolved: models.Resolved
    ) -> Mapping[models.Snowflake, models.Attachment]:
        return resolved.attachments

    @override
    def find_problem(self, value: models.Attachment) -> str | None:
        if not self.file_types or any(
            _has_type(value, each) for each in self.file_types
        ):
            return None
        return f"must be one of these files: {', '.join(self.file_types)}"

    @override
    def to_model(self, name: str) -> models.CommandOption:
        return msgspec.structs.replace(
            super().to_model(name), file_types=self.file_types
        )


def list_channel_types(kinds: object) -> tuple[models.ChannelType, ...]:
    """Returns what somebody wrote as `channel_types`, each kind once.

    Raises:
        ValueError: This is no list, or there is something else in it.
    """
    if not _has_only_kinds(kinds):
        raise ValueError(
            "channel_types must be a list of kinds, such as "
            "[models.ChannelType.GUILD_TEXT]."
        )
    return tuple(dict.fromkeys(kinds))


def check_file_types(file_types: Sequence[str]) -> None:
    """Refuses types of files that Discord does not know.

    The same rule holds for commands and for forms.

    Args:
        file_types: Up to ten of `image`, `video`, `audio` or endings
            such as `.pdf`.

    Raises:
        ValueError: One of them breaks the rule.
    """
    if isinstance(file_types, str) or len(file_types) > _MOST_FILE_TYPES:
        raise ValueError(
            f"file_types must be a list of up to {_MOST_FILE_TYPES}."
        )
    for kind in file_types:
        if not _FILE_TYPE.fullmatch(kind):
            raise ValueError(
                f"{kind!r} is no type of file. Write image, video, audio "
                "or an ending of up to 16 characters with its dot, such "
                "as .pdf."
            )
    # For Discord, `.PDF` and `.pdf` are the same.
    if len(set(map(str.lower, file_types))) < len(file_types):
        raise ValueError("file_types has the same one twice.")


def _has_type(file: models.Attachment, wanted: str) -> bool:
    """Whether a file is of a kind such as `image`, or `.pdf`.

    Discord asks nobody to keep its list of endings, because it changes.
    So for a group, what Discord or Python say about the file counts.
    """
    if wanted not in _FILE_GROUPS:
        return file.filename.lower().endswith(wanted.lower())
    guessed, _ = mimetypes.guess_type(file.filename)
    return any(
        kind.startswith(f"{wanted}/")
        for kind in (file.content_type, guessed)
        if kind is not None
    )


def _has_only_kinds(
    values: object,
) -> TypeGuard[Sequence[models.ChannelType]]:
    return _is_list(values) and all(
        isinstance(each, models.ChannelType) for each in values
    )


def _is_list(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, list | tuple)


def _describe_kind(kind: models.ChannelType) -> str:
    """Returns a word that people know, such as `text`."""
    return kind.name.removeprefix("GUILD_").replace("_", " ").lower()


def _find_id(mention: str, text: str) -> int:
    """Finds the ID in a mention. A bare ID is fine too."""
    match = re.fullmatch(mention, text) or re.fullmatch(r"([0-9]+)", text)
    if match is None or not 0 < (found := int(match[1])) <= _LARGEST_ID:
        raise ValueError("Expected a mention or an ID")
    return found
