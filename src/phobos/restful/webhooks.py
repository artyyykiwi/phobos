"""The smallest useful part: a webhook needs only its URL."""

import re
from typing import Final, Self
import urllib.parse

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.restful import calls
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads

_URL: Final = re.compile(
    r"(?P<server>https?://[^/?#\s]+)/api(?:/v\d+)?"
    r"(?P<path>/webhooks/\d+/[\w-]+)(?:\?(?P<query>\S*))?"
)


class WebhookClient:
    """Posts messages into one channel, without a bot.

    Open it with `async with`. Treat the URL like a password. Anyone who
    has it can post in the channel.
    """

    def __init__(self, url: str, *, name: str | None = None) -> None:
        """Prepares everything, but does not connect.

        Args:
            url: The URL that Discord shows in the channel's settings.
                `?thread_id=` at its end posts into a thread.
            name: The name to show, instead of the webhook's own.

        Raises:
            ValueError: This is not the URL of a webhook.
        """
        found = _URL.fullmatch(url)
        if found is None:
            raise ValueError(
                "This is not a webhook URL. It looks like "
                "https://discord.com/api/webhooks/<number>/<token>."
            )
        # A URL without a version means a very old one to Discord.
        self._transport = transport.Transport(
            f"{found['server']}/api/{transport.VERSION}"
        )
        self._route = routes.Route("POST", found["path"])
        # Without `wait`, nobody learns that a message was not saved.
        # Without `with_components`, Discord drops layouts in silence.
        self._query: calls.Query = {
            **dict(urllib.parse.parse_qsl(found["query"] or "")),
            "wait": True,
            "with_components": True,
        }
        self._name = name

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        await self._transport.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection."""
        await self._transport.close()

    async def send(self, message: str | layouts.Message) -> models.Message:
        """Sends text, embeds, files, a poll or a layout.

        The methods of the message that comes back do not work, because
        they need a bot, and a webhook has none.

        Raises:
            errors.InvalidMessageError: Discord would refuse it, so
                nothing was sent.
            errors.NotFoundError: The webhook is gone. From then on
                every call raises, because Discord blocks programs that
                keep trying.
            errors.HTTPError: Discord refused it.
            errors.UnreachableError: The connection failed. The message
                may have arrived.
        """
        message = uploads.prepare(message)
        payload = msgspec.structs.replace(
            layouts.MessagePayload.new(message),
            username=self._name or msgspec.UNSET,
        )
        call = calls.Call(
            route=self._route,
            body=uploads.Body.with_files(payload, message.files),
            query=self._query,
        )
        try:
            raw = await self._transport.call(call)
        except (errors.UnauthorizedError, errors.NotFoundError) as error:
            self._transport.stop(error)
            raise
        return models.decode(raw, models.Message)
