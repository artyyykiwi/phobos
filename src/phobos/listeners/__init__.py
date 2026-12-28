"""Hears events, in any style.

Every style ends in `Dispatcher.subscribe`.
"""

from phobos.listeners.classes import EventHandler
from phobos.listeners.classes import Listener
from phobos.listeners.classes import NamedListener
from phobos.listeners.classes import Subscription
from phobos.listeners.dispatching import Dispatcher
from phobos.listeners.handlers import Handler
from phobos.listeners.handlers import HandlerFunction
from phobos.listeners.marks import listen
from phobos.listeners.names import guess_event
from phobos.listeners.streams import Stream
from phobos.listeners.subscribing import Subscriber

__all__ = [
    "Dispatcher",
    "EventHandler",
    "Handler",
    "HandlerFunction",
    "Listener",
    "NamedListener",
    "Stream",
    "Subscriber",
    "Subscription",
    "guess_event",
    "listen",
]
