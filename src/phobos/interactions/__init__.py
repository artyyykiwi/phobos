"""Answers people within Discord's time limits.

Commands, buttons and forms get a `Context`, and only call `respond`.
"""

from phobos.interactions.answers import AnswerCalls
from phobos.interactions.answers import AnswerKind
from phobos.interactions.answers import FormPayload
from phobos.interactions.contexts import Context
from phobos.interactions.contexts import InteractionContext
from phobos.interactions.sent import Answer
from phobos.interactions.supervising import ErrorHandler
from phobos.interactions.supervising import Supervisor
from phobos.interactions.supervising import perform

__all__ = [
    "Answer",
    "AnswerCalls",
    "AnswerKind",
    "Context",
    "ErrorHandler",
    "FormPayload",
    "InteractionContext",
    "Supervisor",
    "perform",
]
