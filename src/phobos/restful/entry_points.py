"""Keeps the command that opens an activity, when all others change.

Discord calls it the Entry Point command.
"""

from collections.abc import Sequence
from typing import Final

from phobos import errors
from phobos import models
from phobos.restful import values
from phobos.restful.methods import commands

_LEFT_OUT: Final = 50_240
"""Discord's code for a list of commands that lacks this one.

The documentation does not have the number. The error itself says what
is wrong.
"""


async def replace_commands(
    client: commands.CommandMethods,
    application_id: int,
    payload: Sequence[object],
) -> None:
    """Replaces the commands of a bot, but not its Entry Point command.

    Only an app with an activity has one. So Phobos looks for it only
    after Discord has missed it.

    Raises:
        errors.HTTPError: Discord refused the commands.
    """
    path = f"/applications/{values.number(application_id)}/commands"
    try:
        await client.request("PUT", path, json=values.permissions(payload))
    except errors.HTTPError as error:
        if error.code != _LEFT_OUT:
            raise
        known = await client.get_global_application_commands(
            application_id,
            # Without this, its names in other languages would be lost.
            with_localizations=True,
        )
        kept = [
            # A list for Discord has no place for these two.
            models.replace(command, application_id=None, version=None)
            for command in known
            if command.type == models.CommandType.PRIMARY_ENTRY_POINT
        ]
        if not kept:
            raise
        together = values.permissions([*payload, *kept])
        await client.request("PUT", path, json=together)
