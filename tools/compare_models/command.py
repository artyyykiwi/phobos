"""The command line."""

import argparse
from collections.abc import Sequence
import pathlib

from compare_models import comparison
from compare_models import description
from compare_models import documentation
from compare_models import objects

_OBJECTS = pathlib.Path(__file__).resolve().parents[1] / "discord_objects.toml"


def main(arguments: Sequence[str] | None = None) -> int:
    """Runs the comparison and prints the report.

    Args:
        arguments: The words after the name of the script.

    Returns:
        0 when nothing is wrong, and 1 when something is.
    """
    options = _parser().parse_args(arguments)
    only = [name for name in options.only.split(",") if name]
    try:
        discord = documentation.read(options.docs).join(
            description.read(options.api)
        )
        report = comparison.compare(
            discord, objects.read(options.objects), only
        )
    except (OSError, ValueError) as error:
        print(error)
        return 1
    for line in report.lines():
        print(line)
    return 0 if report.is_fine else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="compare_models",
        description="Compares phobos.models with what Discord says.",
    )
    parser.add_argument(
        "--docs",
        type=pathlib.Path,
        required=True,
        help="a clone of github.com/discord/discord-api-docs",
    )
    parser.add_argument(
        "--api",
        type=pathlib.Path,
        required=True,
        help="a clone of github.com/discord/discord-api-spec",
    )
    parser.add_argument(
        "--only",
        default="",
        metavar="CLASSES",
        help="look at these classes, such as Sticker,Emoji, and at "
        "nothing else",
    )
    parser.add_argument(
        "--objects",
        type=pathlib.Path,
        default=_OBJECTS,
        help="the file that says which class stands for which object",
    )
    return parser
