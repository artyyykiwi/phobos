"""Reads what a plain function asks for.

This is the only part that looks at annotations. Python loses them in
many ways, so every problem here is an error that names the function,
the parameter and the fix.
"""

from phobos.signatures.calling import SharedFunction
from phobos.signatures.classes import find_lost_options
from phobos.signatures.classes import is_read
from phobos.signatures.functions import Function
from phobos.signatures.reading import CommandSignature
from phobos.signatures.reading import HandlerSignature
from phobos.signatures.reading import Parameter
from phobos.signatures.reading import Signature
from phobos.signatures.reading import read
from phobos.signatures.reading import read_handler
from phobos.signatures.reading import read_parameters
from phobos.signatures.reading import takes_text_first

__all__ = [
    "CommandSignature",
    "Function",
    "HandlerSignature",
    "Parameter",
    "SharedFunction",
    "Signature",
    "find_lost_options",
    "is_read",
    "read",
    "read_handler",
    "read_parameters",
    "takes_text_first",
]
