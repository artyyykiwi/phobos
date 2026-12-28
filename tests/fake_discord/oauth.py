"""Discord's login in small: its page, its codes and its tokens.

It follows Discord's documentation of December 2026. Where that says
nothing, it is as strict as the standards allow: a code and a refresh
token work once.
"""

import base64
import dataclasses
import hashlib
import itertools
from typing import Any
import urllib.parse

CLIENT_ID = 1234
SECRET = "client-secret"
REDIRECT = "https://example.com/callback"
ISSUER = "https://discord.com"
WEEK = 604_800
NOT_WITH_PKCE = "role_connections.write"

type Json = dict[str, Any]


class NoTokenError(Exception):
    """The answer of the address for tokens when it refuses."""

    def __init__(self, status: int, error: str, text: str = "") -> None:
        super().__init__(error)
        self.status = status
        self.body = {"error": error}
        if text:
            self.body["error_description"] = text


@dataclasses.dataclass
class Permit:
    """What one person allowed the app to do."""

    user: Json
    scopes: tuple[str, ...]
    access: str = ""
    refresh: str = ""


@dataclasses.dataclass
class Code:
    """What a code stands for, until somebody uses it."""

    permit: Permit
    redirect: str | None
    challenge: str | None


def ada() -> Json:
    return {
        "id": "42",
        "username": "ada",
        "global_name": "Ada",
        "avatar": None,
        "discriminator": "0",
        "email": "ada@example.com",
        "verified": True,
    }


class FakeOAuth:
    """The part of Discord that people see when they log in."""

    def __init__(self) -> None:
        self.redirects = {REDIRECT, "http://localhost:8080/callback"}
        self.is_public = False
        """Whether `Public Client` is on in the settings of the app."""

        self.permits: list[Permit] = []
        """What works now. A person who removes the app leaves it."""

        self.codes: dict[str, Code] = {}
        self.guild: Json | None = None
        """The server that somebody adds the bot to."""

        self.pages: list[dict[str, str]] = []
        """What each opened page was asked for."""

        self._numbers = itertools.count(1)

    def press(
        self, url: str, *, user: Json | None = None, cancel: bool = False
    ) -> dict[str, str]:
        """Opens Discord's page and presses a button.

        Returns:
            What comes after `?` in the address that the browser goes to.
        """
        split = urllib.parse.urlsplit(url)
        assert split.netloc == "discord.com"
        assert split.path == "/oauth2/authorize"
        pairs = urllib.parse.parse_qsl(split.query, strict_parsing=True)
        asked = dict(pairs)
        assert len(asked) == len(pairs), "A name is there twice."
        self.pages.append(asked)
        assert asked["client_id"] == str(CLIENT_ID), "Unknown application"
        assert asked["response_type"] == "code"
        assert asked["redirect_uri"] in self.redirects, "Invalid redirect_uri"
        answer = {"iss": ISSUER}
        if "state" in asked:
            answer["state"] = asked["state"]
        scopes = tuple(asked["scope"].split())
        assert scopes, "No scope"
        challenge = asked.get("code_challenge")
        if challenge is not None:
            assert asked["code_challenge_method"] == "S256"
            if NOT_WITH_PKCE in scopes:
                return answer | {"error": "invalid_scope"}
        if cancel:
            return answer | {
                "error": "access_denied",
                "error_description": "The resource owner denied the request",
            }
        code = f"code-{next(self._numbers)}"
        self.codes[code] = Code(
            Permit(user or ada(), scopes), asked["redirect_uri"], challenge
        )
        if "bot" in scopes:
            answer |= {"guild_id": "99", "permissions": "0"}
        return answer | {"code": code}

    def give_token(self, form: dict[str, str], basic: str) -> Json:
        """Answers `POST /oauth2/token`.

        Args:
            form: The fields that arrived.
            basic: The header with the client ID and the secret.
        """
        kind = form.get("grant_type")
        has_secret = self._check_app(form, basic)
        if kind == "authorization_code":
            return self._use_code(form, has_secret=has_secret)
        if kind == "refresh_token":
            if not (has_secret or self.is_public):
                raise NoTokenError(401, "invalid_client")
            for permit in self.permits:
                if permit.refresh == form.get("refresh_token", "-"):
                    return self._renew(permit)
            raise NoTokenError(
                400, "invalid_grant", 'Invalid "refresh_token" in request'
            )
        if kind == "client_credentials":
            if not has_secret:
                raise NoTokenError(401, "invalid_client")
            permit = Permit(ada(), tuple(form["scope"].split()))
            self.permits.append(permit)
            answer = self._renew(permit)
            permit.refresh = ""
            del answer["refresh_token"]
            return answer
        raise NoTokenError(400, "unsupported_grant_type")

    def revoke(self, form: dict[str, str], basic: str) -> None:
        """Answers `POST /oauth2/token/revoke`: all tokens end."""
        self._check_app(form, basic)
        for permit in self.permits:
            if form["token"] in {permit.access, permit.refresh}:
                self.remove_app(permit.user["id"])
                return

    def remove_app(self, user_id: str) -> None:
        """Does what a person can do in the settings of Discord."""
        self.permits = [
            permit for permit in self.permits if permit.user["id"] != user_id
        ]

    def find(self, access: str) -> Permit | None:
        """Finds what a person allowed, by the access token."""
        for permit in self.permits:
            if permit.access == access:
                return permit
        return None

    def _check_app(self, form: dict[str, str], basic: str) -> bool:
        """Returns if the app proved who it is."""
        kind, _, text = basic.partition(" ")
        if kind == "Basic":
            name, _, secret = base64.b64decode(text).decode().partition(":")
        else:
            name = form.get("client_id", "")
            secret = form.get("client_secret", "")
        if name != str(CLIENT_ID) or secret not in {"", SECRET}:
            raise NoTokenError(401, "invalid_client")
        return secret == SECRET

    def _use_code(self, form: dict[str, str], *, has_secret: bool) -> Json:
        code = self.codes.pop(form.get("code", ""), None)
        if code is None:
            raise NoTokenError(
                400, "invalid_grant", 'Invalid "code" in request.'
            )
        verifier = form.get("code_verifier")
        if verifier is None and not has_secret:
            raise NoTokenError(401, "invalid_client")
        if (verifier is None) != (code.challenge is None):
            raise NoTokenError(
                400, "invalid_request", 'Invalid "code_verifier"'
            )
        if verifier is not None:
            assert 43 <= len(verifier) <= 128
            raw = hashlib.sha256(verifier.encode("ascii")).digest()
            challenge = base64.urlsafe_b64encode(raw).decode().rstrip("=")
            if challenge != code.challenge:
                raise NoTokenError(
                    400, "invalid_grant", 'Invalid "code_verifier"'
                )
        if form.get("redirect_uri") != code.redirect:
            raise NoTokenError(
                400, "invalid_grant", 'Invalid "redirect_uri" in request.'
            )
        self.permits.append(code.permit)
        answer = self._renew(code.permit)
        if "bot" in code.permit.scopes and self.guild is not None:
            answer["guild"] = self.guild
        return answer

    def _renew(self, permit: Permit) -> Json:
        """Makes a new pair. The old one is dead."""
        number = next(self._numbers)
        permit.access = f"access-{number}"
        permit.refresh = f"refresh-{number}"
        return {
            "token_type": "Bearer",
            "access_token": permit.access,
            "refresh_token": permit.refresh,
            "expires_in": WEEK,
            # Discord never names this one.
            "scope": " ".join(s for s in permit.scopes if s != "bot"),
        }
