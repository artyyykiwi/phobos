"""What OAuth2 answers when someone allows an app to do something."""

from collections.abc import Mapping
import datetime
import types
from typing import Final

import msgspec

from phobos.models.applications import applications
from phobos.models.applications import scopes as scopes_lib
from phobos.models.basics import base
from phobos.models.basics import secrets
from phobos.models.channels import webhooks
from phobos.models.guilds import guilds
from phobos.models.users import users


class AccessToken(base.Model, frozen=True, kw_only=True):
    """The key to what someone allowed.

    Discord also gives one to players of a game who have no account.
    """

    access_token: secrets.Secret
    type: str = msgspec.field(name="token_type", default="Bearer")
    """The word before the token in a request."""

    expires_in: int | None = None
    """How many seconds it works, counted from Discord's answer."""

    expires_at: datetime.datetime | None = msgspec.field(
        name="expires_at_s", default=None
    )
    """When it ends. A `restful.TokenClient` works it out."""

    refresh_token: secrets.Secret | None = None
    """Gets the next token. Not every way to sign in gives one."""

    id_token: secrets.Secret | None = None
    """Says who someone is, signed by Discord, for OpenID Connect."""

    scope: str = ""
    """What the person allowed, as one text. `scopes` is easier."""

    guild: guilds.Guild | None = None
    """The server that got the bot, if `BOT` was asked for too."""

    webhook: webhooks.Webhook | None = None
    """The new webhook, if `WEBHOOK_INCOMING` was asked for."""

    def __post_init__(self) -> None:
        """Finds text from a database where Phobos needs more.

        Raises:
            ValueError: A log would show such a token.
        """
        for name, (kind, advice) in _KINDS.items():
            if not isinstance(getattr(self, name), kind):
                del self  # Some tools print the variables.
                raise ValueError(
                    f"`{name}` of an AccessToken needs {advice}. If you "
                    "store the whole token as JSON, `models.decode` does it."
                )

    @property
    def scopes(self) -> tuple[scopes_lib.OAuth2Scope, ...]:
        """What the person allowed.

        `"identify" in token.scope` is also true for `identify.premium`.
        Here, it is not.
        """
        return tuple(map(scopes_lib.OAuth2Scope, self.scope.split()))


_SECRET: Final = "`models.Secret(text)`, and not only the text"

_KINDS: Final[Mapping[str, tuple[type | types.UnionType, str]]] = {
    "access_token": (secrets.Secret, _SECRET),
    "refresh_token": (secrets.Secret | None, _SECRET),
    "id_token": (secrets.Secret | None, _SECRET),
    "expires_at": (
        datetime.datetime | None,
        "a time, such as `datetime.datetime.fromisoformat(text)`",
    ),
}
"""What the fields of a token must be. Python itself does not look."""


class AuthorizationInformation(base.Model, frozen=True, kw_only=True):
    """What an access token is good for."""

    application: applications.Application | None = None
    scopes: tuple[scopes_lib.OAuth2Scope, ...] = ()
    expires: datetime.datetime | None = None
    user: users.User | None = None
    """Who allowed it. Only with the scope `IDENTIFY`."""


class OAuth2Key(base.Model, frozen=True, kw_only=True):
    """A public key. It proves that Discord signed an `id_token`."""

    key_id: str = msgspec.field(name="kid", default="")
    """The start of an `id_token` says which key it needs."""

    key_type: str = msgspec.field(name="kty", default="")
    algorithm: str = msgspec.field(name="alg", default="")
    use: str = ""
    """What the key is for. `sig` stands for signatures."""

    modulus: str = msgspec.field(name="n", default="")
    """A large number as Base64, in the form for web addresses."""

    exponent: str = msgspec.field(name="e", default="")
    """A number in the same form."""


class OAuth2Keys(base.Model, frozen=True, kw_only=True):
    """The public keys that Discord uses now."""

    keys: tuple[OAuth2Key, ...] = ()
