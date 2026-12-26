"""What every group of calls builds on: one open client."""

from collections.abc import Mapping
from typing import Final, Self

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.restful import calls
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads

URL: Final = f"https://discord.com/api/{transport.VERSION}"

_TOKEN_OF_A_PERSON: Final = 50_025
"""Discord's code for an OAuth2 token that does not work."""


class Caller:
    """Makes calls with the token of a bot.

    The methods write each ID with `:d` into the path. An ID that is
    text raises there, because `5/messages` would reach another call.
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
        fields: Mapping[str, str] | None = None,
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
            fields: Text for more fields of the form. Only a few calls
                want this instead of `json`.
            query: The part of the URL after `?`. `True` and `False`
                work too, and so do dates and lists.
            reason: The text for the server's audit log.

        Returns:
            The JSON of the answer, for `models.decode`. It is empty if
            Discord has nothing to say.

        Raises:
            errors.HTTPError: Discord refused the call.
            errors.UnreachableError: The connection failed.
            ValueError: A list in `query` is empty.
        """
        return await self._call(
            calls.Call(
                route=routes.Route(method, path),
                body=uploads.Body(
                    json=json, files=files or {}, fields=fields or {}
                ),
                query=query or {},
                reason=reason,
            )
        )

    async def _call(self, call: calls.Call) -> bytes:
        """Makes a call. A wrong token for the bot ends everything."""
        try:
            return await self._transport.call(call)
        except errors.UnauthorizedError as error:
            # A webhook, an interaction or a person has a token too, in
            # the path or in the data. Without it, the bot can go on.
            is_ours = not call.route.has_token
            if is_ours and error.code != _TOKEN_OF_A_PERSON:
                self._transport.stop(error)
            raise
