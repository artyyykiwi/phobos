"""The calls that send a message or an answer, or change one."""

from collections.abc import Sequence
import secrets
from typing import Final, Unpack

import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import answers
from phobos.restful import base
from phobos.restful import calls
from phobos.restful import routes
from phobos.restful import uploads
from phobos.restful import values

_ANSWERED: Final = 40_060
"""Discord's code for an interaction that has an answer already."""

_UNKNOWN_MESSAGE: Final = 10_008
"""Discord's code for a message that is not there, or not any more."""


class SendingMethods(base.Caller):
    """The calls that send a message or an answer, or change one."""

    async def send_message(
        self,
        channel_id: int,
        text: str | layouts.Embed | layouts.Message = "",
        *,
        reply_to: int | None = None,
        stickers: Sequence[int] = (),
        tts: bool = False,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Does the same as `send`.

        Args:
            channel_id: The channel.
            text: What to send. It can also be an embed or a message.
            reply_to: See `send`.
            stickers: See `send`.
            tts: See `send`.
            **parts: See `send`.
        """
        return await self.send(
            channel_id,
            text,
            reply_to=reply_to,
            stickers=stickers,
            tts=tts,
            **parts,
        )

    async def send(
        self,
        channel_id: int,
        message: str | layouts.Embed | layouts.Message = "",
        *,
        reply_to: int | None = None,
        stickers: Sequence[int] = (),
        tts: bool = False,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Sends text, embeds, files, a poll, a layout or stickers.

        Args:
            channel_id: The channel.
            message: Text, an embed, or a whole message.
            reply_to: The ID of a message in the same channel. Then this
                is a reply, but its author gets no ping. If that message
                is gone, this one arrives without it. The bot needs the
                permission READ_MESSAGE_HISTORY for a reply.
            stickers: The IDs of up to three stickers of the server. The
                text may be empty then. A layout cannot have any.
            tts: Whether Discord reads the text out loud to everyone who
                has the channel open. The bot needs the permission
                SEND_TTS_MESSAGES.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        whole = uploads.prepare(
            message,
            parts,
            "reply_to",
            "stickers",
            "tts",
            call="send",
            stickers=stickers,
        )
        payload = msgspec.structs.replace(
            layouts.MessagePayload.new(
                whole, reply_to=reply_to, stickers=stickers, tts=tts
            ),
            # Discord knows this number for some minutes. If a message
            # comes again after a lost answer, it is not posted twice.
            nonce=secrets.token_urlsafe(16),
            enforce_nonce=True,
        )
        raw = await self._call(
            calls.Call(
                route=routes.Route(
                    "POST", f"/channels/{values.number(channel_id)}/messages"
                ),
                body=uploads.Body.with_files(payload, whole.files),
                is_idempotent=True,
            )
        )
        return self._read(raw, models.Message)

    async def edit_message(
        self,
        channel_id: int,
        message_id: int,
        message: str | layouts.Embed | layouts.Message,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Changes a message, so that it looks exactly like the new one.

        Old embeds, buttons and files go away, unless the new message
        has them too. Discord cannot add a poll to an old message, and
        cannot turn a layout back into a classic one.

        Args:
            channel_id: The channel.
            message_id: The message. The bot must have written it.
            message: How it looks from now on.
            **parts: See `send`. An edit cannot be `silent`, and it
                cannot bring a `poll`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
        """
        whole = uploads.prepare(
            message, parts, call="edit_message", edits="message"
        )
        payload = layouts.MessagePayload.edit(whole)
        if whole.layout:
            # A layout has no stickers. So Discord refuses this edit of
            # a message with some, unless it takes them away by name.
            payload = msgspec.structs.replace(payload, sticker_ids=())
        return await self._edit(
            routes.Route(
                "PATCH",
                f"/channels/{values.number(channel_id)}"
                f"/messages/{values.number(message_id)}",
            ),
            payload,
            whole.files,
        )

    async def create_answer(
        self,
        interaction_id: int,
        token: models.Secret,
        kind: int,
        data: answers.Data = None,
        *,
        private: bool = False,
        **parts: Unpack[models.MessageParts],
    ) -> None:
        """Gives the first answer to an interaction.

        Discord takes only one, and only within three seconds.

        Args:
            interaction_id: The interaction.
            token: The token of the interaction.
            kind: Discord's number for the kind of answer. 4 sends a
                message, 5 says that the bot is thinking, and 7 changes
                the message with the button.
            data: Text, an embed or a message for 4 and 7, or the data
                that another kind needs.
            private: Whether only the person who asked can see it. This
                works for 4 and 5.
            **parts: What else belongs to the message of 4 and 7. See
                `send` and `edit_message`.

        Raises:
            ValueError: This kind cannot have such data, or be private.
        """
        await self._call(
            calls.Call(
                route=routes.to_interaction(interaction_id, token),
                body=answers.write(kind, data, private=private, **parts),
                is_idempotent=True,
                done_code=_ANSWERED,
            )
        )

    async def edit_answer(
        self,
        application_id: int,
        token: models.Secret,
        message: str | layouts.Embed | layouts.Message,
        *,
        message_id: int | None = None,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Changes an answer. If the bot was thinking, that is over.

        Args:
            application_id: The bot's application.
            token: The token of the interaction.
            message: How the answer looks from now on.
            message_id: Which later answer to change. Without it, the
                first one changes.
            **parts: See `send`. A change cannot be `silent`. A `poll`
                works only while the bot is thinking.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
        """
        route = _find_answer("PATCH", application_id, token, message_id)
        whole = uploads.prepare(
            message, parts, "message_id", call="edit_answer", edits="answer"
        )
        payload = layouts.MessagePayload.edit(whole)
        return await self._edit(route, payload, whole.files)

    async def get_answer(
        self,
        application_id: int,
        token: models.Secret,
        *,
        message_id: int | None = None,
    ) -> models.Message:
        """Returns an answer as it is now, also a private one.

        Args:
            application_id: The bot's application.
            token: The token of the interaction.
            message_id: Which later answer to return. Without it, it is
                the first one.
        """
        route = _find_answer("GET", application_id, token, message_id)
        return self._read(
            await self._call(calls.Call(route=route)), models.Message
        )

    async def delete_answer(
        self,
        application_id: int,
        token: models.Secret,
        *,
        message_id: int | None = None,
    ) -> None:
        """Deletes an answer. For the first one, it ends "thinking" too.

        Args:
            application_id: The bot's application.
            token: The token of the interaction.
            message_id: Which later answer to delete. Without it, it is
                the first one.
        """
        route = _find_answer("DELETE", application_id, token, message_id)
        await self._call(calls.Call(route=route, done_code=_UNKNOWN_MESSAGE))

    async def send_follow_up(
        self,
        application_id: int,
        token: models.Secret,
        message: str | layouts.Embed | layouts.Message = "",
        *,
        private: bool = False,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Sends one more message after the first answer.

        Args:
            application_id: The bot's application.
            token: The token of the interaction. It works for 15
                minutes.
            message: What to send.
            private: Whether only the person who asked can see it.
            **parts: See `send`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
        """
        whole = uploads.prepare(
            message, parts, "private", call="send_follow_up"
        )
        payload = layouts.MessagePayload.new(whole, private=private)
        raw = await self._call(
            calls.Call(
                route=routes.to_answer("POST", application_id, token),
                body=uploads.Body.with_files(payload, whole.files),
            )
        )
        return self._read(raw, models.Message)

    async def _edit(
        self,
        route: routes.Route,
        payload: layouts.MessagePayload,
        files: Sequence[layouts.File],
    ) -> models.Message:
        raw = await self._call(
            calls.Call(
                route=route, body=uploads.Body.with_files(payload, files)
            )
        )
        return self._read(raw, models.Message)


def _find_answer(
    method: str,
    application_id: int,
    token: models.Secret,
    message_id: int | None,
) -> routes.Route:
    """Names a call for the first answer, or for the later one."""
    wanted = (
        "@original" if message_id is None else f"{values.number(message_id)}"
    )
    return routes.to_answer(
        method, application_id, token, f"/messages/{wanted}"
    )
