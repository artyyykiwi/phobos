"""Reads commands from chat messages, such as `!play thriller`.

It runs the same commands as `/play`, and nobody has to change them.
"""

from phobos.chat.contexts import ChatCalls
from phobos.chat.contexts import ChatContext
from phobos.chat.readers import ChatReader
from phobos.chat.readers import Prefix

__all__ = ["ChatCalls", "ChatContext", "ChatReader", "Prefix"]
