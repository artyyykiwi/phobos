"""How Discord's JSON becomes typed objects, and how it goes back."""

from typing import Any, Self

import msgspec

from phobos import errors


class Model(msgspec.Struct, frozen=True, kw_only=True):
    """The base of everything that travels as JSON.

    Nobody can change one. `msgspec.structs.replace` makes a new one.
    A field without a word about None is None when Discord did not send
    it.
    """


class Custom:
    """The base of a type that reads and writes its own JSON form.

    msgspec knows structs, text and numbers. Everything else comes here.
    This is not an abstract class, because a struct cannot extend one.
    """

    __slots__ = ()

    @classmethod
    def from_json(cls, value: object) -> Self:
        """Builds the object from plain data.

        Raises:
            ValueError: The value does not fit. Never put the value into
                the text, because it may be private.
        """
        raise NotImplementedError

    def to_json(self) -> object:
        """Returns plain data that JSON can hold."""
        raise NotImplementedError


def decode[T](raw: bytes | msgspec.Raw, kind: type[T]) -> T:
    """Reads JSON into one type.

    Args:
        raw: The JSON.
        kind: What to make of it, such as `Message`.

    Raises:
        errors.DecodeError: The JSON does not fit. The text names the
            field and never shows its value.
    """
    try:
        # Not strict, because Discord writes many numbers as text.
        return msgspec.json.decode(
            raw, type=kind, dec_hook=_read_custom, strict=False
        )
    except (msgspec.MsgspecError, RecursionError) as error:
        reason = str(error)
    # Some tools print the variables of a function that failed, and the
    # JSON may hold a token.
    del raw
    raise errors.DecodeError(
        f"This is not a valid {_write_kind(kind)}: {reason}"
    )


def encode(value: object) -> bytes:
    """Writes JSON. IDs become text, and secrets are revealed."""
    return msgspec.json.encode(value, enc_hook=_write_custom)


def convert[T](value: object, kind: type[T]) -> T:
    """Turns plain data, such as a `dict`, into one type.

    Raises:
        msgspec.ValidationError: The data does not fit. In
            `Custom.from_json`, make it a `ValueError`. Then msgspec
            adds the outer fields to its text.
    """
    return msgspec.convert(
        value, type=kind, dec_hook=_read_custom, strict=False
    )


def _write_kind(kind: object) -> str:
    """Names a type for people. `User | None` has no name of its own."""
    return kind.__name__ if isinstance(kind, type) else str(kind)


def _read_custom(kind: type, value: Any) -> Any:  # noqa: ANN401
    """Reads a type that msgspec does not know."""
    if issubclass(kind, Custom):
        return kind.from_json(value)
    raise NotImplementedError(
        f"{kind.__name__} has no JSON form. Let it extend models.Custom."
    )


def _write_custom(value: object) -> object:
    """Writes a type that msgspec does not know."""
    if isinstance(value, Custom):
        return value.to_json()
    raise NotImplementedError(
        f"{type(value).__name__} has no JSON form. "
        "Let it extend models.Custom."
    )
