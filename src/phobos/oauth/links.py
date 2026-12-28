"""The link to Discord's page, and the way back."""

from collections.abc import Collection
from typing import Final, Literal
import urllib.parse

from phobos import models
from phobos import permissions as permissions_lib

PAGE: Final = "https://discord.com/oauth2/authorize"

LOCAL: Final = frozenset({"localhost", "127.0.0.1", "::1"})
"""The names of this computer. Only here, a website needs no HTTPS."""

NOT_WITH_PKCE: Final = models.OAuth2Scope.ROLE_CONNECTIONS_WRITE
"""Discord refuses this scope together with a `code_challenge`."""

_NO_CODE: Final = frozenset(
    {models.OAuth2Scope.BOT, models.OAuth2Scope.APPLICATIONS_COMMANDS}
)
"""With only these, a link can add an app, and nobody logs in."""

type Prompt = Literal["consent", "none"]
"""Whether Discord shows its page to people who allowed the same before.

`none` skips it for them, and `consent` always shows it.
"""


def authorize_url(
    client_id: int | str,
    *,
    scopes: Collection[models.OAuth2Scope | str] = (),
    redirect_uri: str | None = None,
    state: str | None = None,
    code_challenge: str | None = None,
    prompt: Prompt | None = None,
    permissions: permissions_lib.Permissions | None = None,
    guild_id: int | None = None,
    disable_guild_select: bool = False,
    integration_type: models.ApplicationIntegrationType | None = None,
) -> str:
    """Writes a link to the page where people allow an app something.

    This is all that the invite of a bot needs:

        oauth.authorize_url(
            1234,
            scopes=[models.OAuth2Scope.BOT],
            permissions=permissions.Permissions.SEND_MESSAGES,
        )

    For a login, use `WebLogin` or `OAuthClient.start_login`. They make
    `state` and `code_challenge`, which keep strangers out, and check
    them at the end.

    Args:
        client_id: The ID of your application.
        scopes: What you ask for. Without any, Discord takes what you
            chose on the page Installation of your application.
        redirect_uri: Where Discord sends the person afterwards. It must
            stand on the page OAuth2 of your application, letter by
            letter.
        state: Text that comes back unchanged.
        code_challenge: What proves later that the same program asks.
        prompt: `none` skips the page for people who allowed the same
            before. `consent` always shows it.
        permissions: What the bot may do in the server.
        guild_id: The server that is chosen already.
        disable_guild_select: Whether nobody can choose another one.
        integration_type: Whether the app goes into a server or to the
            person.

    Raises:
        ValueError: Discord would refuse this link.
    """
    names = check_scopes(scopes)
    # With a way back, somebody waits for the answer.
    has_answer = redirect_uri is not None or bool({*names} - _NO_CODE)
    if code_challenge is not None and NOT_WITH_PKCE in names:
        raise ValueError(
            f"Discord refuses the scope {NOT_WITH_PKCE.value} together with "
            "`code_challenge`. Leave out the challenge for this link."
        )
    pairs: dict[str, str | int | None] = {
        "client_id": client_id,
        "response_type": "code" if has_answer else None,
        "scope": " ".join(names) or None,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256" if code_challenge else None,
        "prompt": prompt,
        "permissions": None if permissions is None else int(permissions),
        "guild_id": guild_id,
        "disable_guild_select": "true" if disable_guild_select else None,
        "integration_type": (
            None if integration_type is None else int(integration_type)
        ),
    }
    given = {name: value for name, value in pairs.items() if value is not None}
    query = urllib.parse.urlencode(given, quote_via=urllib.parse.quote)
    return f"{PAGE}?{query}"


def check_scopes(
    scopes: Collection[models.OAuth2Scope | str],
) -> tuple[models.OAuth2Scope, ...]:
    """Returns each scope once, in the same order.

    Raises:
        ValueError: One of them cannot stand in a link.
    """
    if isinstance(scopes, str):
        raise ValueError(
            "The scopes are a list, such as [models.OAuth2Scope.IDENTIFY]. "
            f"This is one text: {scopes!r}."
        )
    names = tuple(dict.fromkeys(map(models.OAuth2Scope, scopes)))
    for name in names:
        if not name.value or " " in name.value:
            raise ValueError(
                f"{name.value!r} is no scope. Write each one for itself."
            )
    if models.OAuth2Scope.APPLICATIONS_COMMANDS_UPDATE in names:
        raise ValueError(
            "Nobody can allow applications.commands.update on Discord's "
            "page. Use `get_client_credentials_token` for it."
        )
    return names


def check_redirect_uri(redirect_uri: str) -> str:
    """Finds the mistakes that Discord would show only to visitors.

    Raises:
        ValueError: This address cannot work, or it is not safe.
    """
    split = urllib.parse.urlsplit(redirect_uri)
    problem = ""
    # Without `http://`, the name of a website looks like a scheme.
    is_whole = split.scheme and (split.netloc or split.path.startswith("/"))
    if not is_whole or any(sign.isspace() for sign in redirect_uri):
        problem = "It is a whole address without spaces."
    elif split.fragment or redirect_uri.endswith("#"):
        problem = "It cannot have a `#`."
    elif split.scheme in {"http", "https"} and not split.hostname:
        problem = "It has no name of a website."
    elif split.scheme == "http" and split.hostname not in LOCAL:
        problem = (
            "It needs https, or everybody on the way can read the code. Only "
            "localhost works without it."
        )
    if problem:
        raise ValueError(
            f"{redirect_uri!r} cannot be the redirect URI. {problem} Such as "
            "https://example.com/callback, or http://localhost:8080/callback "
            "while you try it."
        )
    return redirect_uri


def is_safe_path(path: str) -> bool:
    """Whether an address stays on your own website.

    Ask this before you send somebody to an address that came from
    outside, such as from `?next=`. Without it, a stranger can write a
    link that starts on your website and ends on another one.

    Args:
        path: Such as `/settings?tab=2`.
    """
    return (
        path.startswith("/")
        and not path.startswith("//")
        # Browsers read this as a slash, and leave out the others.
        and "\\" not in path
        and path.isprintable()
    )
