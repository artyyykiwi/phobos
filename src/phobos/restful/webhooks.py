"""The smallest useful part: a webhook needs only its URL."""

from collections.abc import Sequence
import re
from typing import Final, Self, Unpack
import urllib.parse

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.restful import base
from phobos.restful import calls
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads
from phobos.restful import values

_UNKNOWN_CHANNEL: Final = 10_003
_UNKNOWN_MESSAGE: Final = 10_008
_UNKNOWN_WEBHOOK: Final = 10_015
"""Discord's codes for what is not there, or not any more."""

_URL: Final = re.compile(
    r"(?P<server>https?://[^/?#\s]+)/api(?:/v\d+)?"
    r"(?P<path>/webhooks/\d+/[\w-]+)(?:\?(?P<query>\S*))?"
)


class WebhookClient:
    """Posts messages into one channel, without a bot.

    Open it with `async with`. Treat the URL like a password. Anyone who
    has it can post in the channel, and even delete the webhook.

    It can read, change and delete the messages that this webhook sent,
    and no others. A message in a thread is found only with the
    `thread_id` of that thread. If the URL ends with `?thread_id=`, each
    call uses that one, unless you give another.

    Once the webhook is gone, every call raises
    `errors.NotFoundError` at once, because Discord blocks programs that
    keep trying. If only a thread is gone, that is so for the calls with
    this thread. A message that is gone ends nothing else.

    The methods of a message that comes back do not work, because they
    need a bot, and a webhook has none.
    """

    def __init__(
        self,
        url: str | models.Secret | models.Webhook,
        *,
        name: str | None = None,
    ) -> None:
        """Prepares everything, but does not connect.

        Example:
            hook = await channel.create_webhook(name="Bridge")
            async with restful.WebhookClient(hook) as webhook:
                await webhook.send("Hi", name="Ada")

        Args:
            url: The URL that Discord shows in the channel's settings.
                `?thread_id=` at its end posts into a thread. Or a whole
                `models.Webhook` with its token, so that nobody has to
                reveal it.
            name: The name to show, instead of the webhook's own.

        Raises:
            ValueError: This is not the URL of a webhook, or the webhook
                came without its token.
        """
        if isinstance(url, models.Webhook):
            url = _find_url(url)
        if isinstance(url, models.Secret):
            url = url.reveal()
        found = _match(url)
        if found is None:
            problem = _find_problem(url)
            # Some tools print the variables of a function that failed.
            del url
            raise ValueError(problem)
        # A URL without a version means a very old one to Discord.
        self._transport = transport.Transport(
            f"{found['server']}/api/{transport.VERSION}"
        )
        self._route = routes.Route("POST", found["path"])
        self._options = dict(urllib.parse.parse_qsl(found["query"] or ""))
        self._name = name
        self._gone_threads = set[object]()

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        await self._transport.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection."""
        await self._transport.close()

    async def send(
        self,
        message: str | layouts.Embed | layouts.Message = "",
        *,
        thread_id: int | None = None,
        thread_name: str | None = None,
        applied_tags: Sequence[int] = (),
        tts: bool = False,
        name: str | None = None,
        avatar_url: str | None = None,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Sends text, embeds, files, a poll or a layout.

        A forum has no messages of its own. There, name a thread, or
        start a post with `thread_name`. The `channel_id` of the answer
        is the ID of the new thread.

        Args:
            message: Text, an embed, or a whole message.
            thread_id: The thread to send it into.
            thread_name: The title of a new post, up to 100 characters.
                Only for a forum or a media channel.
            applied_tags: The IDs of up to five labels for the new post.
            tts: Whether Discord reads the text out loud to everyone who
                has the channel open.
            name: The name to show for this message only, up to 80
                characters. Without it, the one of this client.
            avatar_url: The address of the picture to show for this
                message only, such as `member.find_avatar_url()`.
            **parts: What else belongs to it, such as `embeds`, `files`
                and `components`. See `models.MessageParts`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
            errors.NotFoundError: The webhook or the thread is gone.
            errors.HTTPError: Discord refused it.
            errors.UnreachableError: The connection failed. The message
                may have arrived.
            ValueError: These options do not go together.
        """
        if thread_id is not None and thread_name is not None:
            raise ValueError(
                "`thread_id` is for a thread that exists, and `thread_name` "
                "starts a new one. Give only one of them."
            )
        if applied_tags and thread_name is None:
            raise ValueError(
                "Only a new post can have `applied_tags`. Give it a title "
                "with `thread_name`."
            )
        whole = uploads.prepare(
            message,
            parts,
            "applied_tags",
            "avatar_url",
            "name",
            "thread_id",
            "thread_name",
            "tts",
            call="send",
        )
        payload = msgspec.structs.replace(
            layouts.MessagePayload.new(whole, tts=tts),
            username=name or self._name or msgspec.UNSET,
            avatar_url=avatar_url or msgspec.UNSET,
            thread_name=(
                msgspec.UNSET if thread_name is None else thread_name
            ),
            applied_tags=(
                tuple(map(models.Snowflake, applied_tags)) or msgspec.UNSET
            ),
        )
        # Without `wait`, nobody learns that a message was not saved.
        # Without `with_components`, Discord drops layouts in silence.
        query: dict[str, str | int] = {
            **self._options,
            "wait": True,
            "with_components": True,
        }
        if thread_name is not None:
            query.pop("thread_id", None)
        raw = await self._call(
            calls.Call(
                route=self._route,
                body=uploads.Body.with_files(payload, whole.files),
                query=query | _name_thread(thread_id),
            )
        )
        return models.decode(raw, models.Message)

    async def get_message(
        self, message_id: int, *, thread_id: int | None = None
    ) -> models.Message:
        """Returns a message that this webhook has sent.

        Args:
            message_id: The message.
            thread_id: The thread that it is in.

        Raises:
            errors.NotFoundError: It is gone, somebody else wrote it, or
                it is in another thread.
        """
        call = self._name_message("GET", message_id, thread_id)
        return models.decode(await self._call(call), models.Message)

    async def edit_message(
        self,
        message_id: int,
        message: str | layouts.Embed | layouts.Message,
        *,
        thread_id: int | None = None,
        **parts: Unpack[models.MessageParts],
    ) -> models.Message:
        """Changes a message, so that it looks exactly like the new one.

        Old embeds, buttons and files go away, unless the new message
        has them too. Discord cannot add a poll to an old message, and
        cannot turn a layout back into a classic one.

        Args:
            message_id: The message. This webhook must have sent it.
            message: How it looks from now on.
            thread_id: The thread that it is in.
            **parts: See `send`. An edit cannot be `silent`, and it
                cannot bring a `poll`.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was changed.
            errors.NotFoundError: See `get_message`.
        """
        whole = uploads.prepare(
            message, parts, "thread_id", call="edit_message", edits="message"
        )
        payload = layouts.MessagePayload.edit(whole)
        call = self._name_message("PATCH", message_id, thread_id)
        raw = await self._call(
            msgspec.structs.replace(
                call,
                body=uploads.Body.with_files(payload, whole.files),
                query={**call.query, "with_components": True},
            )
        )
        return models.decode(raw, models.Message)

    async def delete_message(
        self, message_id: int, *, thread_id: int | None = None
    ) -> None:
        """Deletes a message that this webhook has sent.

        Args:
            message_id: The message.
            thread_id: The thread that it is in.

        Raises:
            errors.NotFoundError: See `get_message`.
        """
        await self._call(
            msgspec.structs.replace(
                self._name_message("DELETE", message_id, thread_id),
                done_code=_UNKNOWN_MESSAGE,
            )
        )

    async def get_webhook(self) -> models.Webhook:
        """Returns what Discord knows about this webhook.

        Its `channel_id` says where the messages go. Discord does not
        say here who made it.
        """
        call = calls.Call(route=routes.Route("GET", self._route.path))
        # The answer has the token, so no variable holds it.
        return models.decode(await self._call(call), models.Webhook)

    async def modify_webhook(
        self,
        *,
        name: models.Maybe[str] = msgspec.UNSET,
        avatar: models.Maybe[bytes | None] = msgspec.UNSET,
    ) -> models.Webhook:
        """Changes the webhook for everyone who uses it.

        Its URL stays the same. If you only want another name for your
        own messages, give `name` to `WebhookClient`.

        Args:
            name: Up to 80 characters. The words `clyde` and `discord`
                are not allowed.
            avatar: The bytes of its picture. None removes it.

        Raises:
            ValueError: Discord cannot read this picture.
        """
        fields = values.given(name=name, avatar=values.picture(avatar))
        call = calls.Call(
            route=routes.Route("PATCH", self._route.path),
            body=uploads.Body(json=fields),
        )
        # The answer has the token, so no variable holds it.
        return models.decode(await self._call(call), models.Webhook)

    async def delete_webhook(self) -> None:
        """Deletes the webhook for good, for everyone who has its URL.

        Its messages stay. Every later call raises
        `errors.NotFoundError`.
        """
        route = routes.Route("DELETE", self._route.path)
        await self._call(calls.Call(route=route, done_code=_UNKNOWN_WEBHOOK))
        self._transport.stop(
            errors.NotFoundError(
                str(route),
                status=404,
                code=_UNKNOWN_WEBHOOK,
                text="This client has deleted the webhook",
            )
        )

    def _name_message(
        self, method: str, message_id: int, thread_id: int | None
    ) -> calls.Call:
        """Names a message, in the thread of the URL if it has one."""
        known = self._options.get("thread_id")
        return calls.Call(
            route=routes.Route(
                method,
                f"{self._route.path}/messages/{values.number(message_id)}",
            ),
            query=({"thread_id": known} if known else {})
            | _name_thread(thread_id),
        )

    async def _call(self, call: calls.Call) -> bytes:
        """Makes a call, and notes when a place for it is gone."""
        thread_id = call.query.get("thread_id")
        if thread_id in self._gone_threads:
            raise errors.NotFoundError(
                str(call.route),
                status=404,
                code=_UNKNOWN_CHANNEL,
                text="An earlier call has shown that this thread is gone",
            )
        try:
            return await self._transport.call(call)
        except errors.UnauthorizedError as error:
            self._transport.stop(error)
            raise
        except errors.NotFoundError as error:
            if error.code == _UNKNOWN_CHANNEL and thread_id is not None:
                self._gone_threads.add(thread_id)
            elif error.code in {_UNKNOWN_CHANNEL, _UNKNOWN_WEBHOOK}:
                self._transport.stop(error)
            raise


