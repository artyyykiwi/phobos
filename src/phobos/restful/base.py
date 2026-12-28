"""What every group of calls builds on: one open client."""

import abc
from collections.abc import Mapping
from typing import Final, Self, override

from phobos import errors
from phobos import layouts
from phobos import models
from phobos.restful import calls
from phobos.restful import downloads
from phobos.restful import responses
from phobos.restful import routes
from phobos.restful import transport
from phobos.restful import uploads

URL: Final = f"https://discord.com/api/{transport.VERSION}"


class Caller(abc.ABC):
    """Makes calls, and reads what comes back.

    The methods write each ID with `values.number` into the path. An ID
    that is text raises there, because `5/messages` would reach another
    call.
    """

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

    @property
    def _model_calls(self) -> models.ModelCalls | None:
        """What the objects that it returns can act with, if any."""
        return None

    async def _ask[Kind](
        self,
        kind: type[Kind],
        method: str,
        path: str,
        *,
        json: object = None,
        files: Mapping[str, layouts.File] | None = None,
        fields: Mapping[str, str] | None = None,
        query: calls.Query | None = None,
        reason: str | None = None,
    ) -> Kind:
        """Makes a call like `request`, and reads the answer."""
        return self._read(
            await self.request(
                method,
                path,
                json=json,
                files=files,
                fields=fields,
                query=query,
                reason=reason,
            ),
            kind,
            path,
        )

    def _read[Kind](
        self, raw: bytes, kind: type[Kind], path: str = ""
    ) -> Kind:
        """Reads an answer. The objects in it can act with this client.

        Args:
            raw: The JSON.
            kind: What to make of it.
            path: Where it came from. A role and a member do not say
                what their server is, but the path does.
        """
        try:
            return models.decode(
                raw,
                kind,
                client=self._model_calls,
                guild_id=routes.find_guild(path),
            )
        except errors.DecodeError:
            # Some tools print the variables of a function that failed,
            # and the JSON may hold a token.
            del raw
            raise

    def _read_search[Kind](
        self, raw: bytes, kind: type[Kind], path: str
    ) -> Kind | models.SearchIndexNotReady:
        """Reads what a search found, if Discord can search already."""
        # Only the answer without results has a code.
        not_ready = self._read(raw, models.SearchIndexNotReady)
        return not_ready if not_ready.code else self._read(raw, kind, path)

    @abc.abstractmethod
    async def _call(self, call: calls.Call) -> bytes:
        """Makes one call."""


class BotCaller(Caller):
    """Makes calls with the token of a bot."""

    def __init__(self, token: str | models.Secret, *, url: str = URL) -> None:
        """Prepares everything, but does not connect.

        Args:
            token: The bot's token.
            url: Where the API is. Only tests need another place.

        Raises:
            ValueError: This cannot be a token.
        """
        # Some tools print the variables of a function that failed.
        if not isinstance(token, models.Secret):
            token = models.Secret(token)
        self._transport = transport.Transport(
            url.rstrip("/"),
            authorization=transport.authorize(
                "Bot", models.Secret.from_token(token)
            ),
        )

    async def __aenter__(self) -> Self:
        """Gets ready for calls."""
        await self._transport.open()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Closes every connection."""
        await self._transport.close()

    async def download(self, url: str, *, most: int = downloads.MOST) -> bytes:
        """Loads a file that is on Discord, such as a picture.

            picture = await rest.download(user.avatar_url)

        `attachment.read()` and `emoji.read()` are shorter.

        It never sends the token. It only loads from the two places
        where Discord keeps files, so a person who writes an address
        cannot send the bot anywhere else.

        Args:
            url: The address. It starts with
                `https://cdn.discordapp.com/` or with
                `https://media.discordapp.net/`.
            most: How many bytes the file may have. It is 25 MiB without
                this.

        Raises:
            errors.NotFoundError: The file is gone, or this is an old
                address of an attachment.
            errors.PayloadTooLargeError: It is larger than `most`.
            errors.UnreachableError: The connection failed.
            ValueError: This is another address, or `most` is not above
                0.
        """
        return await self._transport.download(url, most=most)

    @override
    async def _call(self, call: calls.Call) -> bytes:
        """Makes a call. A wrong token for the bot ends everything."""
        try:
            return await self._transport.call(call)
        except errors.UnauthorizedError as error:
            # A webhook, an interaction or a person has a token too, in
            # the path or in the data. Without it, the bot can go on.
            is_ours = not call.route.has_token
            if is_ours and error.code != responses.TOKEN_OF_A_PERSON:
                self._transport.stop(error)
            raise
