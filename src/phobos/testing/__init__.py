"""Tests a bot in milliseconds, without Discord and without a token."""

from phobos.testing.calls import Call
from phobos.testing.calls import FakeRESTClient
from phobos.testing.contexts import Answer
from phobos.testing.contexts import FakeContext
from phobos.testing.running import message
from phobos.testing.running import run
from phobos.testing.running import say

__all__ = [
    "Answer",
    "Call",
    "FakeContext",
    "FakeRESTClient",
    "message",
    "run",
    "say",
]
