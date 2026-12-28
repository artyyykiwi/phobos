"""The functions that ask for something that people pick.

That is a person, a channel, a role or a file. Each function exists
twice for the type checker, because `default=None` also changes the type
of the value.
"""

from collections.abc import Sequence
from typing import Any, overload

import msgspec

from phobos import models
from phobos.options import base
from phobos.options import ids
from phobos.options import picked


@overload
def user(description: str = "") -> base.Option[ids.UserId]: ...
@overload
def user(
    description: str = "", *, default: None
) -> base.Option[ids.UserId | None]: ...
def user(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a person. The command gets the ID.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return picked.UserOption(description=description, default=default)


@overload
def member(description: str = "") -> base.Option[models.Member]: ...
@overload
def member(
    description: str = "", *, default: None
) -> base.Option[models.Member | None]: ...
def member(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a person who is in this server.

    The command gets the whole member, so it can use `member.ban()`. In
    chat, people must mention somebody for that.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return picked.MemberOption(description=description, default=default)


@overload
def channel(
    description: str = "",
    *,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[ids.ChannelId]: ...
@overload
def channel(
    description: str = "",
    *,
    default: None,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[ids.ChannelId | None]: ...
def channel(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[Any]:
    """Asks for a channel. The command gets the ID.

    In chat, it must be a channel of the same server that the person can
    see. What else they may do there, the command has to ask, because
    `hooks.Needs` looks only at the channel where they use the command.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
        channel_types: The kinds that people can pick, such as
            `[models.ChannelType.GUILD_TEXT]`. Without it, all of them.
    """
    return picked.ChannelOption(
        description=description,
        default=default,
        channel_types=picked.list_channel_types(channel_types),
    )


@overload
def role(description: str = "") -> base.Option[ids.RoleId]: ...
@overload
def role(
    description: str = "", *, default: None
) -> base.Option[ids.RoleId | None]: ...
def role(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a role. The command gets the ID.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return picked.RoleOption(description=description, default=default)


@overload
def attachment(
    description: str = "", *, file_types: Sequence[str] = ()
) -> base.Option[models.Attachment]: ...
@overload
def attachment(
    description: str = "", *, default: None, file_types: Sequence[str] = ()
) -> base.Option[models.Attachment | None]: ...
def attachment(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
    file_types: Sequence[str] = (),
) -> base.Option[Any]:
    """Asks for a file.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
        file_types: Up to ten of `image`, `video`, `audio` or endings
            such as `.pdf`. Without it, any file. Nobody looks into the
            file, so it can still be something else.
    """
    picked.check_file_types(file_types)
    return picked.AttachmentOption(
        description=description, default=default, file_types=tuple(file_types)
    )


@overload
def whole_user(description: str = "") -> base.Option[models.User]: ...
@overload
def whole_user(
    description: str = "", *, default: None
) -> base.Option[models.User | None]: ...
def whole_user(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a person. The command gets the whole `models.User`.

    It can be somebody who is not in the server. For what a server knows
    about them, such as their roles, use `member`.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return picked.WholeUserOption(description=description, default=default)


@overload
def whole_channel(
    description: str = "",
    *,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[models.Channel]: ...
@overload
def whole_channel(
    description: str = "",
    *,
    default: None,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[models.Channel | None]: ...
def whole_channel(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
    channel_types: Sequence[models.ChannelType] = (),
) -> base.Option[Any]:
    """Asks for a channel. The command gets the whole `models.Channel`.

    Its `permissions` are what the person who asks may do there. For a
    slash command, Discord leaves out some rare fields, such as
    `permission_overwrites`. In chat, it must be a channel of the same
    server that the person can see.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
        channel_types: The kinds that people can pick, such as
            `[models.ChannelType.GUILD_TEXT]`. Without it, all of them.
    """
    return picked.WholeChannelOption(
        description=description,
        default=default,
        channel_types=picked.list_channel_types(channel_types),
    )


@overload
def whole_role(description: str = "") -> base.Option[models.Role]: ...
@overload
def whole_role(
    description: str = "", *, default: None
) -> base.Option[models.Role | None]: ...
def whole_role(
    description: str = "",
    *,
    default: msgspec.UnsetType | None = msgspec.UNSET,
) -> base.Option[Any]:
    """Asks for a role. The command gets the whole `models.Role`.

    In chat, it must be a role of the same server.

    Args:
        description: What people read beside the option.
        default: `None` means that people may leave it out.
    """
    return picked.WholeRoleOption(description=description, default=default)
