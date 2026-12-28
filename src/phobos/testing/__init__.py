"""Tests a bot in milliseconds, without Discord and without a token."""

from phobos.testing.calls import Call
from phobos.testing.calls import FakeRESTClient
from phobos.testing.clicking import click
from phobos.testing.clicking import pick
from phobos.testing.clicking import submit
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
    "click",
    "message",
    "pick",
    "run",
    "say",
    "submit",
]
