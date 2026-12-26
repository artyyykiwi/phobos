"""What a bot can do with a person."""

from __future__ import annotations

from typing import TYPE_CHECKING

from phobos.models.basics import connected
from phobos.models.basics import snowflakes

if TYPE_CHECKING:
    from phobos.models.channels import channels as channels_lib
    from phobos.models.messages import messages as messages_lib
    from phobos.models.sending import drafts
    from phobos.models.users import users as users_lib


class UserActions(connected.Connected):
    """The methods of a person."""

    __slots__ = ()

    id: snowflakes.Snowflake

    async def fetch(self) -> users_lib.User:
        """Asks Discord for this person as they are now.

        The answer also has their banner.
        """
        return await self._client.get_user(self.id)

    async def send(self, message: str | drafts.Draft) -> messages_lib.Message:
        """Sends a direct message to this person.

        This raises `errors.ForbiddenError` if they accept none.

        Args:
            message: Text or a `layouts.Message`.
        """
        channel = await self.open_direct_message()
        return await self._client.send(channel.id, message)

    async def open_direct_message(self) -> channels_lib.Channel:
        """Returns the channel for direct messages with this person.

        It works for everybody, but `Channel.send` raises
        `errors.ForbiddenError` if they accept no messages. Discord may
        stop a bot that opens too many.
        """
        return await self._client.open_direct_message(self.id)
