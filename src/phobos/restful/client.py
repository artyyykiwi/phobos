"""The calls that a bot makes with its token."""

from collections.abc import AsyncGenerator, Mapping, Sequence
import math
import secrets
from typing import Final, Self
import urllib.parse

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models
from phobos import permissions as permissions_lib
from phobos.restful import answers
from phobos.restful import calls
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads

URL: Final = f"https://discord.com/api/{transport.VERSION}"

_PAGE: Final = 100
"""The most messages that Discord returns at once."""

_ANSWERED: Final = 40_060
"""Discord's code for an interaction that has an answer already."""

_UNKNOWN_MESSAGE: Final = 10_008
"""Discord's code for a message that is not there, or not any more."""


class _MemberPermissions(models.Model, frozen=True, kw_only=True):
    """What Discord calls the permissions response."""

    permissions: permissions_lib.Permissions


class RESTClient:
    """Discord's HTTP API, within its limits.

    Open it with `async with`. It needs no gateway connection.
    """

    def __init__(self, token: str | models.Secret, *, url: str = URL) -> None:
        """Prepares everything, but does not connect.

        Args:
            token: The bot's token.
            url: Where the API is. Only tests need another place.

        Raises:
            ValueError: This cannot be a token.
        """
        self._transport = transport.Transport(
            url.rstrip("/"), token=models.Secret.from_token(token)
        )

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        await self._transport.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection."""
        await self._transport.close()

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: object = None,
        files: Mapping[str, layouts.File] | None = None,
        query: calls.Query | None = None,
        reason: str | None = None,
    ) -> bytes:
        """Makes any call, also one that Phobos does not know.

        This sends your data as it is. Use `send` for messages, because
        Discord pings everyone when `allowed_mentions` is missing.

        Args:
            method: Such as `PUT`.
            path: Such as `/guilds/1/bans/2`.
            json: The data to send.
            files: Files to upload, by the names of their form fields.
            query: The part of the URL after `?`. `True` and `False`
                work too.
            reason: The text for the server's audit log.

        Returns:
            The JSON of the answer, for `models.decode`. It is empty if
            Discord has nothing to say.

        Raises:
            errors.HTTPError: Discord refused the call.
            errors.UnreachableError: The connection failed.
        """
        return await self._call(
            calls.Call(
                route=routes.Route(method, path),
                body=uploads.Body(json=json, files=files or {}),
                query=query or {},
                reason=reason,
            )
        )

    async def send_message(self, channel_id: int, text: str) -> models.Message:
        """Sends plain text. It is a short name for `send`."""
        return await self.send(channel_id, text)

    async def send(
        self,
        channel_id: int,
        message: str | layouts.Message,
        *,
        reply_to: int | None = None,
    ) -> models.Message:
        """Sends text, embeds, files, a poll or a layout.

        Args:
            channel_id: The channel.
            message: What to send.
            reply_to: The ID of a message in the same channel. Then this
                is a reply, but its author gets no ping. If that message
                is gone, this one arrives without it. The bot needs the
                permission READ_MESSAGE_HISTORY for a reply.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        message = uploads.prepare(message)
        payload = msgspec.structs.replace(
            layouts.MessagePayload.new(message, reply_to=reply_to),
            # Discord knows this number for some minutes. If a message
            # comes again after a lost answer, it is not posted twice.
            nonce=secrets.token_urlsafe(16),
            enforce_nonce=True,
        )
        raw = await self._call(
            calls.Call(
                route=routes.Route("POST", f"/channels/{channel_id}/messages"),
                body=uploads.Body.with_files(payload, message.files),
                is_idempotent=True,
            )
        )
        return models.decode(raw, models.Message)

    async def edit_message(
        self,
        channel_id: int,
        message_id: int,
        message: str | layouts.Message,
    ) -> models.Message:
        """Changes a message, so that it looks exactly like the new one.

        Old embeds, buttons and files go away, unless the new message
        has them too. Discord cannot add a poll to an old message, and
        cannot turn a layout back into a classic one.
        """
        return await self._edit(
            routes.Route(
                "PATCH", f"/channels/{channel_id}/messages/{message_id}"
            ),
            message,
        )

    async def delete_message(self, channel_id: int, message_id: int) -> None:
        """Deletes a message."""
        route = routes.Route(
            "DELETE", f"/channels/{channel_id}/messages/{message_id}"
        )
        await self._call(calls.Call(route=route, done_code=_UNKNOWN_MESSAGE))

    async def show_typing(self, channel_id: int) -> None:
        """Shows for ten seconds that the bot is typing."""
        await self.request("POST", f"/channels/{channel_id}/typing")

    async def open_direct_message(self, user_id: int) -> models.Channel:
        """Returns the channel for direct messages with a person.

        It works for everybody, but `send` raises
        `errors.ForbiddenError` if the person accepts no messages.
        Discord may stop a bot that opens too many.
        """
        raw = await self._call(
            calls.Call(
                route=routes.Route("POST", "/users/@me/channels"),
                body=uploads.Body(
                    json={"recipient_id": models.Snowflake(user_id)}
                ),
                is_idempotent=True,
            )
        )
        return models.decode(raw, models.Channel)

    async def fetch_permissions(
        self, channel_id: int, user_id: int
    ) -> permissions_lib.Permissions:
        """Returns what a member of a server may do in a channel.

        A thread has the permissions of its channel. In direct messages
        nobody has any, so do not ask for them there.
        """
        raw = await self.request(
            "GET", f"/channels/{channel_id}/permissions/member/{user_id}"
        )
        return models.decode(raw, _MemberPermissions).permissions

    async def react(
        self, channel_id: int, message_id: int, emoji: str
    ) -> None:
        """Adds a reaction.

        Args:
            channel_id: The channel of the message.
            message_id: The message.
            emoji: The emoji itself, or `name:id` for one that a server
                made.
        """
        name = urllib.parse.quote(emoji, safe="")
        await self.request(
            "PUT",
            f"/channels/{channel_id}/messages/{message_id}"
            f"/reactions/{name}/@me",
        )

    async def start_thread(
        self, channel_id: int, message_id: int, name: str
    ) -> models.Channel:
        """Starts a thread under a message."""
        raw = await self.request(
            "POST",
            f"/channels/{channel_id}/messages/{message_id}/threads",
            json={"name": name},
        )
        return models.decode(raw, models.Channel)

    async def history(
        self, channel_id: int, *, most: int | None = None
    ) -> AsyncGenerator[models.Message]:
        """Reads old messages, from the newest to the oldest.

        It asks for the next page only when your loop gets there.

        Args:
            channel_id: The channel.
            most: How many messages to read. Without it, all of them.
        """
        query: dict[str, str | int] = {}
        left = math.inf if most is None else most
        while left > 0:
            query["limit"] = size = int(min(left, _PAGE))
            raw = await self.request(
                "GET", f"/channels/{channel_id}/messages", query=query
            )
            page = models.decode(raw, list[models.Message])
            for message in page:
                yield message
            if len(page) < size:
                return
            query["before"] = page[-1].id
            left -= size

    async def set_commands(
        self, application_id: int, payload: Sequence[object]
    ) -> None:
        """Replaces all commands of the bot with these."""
        await self.request(
            "PUT", f"/applications/{application_id}/commands", json=payload
        )

    async def create_answer(
        self,
        interaction_id: int,
        token: models.Secret,
        kind: int,
        data: answers.Data = None,
        *,
        private: bool = False,
    ) -> None:
        """Gives the first answer to an interaction.

        Discord takes only one, and only within three seconds.

        Args:
            interaction_id: The interaction.
            token: The token of the interaction.
            kind: Discord's number for the kind of answer. 4 sends a
                message, 5 says that the bot is thinking, and 7 changes
                the message with the button.
            data: Text or a `layouts.Message` for 4 and 7, or the data
                that another kind needs.
            private: Whether only the person who asked can see it. This
                works for 4 and 5.

        Raises:
            ValueError: This kind cannot have such data, or be private.
        """
        path = f"/interactions/{interaction_id}/{token.reveal()}/callback"
        await self._call(
            calls.Call(
                route=routes.Route("POST", path),
                body=answers.write(kind, data, private=private),
                is_idempotent=True,
                done_code=_ANSWERED,
            )
        )

    async def edit_answer(
        self,
        application_id: int,
        token: models.Secret,
        message: str | layouts.Message,
        *,
        message_id: int | None = None,
    ) -> models.Message:
        """Changes an answer. If the bot was thinking, that is over.

        Args:
            application_id: The bot's application.
            token: The token of the interaction.
            message: How the answer looks from now on.
            message_id: Which later answer to change. Without it, the
                first one changes.
        """
        wanted = "@original" if message_id is None else message_id
        path = f"/webhooks/{application_id}/{token.reveal()}"
        return await self._edit(
            routes.Route("PATCH", f"{path}/messages/{wanted}", is_answer=True),
            message,
        )

    async def delete_answer(
        self, application_id: int, token: models.Secret
    ) -> None:
        """Deletes the first answer. It also ends "thinking"."""
        path = f"/webhooks/{application_id}/{token.reveal()}"
        route = routes.Route(
            "DELETE", f"{path}/messages/@original", is_answer=True
        )
        await self._call(calls.Call(route=route, done_code=_UNKNOWN_MESSAGE))

    async def send_follow_up(
        self,
        application_id: int,
        token: models.Secret,
        message: str | layouts.Message,
        *,
        private: bool = False,
    ) -> models.Message:
        """Sends one more message after the first answer.

        Args:
            application_id: The bot's application.
            token: The token of the interaction. It works for 15
                minutes.
            message: What to send.
            private: Whether only the person who asked can see it.
        """
        message = uploads.prepare(message)
        payload = layouts.MessagePayload.new(message, private=private)
        path = f"/webhooks/{application_id}/{token.reveal()}"
        raw = await self._call(
            calls.Call(
                route=routes.Route("POST", path, is_answer=True),
                body=uploads.Body.with_files(payload, message.files),
            )
        )
        return models.decode(raw, models.Message)

    async def _edit(
        self, route: routes.Route, message: str | layouts.Message
    ) -> models.Message:
        message = uploads.prepare(message)
        payload = layouts.MessagePayload.edit(message)
        raw = await self._call(
            calls.Call(
                route=route,
                body=uploads.Body.with_files(payload, message.files),
            )
        )
        return models.decode(raw, models.Message)

    async def _call(self, call: calls.Call) -> bytes:
        """Makes a call. A wrong token for the bot ends everything."""
        try:
            return await self._transport.call(call)
        except errors.UnauthorizedError as error:
            # With a token in the path, that one was refused. It belongs
            # to one interaction or webhook, so the bot can go on.
            if not call.route.has_token:
                self._transport.stop(error)
            raise
