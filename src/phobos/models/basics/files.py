"""Files that somebody has uploaded to Discord."""

import pathlib
import secrets
from typing import Final

MOST: Final = 25 * 1024 * 1024
"""The limit for a download, as `restful.RESTClient.download` has it."""


def check_place(path: pathlib.Path) -> None:
    """Looks if a file can be saved here, before anything is loaded.

    Raises:
        ValueError: The path is a folder, or its folder does not exist.
    """
    if path.is_dir():
        raise ValueError(
            f"{path} is a folder. Write the name of the file too, such as "
            f"{path / 'picture.png'}. Do not take the name from `filename`, "
            "because a stranger chose it."
        )
    if not path.parent.is_dir():
        raise ValueError(
            f"The folder {path.parent} does not exist. Make it first, with "
            "`pathlib.Path(...).mkdir(parents=True)`."
        )


def write(path: pathlib.Path, data: bytes) -> None:
    """Writes a file that is never there by half.

    It first gets another name in the same folder. If something goes
    wrong, that one is gone, and an old file at `path` is still whole.
    """
    draft = path.with_name(f".{secrets.token_hex(8)}.part")
    try:
        draft.write_bytes(data)
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)
