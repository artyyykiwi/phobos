"""Says what to write in the place of what Phobos would not read."""

from collections.abc import Mapping
from typing import Any, Final

from phobos import models
from phobos import options as options_lib
from phobos.signatures import plain

_BETWEEN: Final = "min_value=..., max_value=..."
_LIMITS: Final[Mapping[models.OptionType, str]] = {
    models.OptionType.STRING: "min_length=..., max_length=...",
    models.OptionType.INTEGER: _BETWEEN,
    models.OptionType.NUMBER: _BETWEEN,
    models.OptionType.CHANNEL: "channel_types=[...]",
    models.OptionType.ATTACHMENT: "file_types=[...]",
}
_LONGEST_LIMIT: Final = 40


def explain_place(
    name: str, option: options_lib.Option[Any], *, is_default: bool
) -> str:
    """Says where an option belongs.

    Args:
        name: What the parameter is called.
        option: What somebody wrote behind it.
        is_default: Whether it stands behind the `=`. Otherwise, it is
            the whole type.
    """
    problem = f"is no type for {name!r}."
    if is_default:
        problem = f"belongs into the type of {name!r}, and not behind the =."
    kind = plain.write_type(plain.find_type(option))
    written = plain.write_option(option)
    advice = f"Write {name}: Annotated[{kind}, {written}]."
    if not plain.list_settings(option):
        text = written.partition("(")[2].removesuffix(")")
        advice += (
            f" If you only want a description, Annotated[{kind}, {text}] is "
            "enough."
        )
    return f"{written.partition('(')[0]}(...) {problem} {advice}"


def explain_limit(
    name: str,
    limit: object,
    option: options_lib.Option[Any],
    *,
    base: object,
    is_plain: bool,
) -> str:
    """Says how to write a limit so that Phobos reads it.

    Args:
        name: What the parameter is called.
        limit: What somebody wrote into `Annotated`.
        option: The option of the parameter, with its description.
        base: The type of the parameter.
        is_plain: Whether the type alone has made the option.
    """
    shown = repr(limit)
    if len(shown) > _LONGEST_LIMIT:
        shown = f"{shown[:_LONGEST_LIMIT]}..."
    setting = _find_setting(limit, option)
    if not setting:
        advice = "Remove it, and look at the value in the command."
    elif is_plain:
        kind = plain.write_type(base)
        written = plain.write_option(option, setting)
        advice = f"Write {name}: Annotated[{kind}, {written}]."
    else:
        maker = plain.name_maker(option)
        advice = f"Write {setting} into the brackets of {maker}."
    return (
        f"Phobos does not read {shown} in the type of {name!r}, so it would "
        f"limit nothing. {advice}"
    )


def _find_setting(limit: object, option: options_lib.Option[Any]) -> str:
    """Writes the setting that does what somebody wants, if any does."""
    if getattr(limit, "pattern", None) is not None:
        return ""  # Discord does not know this one.
    is_list = isinstance(limit, (list, tuple, set, frozenset, dict))
    if is_list and isinstance(option, options_lib.ChoiceOption):
        return "choices=[...]"
    if isinstance(option, options_lib.DurationOption):
        return _BETWEEN
    setting = _LIMITS.get(option.kind, "")
    if (
        setting == _BETWEEN
        and isinstance(limit, range)
        and limit
        and limit.step == 1
    ):
        return f"min_value={limit[0]}, max_value={limit[-1]}"
    return setting
