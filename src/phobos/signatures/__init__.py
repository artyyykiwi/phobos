"""Reads what a plain function asks for.

This is the only part that looks at annotations. Python loses them in
many ways, so every problem here is an error that names the function,
the parameter and the fix.
"""

from phobos.signatures.calling import SharedFunction
from phobos.signatures.functions import Function
from phobos.signatures.reading import CommandSignature
from phobos.signatures.reading import HandlerSignature
from phobos.signatures.reading import Signature
from phobos.signatures.reading import read
from phobos.signatures.reading import read_handler

__all__ = [
    "CommandSignature",
    "Function",
    "HandlerSignature",
    "SharedFunction",
    "Signature",
    "read",
    "read_handler",
]
