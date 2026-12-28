"""Loads files from Discord, without a word about who asks."""

import http
from typing import Final
import urllib.parse

import aiohttp

from phobos import errors
from phobos.restful import responses

MOST: Final = 25 * 1024 * 1024
"""How many bytes a file may have, if nobody says a number.

Everybody can upload 20 MiB, and people who pay can upload more. So this
is enough for most files, and too little to fill the memory of a bot.
"""

ORIGINS: Final = frozenset(
    {"https://cdn.discordapp.com", "https://media.discordapp.net"}
)
"""Where Discord keeps files, as its page about images says."""

_TIMEOUT: Final = aiohttp.ClientTimeout(
    total=None,  # A large file takes its time.
    sock_connect=10,
    sock_read=30,
)

_ENDING: Final = ("/attachments/", "/ephemeral-attachments/")
"""Files whose address works only for a limited time."""

_OLD: Final = (
    "The address of an attachment works only for a limited time. If the file "
    "is on a message, `await message.fetch()` gets a new address."
)


async def load(
    session: aiohttp.ClientSession, url: str, *, most: int
) -> bytes:
    """Loads one file.

    Args:
        session: Whose connections to use. Nothing else of it goes out.
        url: The address of the file.
        most: How many bytes it may have.

    Raises:
        errors.HTTPError: The file is not there.
        errors.PayloadTooLargeError: It is larger than `most`.
        errors.UnreachableError: The connection failed.
        ValueError: This is no address of a file on Discord.
    """
    parts = _split(url)
    if most < 1:
        raise ValueError(f"`most` must be above 0, but it is {most}.")
    # The name of a file can be private, and the end of the address is a
    # key to it. So an error shows only where such files are.
    folder = parts.path.strip("/").partition("/")[0]
    place = f"GET {parts.scheme}://{parts.netloc}/{folder}/..."
    try:
        async with (
            # A session of its own has no headers and no cookies.
            aiohttp.ClientSession(
                connector=session.connector,
                connector_owner=False,
                cookie_jar=aiohttp.DummyCookieJar(),
            ) as stranger,
            stranger.get(
                parts.geturl(),
                # Or a small answer could grow while it is unpacked.
                headers={"Accept-Encoding": "identity"},
                allow_redirects=False,
                timeout=_TIMEOUT,
            ) as response,
        ):
            if response.status != http.HTTPStatus.OK:
                raise _refuse(place, parts.path, response)
            return await _read(response, most)
    except (aiohttp.ClientError, TimeoutError) as error:
        kind = type(error).__name__
    raise errors.UnreachableError(
        f"{place}: the connection to Discord failed ({kind})."
    )


def _split(url: object) -> urllib.parse.SplitResult:
    """Takes an address apart, if it leads to a file on Discord.

    A person may have written it. So the whole beginning must fit, and
    the error does not repeat it.
    """
    if url is None or url == "":
        raise ValueError(
            "There is no address to load from. It is None when nobody has "
            "uploaded a picture, such as for `user.avatar_url`."
        )
    parts = urllib.parse.urlsplit(url) if isinstance(url, str) else None
    if parts is None or f"{parts.scheme}://{parts.netloc}" not in ORIGINS:
        raise ValueError(
            "This is no file on Discord. The address must start with "
            "https://cdn.discordapp.com/ or https://media.discordapp.net/. "
            "For files from other places, use a library such as aiohttp."
        )
    return parts


async def _read(response: aiohttp.ClientResponse, most: int) -> bytes:
    """Reads the file, and stops when there is too much of it."""
    size = response.content_length
    if size is not None and size > most:
        raise errors.PayloadTooLargeError(
            f"This file has {size:,} bytes, and `most` allows {most:,}. "
            "Nothing was loaded."
        )
    data = bytearray()
    async for chunk in response.content.iter_any():
        data += chunk
        if len(data) > most:
            raise errors.PayloadTooLargeError(
                f"This file is larger than `most` allows: {most:,} bytes."
            )
    return bytes(data)


def _refuse(
    place: str, path: str, response: aiohttp.ClientResponse
) -> errors.HTTPError:
    """Says why there is no file."""
    status = response.status
    text = response.reason or "Discord gave no reason"
    if status in range(300, 400):
        text = "The file is in another place, and Phobos does not go there"
    is_gone = status in (http.HTTPStatus.FORBIDDEN, http.HTTPStatus.NOT_FOUND)
    is_old = is_gone and path.startswith(_ENDING)
    kind = responses.find_kind(status)
    return kind(
        place, status=status, code=0, text=text, advice=_OLD if is_old else ""
    )
