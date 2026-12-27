"""Writes a tone into a file, and decodes what comes out of it."""

import pathlib
import wave

import av
import numpy


def write_sound(
    path: pathlib.Path,
    *,
    seconds: float = 1.0,
    rate: int = 44_100,
    channels: int = 1,
    height: int = 10_000,
) -> pathlib.Path:
    """Writes a tone of 440 Hz. It is the same in all channels."""
    times = numpy.arange(int(seconds * rate)) / rate
    tone = numpy.sin(2 * numpy.pi * 440 * times) * height
    with wave.open(str(path), "wb") as file:
        file.setnchannels(channels)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(tone.astype("<i2").repeat(channels).tobytes())
    return path


def loudness(samples: numpy.ndarray) -> float:
    """Returns the root mean square, which is how loud a sound is."""
    return float(numpy.sqrt(numpy.square(samples.astype(float)).mean()))


def hear(frames: list[bytes]) -> list[numpy.ndarray]:
    """Decodes every frame, one array of samples for each."""
    decoder = av.CodecContext.create("libopus", "r")
    decoder.sample_rate = 48_000
    decoder.layout = "stereo"
    return [
        sound.to_ndarray().reshape(-1, 2)
        for frame in frames
        for sound in decoder.decode(av.Packet(frame))
    ]
