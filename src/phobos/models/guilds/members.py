"""People and bots, as one server knows them."""

import datetime
import enum
from typing import override

from phobos import permissions as permissions_lib
from phobos.models.basics import base
from phobos.models.basics import images
from phobos.models.basics import mentions
from phobos.models.basics import snowflakes
from phobos.models.guilds import member_actions
from phobos.models.users import users


class GuildMemberFlags(enum.IntFlag):
    """What happened with someone in a server."""

    DID_REJOIN = 1 << 0
    """Left once, and came back."""

    COMPLETED_ONBOARDING = 1 << 1
    """Answered the questions for new members."""

    BYPASSES_VERIFICATION = 1 << 2
    """May take part, whatever the server asks of others.

    This is the only flag that a bot can change.
    """

    STARTED_ONBOARDING = 1 << 3
    """Saw the questions for new members."""

    IS_GUEST = 1 << 4
    """Was invited to one voice channel, and sees nothing else."""

    STARTED_HOME_ACTIONS = 1 << 5
    """Began with the first steps in the Server Guide."""

    COMPLETED_HOME_ACTIONS = 1 << 6
    """Finished the first steps in the Server Guide."""

    AUTOMOD_QUARANTINED_USERNAME = 1 << 7
    """AutoMod blocks one of their names."""

    DM_SETTINGS_UPSELL_ACKNOWLEDGED = 1 << 9
    """Closed a hint about their settings for direct messages."""

    AUTOMOD_QUARANTINED_GUILD_TAG = 1 << 10
    """AutoMod blocks the server tag that they wear."""


class Member(
    member_actions.MemberActions,
    mentions.Mentionable,
    base.Model,
    frozen=True,
    kw_only=True,
):
    """What one server knows about a person.

    It is equal to the `User`, and to every other `Member` of the same
    person, whatever their names and roles. So `who == context.user`
    works, and so does `message.author == who`. To see what changed,
    compare the fields. If `user` is None, nobody knows who it is. Then
    all fields must be the same.
    """

    user: users.User | None = None
    """None if Discord only sent an ID for this person."""

    nick: str | None = None
    """Their name in this server. `display_name` knows all names."""

    avatar: str | None = None
    """A picture only for this server. Use `find_avatar_url`."""

    banner: str | None = None
    """A wide picture only for this server. Use `find_banner_url`."""

    roles: tuple[snowflakes.Snowflake, ...] = ()
    """The IDs of their roles, without `@everyone`."""

    joined_at: datetime.datetime | None = None
    """None for a guest who was only invited to a voice channel."""

    premium_since: datetime.datetime | None = None
    """When they began to boost the server. Most people do not."""

    deaf: bool | None = None
    """Whether moderators stopped them from hearing others in voice.

    None when Discord does not say, such as in commands.
    """

    mute: bool | None = None
    """Whether moderators stopped them from speaking in voice.

    None when Discord does not say, such as in commands.
    """

    flags: GuildMemberFlags = GuildMemberFlags(0)
    pending: bool = False
    """Whether they still have to accept the rules of the server."""

    permissions: permissions_lib.Permissions | None = None
    """All rights in this channel. Only interactions have them."""

    communication_disabled_until: datetime.datetime | None = None
    """The end of a timeout, maybe long ago. Use `is_timed_out`."""

    avatar_decoration_data: users.AvatarDecorationData | None = None
    collectibles: users.Collectibles | None = None

    # msgspec has a `!=` of its own, which would not ask `__eq__`.
    __ne__ = object.__ne__

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, users.User):
            return self.user == other
        if not isinstance(other, Member):
            return NotImplemented
        if self.user is None or other.user is None:
            return super().__eq__(other)
        return self.user == other.user

    @override
    def __hash__(self) -> int:
        return hash(self.user)

    @property
    def display_name(self) -> str:
        """The name that this server shows.

        Empty if they have no nickname and `user` is None.
        """
        if self.nick or self.user is None:
            return self.nick or ""
        return self.user.display_name

    @property
    @override
    def mention(self) -> str:
        """Text that becomes a link to this person in a message.

        Empty if `user` is None.
        """
        return self.user.mention if self.user else ""

    @override
    def _describe(self) -> str:
        return self.nick or super()._describe()

    @property
    def is_timed_out(self) -> bool:
        """Whether they may not write or speak at this moment."""
        end = self.communication_disabled_until
        return end is not None and end > datetime.datetime.now(datetime.UTC)

    def find_avatar_url(self, guild_id: int | None = None) -> str | None:
        """Finds the picture that this server shows.

        Without a picture for this server, it is the usual one.

        Args:
            guild_id: The server that this member is from. A member from
                an event or a REST call knows it already.

        Returns:
            The address, or None if `user` is None.

        Raises:
            errors.NotConnectedError: There is a picture for a server,
                and nobody knows which one.
        """
        if self.user is None or self.avatar is None:
            return self.user.avatar_url if self.user else None
        folder = f"{_find_folder(guild_id or self._server, self.user)}/avatars"
        return images.find_image(folder, self.avatar)

    def find_banner_url(self, guild_id: int | None = None) -> str | None:
        """Finds the wide picture on the profile in this server.

        Without a banner for this server, it is the usual one.

        Args:
            guild_id: The server that this member is from. A member from
                an event or a REST call knows it already.

        Returns:
            The address. None if there is no banner, if `user` is None,
            or if Discord did not send the banner of `user`.

        Raises:
            errors.NotConnectedError: There is a banner for a server,
                and nobody knows which one.
        """
        if self.user is None or self.banner is None:
            return self.user.banner_url if self.user else None
        folder = f"{_find_folder(guild_id or self._server, self.user)}/banners"
        return images.find_image(folder, self.banner)


def _find_folder(guild_id: int, user: users.User) -> str:
    """Finds where the pictures of someone in one server are."""
    return f"guilds/{int(guild_id)}/users/{int(user.id)}"