def _match(url: object) -> re.Match[str] | None:
    """Reads the address. Type checkers can miss what is no text."""
    return _URL.fullmatch(url) if isinstance(url, str) else None


def _find_problem(url: object) -> str:
    """Says what is wrong with the address, and does not show it."""
    if isinstance(url, str):
        return (
            "This is not a webhook URL. It looks like "
            "https://discord.com/api/webhooks/<number>/<token>."
        )
    kind = type(url).__name__
    return f"The URL of a webhook must be a text, but this is {kind}." + (
        " Write url.decode()." if isinstance(url, bytes) else ""
    )


def _find_url(webhook: models.Webhook) -> models.Secret:
    """Returns the address of a webhook, with the token in it.

    Raises:
        ValueError: It came without its token.
    """
    if webhook.url is not None:
        return webhook.url
    if webhook.token is None:
        raise ValueError(
            "This webhook came without its token, so nobody can post with "
            "it. Discord shows a token only for a webhook that posts "
            "messages (WebhookType.INCOMING), and only to a bot with the "
            "permission MANAGE_WEBHOOKS."
        )
    return models.Secret(
        f"{base.URL}/webhooks/{values.number(webhook.id)}"
        f"/{webhook.token.reveal()}"
    )


def _name_thread(thread_id: int | None) -> dict[str, str]:
    return (
        {}
        if thread_id is None
        else {"thread_id": f"{values.number(thread_id)}"}
    )
