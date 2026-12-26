"""Opens a function and looks at its parameters."""

from collections.abc import Callable, Coroutine
import functools
import inspect
import sys
import types
import typing
from typing import Any, Final

from phobos import errors
from phobos.signatures import hints

if sys.version_info >= (3, 14):
    import annotationlib

type Function = Callable[..., Coroutine[Any, Any, object]]
"""Any `async def`, also as a bound method."""

_BY_NAME: Final = (
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
    inspect.Parameter.KEYWORD_ONLY,
)
_BY_POSITION: Final = (
    inspect.Parameter.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
)


class OpenFunction:
    """One function, and what Python knows about it."""

    def __init__(self, function: Function) -> None:
        """Opens the function.

        Raises:
            errors.SignatureError: It is not an `async def`.
        """
        self._plain = _unwrap(function)
        # Python writes `test_it.<locals>.Greeter.greet` here.
        self.name = self._plain.__qualname__.rpartition("<locals>.")[2]
        if not inspect.iscoroutinefunction(function):
            raise self.error("write it with async def, so it can wait.")
        parameters = _signature(function).parameters.values()
        # Nobody else has to fill what a partial fills already.
        filled = (
            function.keywords
            if isinstance(function, functools.partial)
            else {}
        )
        self.parameters = [
            each for each in parameters if each.name not in filled
        ]

    @property
    def docstring(self) -> str | None:
        """The text under the first line of the function."""
        return inspect.getdoc(self._plain)

    @property
    def all_names(self) -> list[str]:
        """Every parameter, also `self` and those that are filled."""
        return list(_signature(self._plain).parameters)

    def error(self, text: str) -> errors.SignatureError:
        """Builds an error that names this function."""
        return errors.SignatureError(f"{self.name}: {text}")

    def split(
        self, given: int
    ) -> tuple[list[inspect.Parameter], list[inspect.Parameter]]:
        """Separates the first parameters from the others.

        Args:
            given: How many values the caller passes by position.

        Raises:
            errors.SignatureError: The function takes fewer, or it is a
                method without its object.
        """
        if self.parameters and self.parameters[0].name == "self":
            raise self.error(
                "it is a method, and there is no object to call it on. "
                "Write it outside the class. For events, you can also mark "
                "it with listeners.listen."
            )
        kinds = [parameter.kind for parameter in self.parameters]
        places = sum(kind in _BY_POSITION for kind in kinds)
        if places < given and inspect.Parameter.VAR_POSITIONAL not in kinds:
            missing = "a first parameter"
            if given > 1:
                missing = f"{given} parameters"
            raise self.error(f"it needs {missing} for what Phobos passes in.")
        return self.parameters[:given], self.parameters[given:]

    def read_hint(
        self, parameter: inspect.Parameter, *, may_be_hidden: bool = False
    ) -> hints.Hint | None:
        """Reads the annotation of a parameter, if it has one.

        Args:
            parameter: One of `parameters`.
            may_be_hidden: Whether a name that does not exist counts as
                no annotation.

        Raises:
            errors.SignatureError: A name in it does not exist.
        """
        if parameter.annotation is inspect.Parameter.empty:
            return None

        def holder() -> None:
            """Carries one annotation, so an error belongs to it."""

        holder.__annotations__ = {parameter.name: parameter.annotation}
        # The `E` of `def greet[E](event: E)` is no global name.
        variables = {
            each.__name__: each for each in self._plain.__type_params__
        }
        try:
            known = typing.get_type_hints(
                holder,
                self._plain.__globals__,
                variables,
                include_extras=True,
            )
            return hints.take_apart(known[parameter.name])
        except NameError as error:
            if may_be_hidden:
                return None
            raise self.error(
                f"Python does not know {error.name!r} in the type of "
                f"{parameter.name!r}. Import or define it at the top of the "
                "file, not under TYPE_CHECKING."
            ) from None
        except Exception as error:  # An annotation can be any code.
            raise self.error(
                f"the type of {parameter.name!r} cannot be read. {error}."
            ) from error

    def read_classes(self, parameter: inspect.Parameter) -> tuple[type, ...]:
        """Returns the classes that a parameter takes.

        Raises:
            errors.SignatureError: Its type is no class.
        """
        hint = self.read_hint(parameter)
        if hint is None:
            return (object,)
        try:
            return hints.list_classes(hint.base)
        except (ValueError, NameError) as error:
            raise self.error(
                f"{parameter.name!r} has a wrong type, because {error}."
            ) from None

    def read_shared(
        self, parameter: inspect.Parameter, hint: hints.Hint
    ) -> type:
        """Returns the type that a parameter wants from `Values`.

        Raises:
            errors.SignatureError: Phobos could not fill it in.
        """
        name = parameter.name
        self.check_kind(parameter)
        if hint.may_be_none or not hints.is_class(hint.base):
            raise self.error(
                f"{name!r} must be shared.Shared[...] around one class, "
                "without None."
            )
        if parameter.default is not inspect.Parameter.empty:
            raise self.error(
                f"{name!r} cannot have a default, because Phobos always "
                "fills it in. Remove it."
            )
        return hint.base

    def check_kind(self, parameter: inspect.Parameter) -> None:
        """Refuses a parameter that cannot be passed by its name."""
        if parameter.kind not in _BY_NAME:
            raise self.error(
                f"{parameter.name!r} must be an ordinary parameter. "
                "Remove the * before it or the / after it."
            )


def is_required(parameter: inspect.Parameter) -> bool:
    """Whether a call without this parameter fails."""
    return parameter.default is inspect.Parameter.empty and (
        parameter.kind in (*_BY_NAME, *_BY_POSITION)
    )


def _unwrap(function: Function) -> types.FunctionType:
    """Finds the function inside methods, partials and decorators."""
    inside: object = inspect.unwrap(function)
    if isinstance(inside, functools.partial):
        return _unwrap(inside.func)
    if isinstance(inside, types.MethodType):
        return _unwrap(inside.__func__)
    if isinstance(inside, types.FunctionType):
        return inside
    raise errors.SignatureError(
        f"{function!r} is not a function. Write it with async def."
    )


def _signature(function: Callable[..., object]) -> inspect.Signature:
    """Reads the parameters without a look at the annotations."""
    if sys.version_info >= (3, 14):
        # Unknown names must wait, so the error can name the parameter.
        return inspect.signature(
            function, annotation_format=annotationlib.Format.FORWARDREF
        )
    return inspect.signature(function)
