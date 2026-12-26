"""The calls about people, and the bot itself."""

from collections.abc import AsyncGenerator

import msgspec

from phobos import models
from phobos.restful import base
from phobos.restful import pages
from phobos.restful import values


class UserMethods(base.Caller):
    """The calls about people, and the bot itself."""

    async def get_current_user(self) -> models.User:
        """Returns the bot's own account."""
        return models.decode(
            await self.request("GET", "/users/@me"), models.User
        )

    async def get_user(self, user_id: int) -> models.User:
        """Returns a person, also one who shares no server with the bot.

        For their name and roles in a server, use `get_guild_member`.
        """
        return models.decode(
            await self.request("GET", f"/users/{user_id:d}"), models.User
        )

    async def modify_current_user(
        self,
        *,
        username: values.Maybe[str] = msgspec.UNSET,
        avatar: values.Maybe[bytes | None] = msgspec.UNSET,
        banner: values.Maybe[bytes | None] = msgspec.UNSET,
    ) -> models.User:
        """Changes how the bot looks everywhere.

        `modify_current_member` does it for one server.

        Args:
            username: Its new name. The number behind it may change too.
            avatar: The bytes of its picture. None removes it.
            banner: The bytes of its banner. None removes it.
        """
        return models.decode(
            await self.request(
                "PATCH",
                "/users/@me",
                json=values.given(
                    username=username,
                    avatar=values.picture(avatar),
                    banner=values.picture(banner),
                ),
            ),
            models.User,
        )

    async def get_current_user_guilds(
        self,
        *,
        before: values.Maybe[int] = msgspec.UNSET,
        after: values.Maybe[int] = msgspec.UNSET,
        limit: values.Maybe[int] = msgspec.UNSET,
        with_counts: values.Maybe[bool] = msgspec.UNSET,
        shard: values.Maybe[int] = msgspec.UNSET,
    ) -> list[models.Guild]:
        """Returns some servers of the bot, with only a few fields.

        `current_user_guilds` reads all of them.

        Args:
            before: Only servers with a smaller ID than this one.
            after: Only servers with a larger ID than this one.
            limit: How many, up to 200, which is also the number without
                this.
            with_counts: Whether to tell about how many members each
                has.
            shard: Only for very large bots, which must give it: a
                number below `max_concurrency` from `get_gateway_bot`.
                It is not the number of a gateway connection.
        """
        return models.decode(
            await self.request(
                "GET",
                "/users/@me/guilds",
                query=values.given(
                    before=before,
                    after=after,
                    limit=limit,
                    with_counts=with_counts,
                    shard=shard,
                ),
            ),
            list[models.Guild],
        )

    def current_user_guilds(
        self,
        *,
        with_counts: values.Maybe[bool] = msgspec.UNSET,
        shard: values.Maybe[int] = msgspec.UNSET,
        most: int | None = None,
    ) -> AsyncGenerator[models.Guild]:
        """Reads all servers of the bot, with only a few fields.

        Args:
            with_counts: Whether to tell about how many members each
                has.
            shard: Only for very large bots, which must give it: a
                number below `max_concurrency` from `get_gateway_bot`.
                It is not the number of a gateway connection.
            most: How many to read. Without it, all of them.
        """
        return pages.walk(
            lambda after, limit: self.get_current_user_guilds(
                with_counts=with_counts, shard=shard, after=after, limit=limit
            ),
            lambda page: page,
            lambda guild: guild.id,
            size=200,
            most=most,
            start=0,
        )

    async def leave_guild(self, guild_id: int) -> None:
        """Takes the bot out of a server.

        Only a person can bring it back.
        """
        await self.request("DELETE", f"/users/@me/guilds/{guild_id:d}")
