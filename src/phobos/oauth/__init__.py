"""Lets people log in with Discord, and acts for them after that."""

from phobos.oauth.attempts import LoginAttempt
from phobos.oauth.clients import OAuthClient
from phobos.oauth.cookies import Cookie
from phobos.oauth.cookies import CookieAttributes
from phobos.oauth.links import Prompt
from phobos.oauth.links import authorize_url
from phobos.oauth.links import is_safe_path
from phobos.oauth.stores import TokenStore
from phobos.oauth.web import LoginResult
from phobos.oauth.web import LoginStart
from phobos.oauth.web import Session
from phobos.oauth.web import WebLogin

__all__ = [
    "Cookie",
    "CookieAttributes",
    "LoginAttempt",
    "LoginResult",
    "LoginStart",
    "OAuthClient",
    "Prompt",
    "Session",
    "TokenStore",
    "WebLogin",
    "authorize_url",
    "is_safe_path",
]
