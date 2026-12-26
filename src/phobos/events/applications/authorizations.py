"""Who lets the app in, and who puts it out.

Discord sends these only to a web server, so the gateway never brings
one. See `endpoint.WebhookEventEndpoint`.
"""

from phobos import models
from phobos.events import base


class ApplicationAuthorized(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Someone added the app to a server or to their own account."""

    user: models.User
    """Who did it."""

    scopes: tuple[models.OAuth2Scope, ...] = ()
    """What the app may do now."""

    integration_type: models.ApplicationIntegrationType | None = None
    """Whether it is in a server or with the person, if known."""

    guild: models.Guild | None = None
    """The server, if the app is in one now."""

    @property
    def guild_id(self) -> models.Snowflake | None:
        """The ID of the server, if there is one."""
        return self.guild.id if self.guild else None


class ApplicationDeauthorized(
    models.Model, base.Event, frozen=True, kw_only=True
):
    """Someone does not want the app any more.

    The access tokens for this person do not work any more. This is not
    about a server: when the bot leaves one, the gateway sends
    `GuildDelete`.
    """

    user: models.User
