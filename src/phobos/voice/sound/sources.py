"""What can play, and what only looks like it."""

from collections.abc import AsyncGenerator, AsyncIterable, Buffer
from typing import Final

_MILLISECONDS: Final = 20

# What the first five bits of a frame say about its length, in
# milliseconds (RFC 6716, section 3.1).
_LENGTHS: Final = (*[10, 20, 40, 60] * 3, *[10, 20] * 2, *[2.5, 5, 10, 20] * 4)

# 20 ms are one byte about the frame, and at most 1,275 bytes of sound.
_MOST_BYTES: Final = 1_276

_ADVICE: Final = (
    'To play a file, write audio.open_file("song.mp3"). It takes an open '
    "file too, such as io.BytesIO(data)."
)


def check_source(source: object) -> None:
    """Raises if nothing can come out of this.

    Raises:
        TypeError: It is the name of a file, for example.
    """
    if not isinstance(source, AsyncIterable):
        raise TypeError(
            "Only an async generator of Opus frames can play, and this is a "
            f"{type(source).__name__}. {_ADVICE}"
        )


def check_frame(frame: object) -> None:
    """Raises if this is no Opus. Otherwise, the others hear nothing.

    It reads only what the frame says about itself. That finds raw
    samples and other lengths, but no damage.

    Raises:
        TypeError: These are no bytes.
        ValueError: It is no Opus, or it does not last 20 ms.
    """
    if not isinstance(frame, Buffer):
        raise TypeError(
            "Each piece of a sound must be the bytes of one Opus frame, and "
            f"this is a {type(frame).__name__}. {_ADVICE}"
        )
    raw = bytes(frame)
    if not raw:
        problem = "It is empty"
    elif len(raw) > _MOST_BYTES:
        problem = (
            f"It has {len(raw):,} bytes, and Opus never needs more than "
            f"{_MOST_BYTES:,}. So these may be raw samples"
        )
    elif (length := _measure(raw)) != _MILLISECONDS:
        problem = f"Read as Opus, it lasts {length:g} ms"
    else:
        return
    raise ValueError(
        "Each piece of a sound must be one Opus frame of 20 ms, but the "
        f"first one is not. {problem}. {_ADVICE}"
    )


async def close(source: AsyncIterable[bytes]) -> None:
    """Closes a generator, because it may hold an open file."""
    if isinstance(source, AsyncGenerator):
        await source.aclose()


def _measure(raw: bytes) -> float:
    """Returns how many milliseconds an Opus frame says it lasts."""
    # The last two bits say how many pieces are in it. After a 3, the
    # number stands in the next byte.
    kind = raw[0] & 0b11
    count = {0: 1, 1: 2, 2: 2}.get(kind) or int.from_bytes(raw[1:2]) & 0b111111
    return _LENGTHS[raw[0] >> 3] * count
