"""What the tests about tokens and people share."""

import base64
from collections.abc import Callable
import hashlib
import traceback

from fake_discord import oauth as fake_oauth
from fake_discord import rest as fake_rest
from phobos import models
from phobos import oauth
from phobos import restful

VERIFIER = "v" * 43
"""The secret behind the challenge in a link to Discord's page."""

OLD = models.AccessToken(
    access_token=models.Secret("old-access"),
    refresh_token=models.Secret("old-refresh"),
)
"""A token that Discord does not know."""


class Source:
    """Knows some tokens, one after the other."""

    def __init__(self, *tokens: str) -> None:
        self._tokens = [models.Secret(token) for token in tokens]
        self.dead: list[models.Secret] = []
        """The tokens that the client gave back."""

    async def get_token(self) -> models.Secret:
        return self._tokens[0]

    async def replace_token(self, dead: models.Secret) -> models.Secret | None:
        self.dead.append(dead)
        if len(self._tokens) > 1:
            del self._tokens[0]
            return self._tokens[0]
        return None


def make_client(discord: fake_rest.FakeREST) -> restful.TokenClient:
    """Makes a client that knows the secret of the application."""
    return restful.TokenClient(
        fake_oauth.CLIENT_ID, fake_oauth.SECRET, url=discord.url
    )


def get_code(
    discord: fake_rest.FakeREST,
    *,
    scopes: str = "identify",
    pkce: bool = False,
) -> str:
    """Lets somebody press the button on Discord's page."""
    raw = hashlib.sha256(VERIFIER.encode()).digest()
    challenge = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    url = oauth.authorize_url(
        fake_oauth.CLIENT_ID,
        scopes=scopes.split(),
        redirect_uri=fake_oauth.REDIRECT,
        code_challenge=challenge if pkce else None,
    )
    return discord.oauth.press(url)["code"]


async def exchange(
    discord: fake_rest.FakeREST, tokens: restful.TokenClient
) -> models.AccessToken:
    return await tokens.exchange_code(
        get_code(discord), redirect_uri=fake_oauth.REDIRECT
    )


def reveal(secret: models.Secret | None) -> str:
    assert secret is not None
    return secret.reveal()


def allow(
    discord: fake_rest.FakeREST, *tokens: str, scopes: str = "identify"
) -> None:
    """Makes Discord accept these tokens, each of another person."""
    for number, token in enumerate(tokens, start=42):
        user = fake_oauth.ada() | {"id": str(number), "username": token}
        permit = fake_oauth.Permit(user, tuple(scopes.split()), access=token)
        discord.oauth.permits.append(permit)


def repeat(accident: Callable[[], None], times: int) -> None:
    """Prepares the same accident for several tries."""
    for _ in range(times):
        accident()


def show(error: BaseException) -> str:
    """Returns the texts and the variables of an error and its causes.

    Some log tools write them down. They also follow errors that Python
    itself hides, and look into the functions of other packages. What a
    test knows does not count.
    """
    shown: list[str] = []
    cause: BaseException | None = error
    while cause is not None:
        told = traceback.TracebackException.from_exception(
            cause, capture_locals=True
        )
        shown += [str(cause), repr(cause), repr(vars(cause))]
        shown += [
            f"{frame.name}: {frame.locals}"
            for frame in told.stack
            if "/tests/" not in frame.filename.replace("\\", "/")
        ]
        cause = cause.__cause__ or cause.__context__
    return "\n".join(shown)
