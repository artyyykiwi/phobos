"""The calls about lobbies, where the players of a game meet."""

from collections.abc import Mapping, Sequence

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import inputs
from phobos.restful import values


class LobbyMethods(base.Caller):
    """The calls about lobbies, where the players of a game meet."""

    async def create_lobby(
        self,
        *,
        members: values.Maybe[Sequence[models.LobbyMember]] = msgspec.UNSET,
        metadata: values.Maybe[Mapping[str, str] | None] = msgspec.UNSET,
        idle_timeout_seconds: values.Maybe[int] = msgspec.UNSET,
    ) -> models.Lobby:
        """Makes a room for the players of a game.

        It can hold 1,000 of them. Only 25 fit into this call, and
        `bulk_update_lobby_members` adds more.

        Args:
            members: The first players, up to 25. Write each ID as
                `models.Snowflake(5)`.
            metadata: Notes of the game, with up to 1,000 characters
                together.
            idle_timeout_seconds: How long it stays when nobody is
                there, from 5 to 604,800 seconds.
        """
        return models.decode(
            await self.request(
                "POST",
                "/lobbies",
                json=values.given(
                    members=members,
                    metadata=metadata,
                    idle_timeout_seconds=idle_timeout_seconds,
                ),
            ),
            models.Lobby,
        )

    async def get_lobby(self, lobby_id: int) -> models.Lobby:
        """Returns a room and the players in it."""
        return models.decode(
            await self.request("GET", f"/lobbies/{lobby_id:d}"), models.Lobby
        )

    async def modify_lobby(
        self,
        lobby_id: int,
        *,
        members: values.Maybe[Sequence[models.LobbyMember]] = msgspec.UNSET,
        metadata: values.Maybe[Mapping[str, str] | None] = msgspec.UNSET,
        idle_timeout_seconds: values.Maybe[int] = msgspec.UNSET,
    ) -> models.Lobby:
        """Changes a room. What you leave out stays as it is.

        Args:
            lobby_id: The room.
            members: All players from now on, up to 25. Everyone else
                has to leave. Write each ID as `models.Snowflake(5)`.
            metadata: Notes of the game, with up to 1,000 characters
                together. They replace the old ones.
            idle_timeout_seconds: How long it stays when nobody is
                there, from 5 to 604,800 seconds.
        """
        return models.decode(
            await self.request(
                "PATCH",
                f"/lobbies/{lobby_id:d}",
                json=values.given(
                    members=members,
                    metadata=metadata,
                    idle_timeout_seconds=idle_timeout_seconds,
                ),
            ),
            models.Lobby,
        )

    async def delete_lobby(self, lobby_id: int) -> None:
        """Deletes a room.

        Nothing happens if it is gone already.
        """
        await self.request("DELETE", f"/lobbies/{lobby_id:d}")

    async def add_member_to_lobby(
        self,
        lobby_id: int,
        user_id: int,
        *,
        metadata: values.Maybe[Mapping[str, str] | None] = msgspec.UNSET,
        flags: values.Maybe[models.LobbyMemberFlags] = msgspec.UNSET,
        additional_name: values.Maybe[str | None] = msgspec.UNSET,
    ) -> models.LobbyMember:
        """Puts a player into a room, or changes one who is there.

        Args:
            lobby_id: The room.
            user_id: The person.
            metadata: Notes of the game about this player.
            flags: What the player may do in the room.
            additional_name: Another name, such as the one of their
                character. None removes it.
        """
        return models.decode(
            await self.request(
                "PUT",
                f"/lobbies/{lobby_id:d}/members/{user_id:d}",
                json=values.given(
                    metadata=metadata,
                    flags=flags,
                    additional_name=additional_name,
                ),
            ),
            models.LobbyMember,
        )

    async def remove_member_from_lobby(
        self, lobby_id: int, user_id: int
    ) -> None:
        """Takes a player out of a room.

        Nothing happens if the player is not there.
        """
        await self.request(
            "DELETE", f"/lobbies/{lobby_id:d}/members/{user_id:d}"
        )

    async def bulk_update_lobby_members(
        self, lobby_id: int, *, members: Sequence[inputs.LobbyMemberUpdate]
    ) -> list[models.LobbyMember]:
        """Adds, changes or removes up to 25 players at once.

        The answer has those who are in the room now. Discord leaves out
        people who are in too many rooms, and says nothing about it.

        Args:
            lobby_id: The room.
            members: What happens to each player, from 1 to 25.
        """
        return models.decode(
            await self.request(
                "POST", f"/lobbies/{lobby_id:d}/members/bulk", json=members
            ),
            list[models.LobbyMember],
        )

    async def create_lobby_channel_invite_for_user(
        self, lobby_id: int, user_id: int
    ) -> models.LobbyInvite:
        """Makes an invite to the channel that a room is linked to.

        Only this player can use it, only once, and only for an hour.
        """
        return models.decode(
            await self.request(
                "POST", f"/lobbies/{lobby_id:d}/members/{user_id:d}/invites"
            ),
            models.LobbyInvite,
        )

    async def update_lobby_message_moderation_metadata(
        self, lobby_id: int, message_id: int, *, metadata: Mapping[str, str]
    ) -> None:
        """Tells the players' games what the app thinks of a message.

        A game can then hide it, for example.

        Args:
            lobby_id: The room.
            message_id: The message.
            metadata: Up to five notes in the app's own words, with up
                to 2,000 characters each.
        """
        await self.request(
            "PUT",
            f"/lobbies/{lobby_id:d}/messages/{message_id:d}"
            "/moderation-metadata",
            json=metadata,
        )
