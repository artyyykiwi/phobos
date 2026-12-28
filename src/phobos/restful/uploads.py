"""What a call carries: JSON, or a form."""

from collections.abc import Mapping, Sequence
import io
from typing import Literal, Self
import urllib.parse

import aiohttp
import msgspec

from phobos import layouts
from phobos import models
from phobos.restful import values


def prepare(
    message: str | layouts.Embed | layouts.Message,
    parts: models.MessageParts,
    *own: str,
    call: str,
    stickers: Sequence[int] = (),
    edits: Literal["message", "answer"] | None = None,
) -> layouts.Message:
    """Joins all parts to one message, and checks it.

    Args:
        message: What somebody gave to a call.
        parts: What else belongs to it, and maybe a wrong word. So these
            are not `**parts`, where `stickers` would get lost.
        *own: See `layouts.check_words`.
        call: The name of the call, for the same.
        stickers: See `layouts.check`.
        edits: See `layouts.check`.

    Raises:
        errors.InvalidMessageError: Discord would refuse it.
        ValueError: A word is none of `models.MessageParts`.
    """
    layouts.check_words(call, parts, *own)
    whole = layouts.join(message, **parts)
    layouts.check(whole, stickers=stickers, edits=edits)
    return whole


class Body(msgspec.Struct, frozen=True, kw_only=True):
    """The data of one call. Every try writes it again."""

    json: object = None
    files: Mapping[str, layouts.File] = {}
    """The files, by the names that Discord wants for their fields."""

    fields: Mapping[str, str] = {}
    """Text for more fields, for calls that do not read `json`."""

    form: Mapping[str, str | models.Secret] = {}
    """A form without files. The calls for a token read nothing else."""

    @classmethod
    def with_files(cls, json: object, files: Sequence[layouts.File]) -> Self:
        """Adds the files of a message to its data."""
        names = (f"files[{number}]" for number in range(len(files)))
        return cls(json=json, files=dict(zip(names, files, strict=True)))

    def write(self) -> aiohttp.FormData | aiohttp.Payload | None:
        """Prepares the data for one try."""
        if self.form:
            return aiohttp.BytesPayload(
                _write_pairs(self.form),
                content_type="application/x-www-form-urlencoded",
            )
        if self.files or self.fields:
            return self._write_form()
        if self.json is None:
            return None
        return aiohttp.BytesPayload(
            models.encode(self.json), content_type="application/json"
        )

    def _write_form(self) -> aiohttp.FormData:
        # Discord does not understand quoted names of fields.
        form = aiohttp.FormData(quote_fields=False, default_to_multipart=True)
        if self.json is not None:
            # This must be text. aiohttp makes one more file of bytes.
            form.add_field(
                "payload_json",
                models.encode(self.json).decode(),
                content_type="application/json",
            )
        for field, text in self.fields.items():
            form.add_field(field, text)
        for field, file in self.files.items():
            form.add_field(
                field,
                io.BytesIO(file.data),
                filename=file.name,
                content_type=values.kind_of_file(file.data),
            )
        return form


def _write_pairs(form: Mapping[str, str | models.Secret]) -> bytes:
    return urllib.parse.urlencode(
        {
            name: value.reveal() if isinstance(value, models.Secret) else value
            for name, value in form.items()
        },
        # Half a letter can come from a stranger. Discord refuses it.
        errors="replace",
    ).encode()
