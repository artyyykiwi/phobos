"""Messages in lobbies, and between people of whom one is in a game.

Discord sends these only to a web server, so the gateway never brings
one. See `endpoint.WebhookEventEndpoint`.
"""

from phobos import models
from phobos.events import base


class LobbyMessageEvent(base.Event):
    """Something happened to one message in a lobby."""

    __slots__ = ()

    id: models.Snowflake
    lobby_id: models.Snowflake | None


class LobbyMessageCreate(
    models.LobbyMessage, LobbyMessageEvent, frozen=True, kw_only=True
):
    """There is a new message in a lobby."""


class LobbyMessageUpdate(
    models.LobbyMessage, LobbyMessageEvent, frozen=True, kw_only=True
):
    """A message in a lobby changed. These are its new contents."""


class LobbyMessageDelete(
    models.Model, LobbyMessageEvent, frozen=True, kw_only=True
):
    """A message in a lobby is gone. Only its IDs are left."""

    id: models.Snowflake
    lobby_id: models.Snowflake | None = None


class GameDirectMessageEvent(base.Event):
    """Something happened to one DM, while someone of the two plays."""

    __slots__ = ()

    id: models.Snowflake
    content: str
    author: models.User | None


class GameDirectMessageCreate(
    models.GameDirectMessage, GameDirectMessageEvent, frozen=True, kw_only=True
):
    """There is a new DM."""


class GameDirectMessageUpdate(
    models.GameDirectMessage, GameDirectMessageEvent, frozen=True, kw_only=True
):
    """A DM changed. These are its new contents."""


class GameDirectMessageDelete(
    models.GameDirectMessage, GameDirectMessageEvent, frozen=True, kw_only=True
):
    """A DM is gone. This is what was in it."""
