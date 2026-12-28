"""What models ask about people and roles."""

# ruff: noqa: ANN401
# For type checkers, `*_: Any, **options: Any` means any options.

from collections.abc import AsyncGenerator
from typing import Any, Protocol

from phobos import permissions as permissions_lib
from phobos.models.channels import voice
from phobos.models.guilds import members as members_lib
from phobos.models.guilds import roles as roles_lib
from phobos.models.moderation import bans
from phobos.models.users import users as users_lib


class PeopleCalls(Protocol):
    """What models ask of Discord about people and roles."""

    async def get_channel_role_permissions(
        self, channel_id: int, role_id: int, /, *_: Any, **options: Any
    ) -> permissions_lib.Permissions:
        """Returns what a role may do in a channel."""
        ...

    async def get_guild_member(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> members_lib.Member:
        """Returns a member of a server."""
        ...

    def guild_members(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[members_lib.Member]:
        """Reads all members of a server, by their ID."""
        ...

    async def search_guild_members(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[members_lib.Member]:
        """Finds members by the first letters of their name."""
        ...

    async def get_guild_member_permissions(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> permissions_lib.Permissions:
        """Returns what a member may do in a server."""
        ...

    async def modify_guild_member(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> members_lib.Member:
        """Changes a member: their name, roles, voice or a timeout."""
        ...

    async def modify_current_member(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> members_lib.Member:
        """Changes how the bot looks in one server."""
        ...

    async def get_user_voice_state(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> voice.VoiceState:
        """Returns in which call someone is."""
        ...

    async def add_guild_member_role(
        self,
        guild_id: int,
        user_id: int,
        role_id: int,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Gives a role to a member."""
        ...

    async def remove_guild_member_role(
        self,
        guild_id: int,
        user_id: int,
        role_id: int,
        /,
        *_: Any,
        **options: Any,
    ) -> None:
        """Takes a role from a member."""
        ...

    async def remove_guild_member(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Kicks someone out of a server."""
        ...

    def guild_bans(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> AsyncGenerator[bans.Ban]:
        """Reads all bans of a server, by the ID of the person."""
        ...

    async def get_guild_ban(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> bans.Ban:
        """Returns the ban of one person, with the reason."""
        ...

    async def create_guild_ban(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Bans someone, so that they cannot come back."""
        ...

    async def remove_guild_ban(
        self, guild_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Ends a ban, so that the person can join again."""
        ...

    async def bulk_guild_ban(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> bans.BulkBan:
        """Bans up to 200 people at once."""
        ...

    async def get_guild_prune_count(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> bans.GuildPrune:
        """Counts who `begin_guild_prune` would kick now."""
        ...

    async def begin_guild_prune(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> bans.GuildPrune:
        """Kicks everyone who was away for some days."""
        ...

    async def get_guild_roles(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[roles_lib.Role]:
        """Returns all roles of a server."""
        ...

    async def get_guild_role_permissions(
        self, guild_id: int, role_id: int, /, *_: Any, **options: Any
    ) -> permissions_lib.Permissions:
        """Returns what a role allows in a server."""
        ...

    async def create_guild_role(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> roles_lib.Role:
        """Makes a role in a server."""
        ...

    async def modify_guild_role(
        self, guild_id: int, role_id: int, /, *_: Any, **options: Any
    ) -> roles_lib.Role:
        """Changes a role."""
        ...

    async def modify_guild_role_positions(
        self, guild_id: int, /, *_: Any, **options: Any
    ) -> list[roles_lib.Role]:
        """Moves roles up or down, and returns all roles."""
        ...

    async def delete_guild_role(
        self, guild_id: int, role_id: int, /, *_: Any, **options: Any
    ) -> None:
        """Deletes a role for good, and everyone loses it."""
        ...

    async def get_user(
        self, user_id: int, /, *_: Any, **options: Any
    ) -> users_lib.User:
        """Returns a person."""
        ...

    async def fetch_permissions(
        self, channel_id: int, user_id: int, /, *_: Any, **options: Any
    ) -> permissions_lib.Permissions:
        """Returns what a member of a server may do in a channel."""
        ...
