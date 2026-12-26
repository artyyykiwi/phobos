# What sound is for a computer

On this page you make a sound out of nothing but numbers, and you hear it. Then you find out how it gets small enough for a call. You need Python for this, but no bot and no Discord.

## What is a sound?

Pluck a rubber band. It swings back and forth, and it pushes the air back and forth with it. The air pushes the next bit of air, and so on, until it moves a thin skin in your ear. That is a sound.

Fast swings make a high tone, and slow ones make a low tone. Wide swings are loud, and small ones are quiet.

This tone swings 440 times a second. It is called A, and an orchestra tunes its instruments to it before a concert. "Swings a second" has a short name, hertz, or Hz. So this is a tone of 440 Hz:

<audio controls preload="none" aria-label="A clean, even tone of 440 Hz" src="../../assets/sounds/tone.mp3"></audio>

This tone is the song of the whole course. At the end, your own program plays it to other people in a call.

## How does air become numbers?

A microphone has a thin skin too. The air moves it, and the microphone turns the movement into electricity. The computer measures it again and again, 48,000 times a second. Each time, it writes down one number: how far the skin is from its resting place. In one direction the numbers are above zero, in the other direction they are below.

Time goes from left to right in this drawing. The curve is the air, and the points are what the computer measures:

<figure class="diagram">
--8<-- "docs/assets/diagrams/sound-wave.svg"
</figure>

In the drawing, one swing has only 12 points, so that you can see them. The point at the right end is already the first one of the next swing. In truth, one swing of our tone gets 109 points: 48,000 measurements for 440 swings.

That is all. For a computer, a sound is a long list of numbers. A loudspeaker goes the other way: it takes the numbers one by one and moves its skin to each place.

## Where do the programs go?

Into one folder. You make it now, and use it for the whole course:

=== "uv"

    ```bash
    uv init --bare voice-course
    cd voice-course
    ```

    If you do not have uv yet, [your first bot](../../tutorial/first-bot.md#1-install-uv) shows how to get it.

=== "pip"

    ```bash
    mkdir voice-course
    cd voice-course
    ```

Above each program stands its name, such as `tone.py`. Save it under this name in the folder. A few short ones have no name. Save those as `try.py`.

With uv, `uv run tone.py` starts the program `tone.py`. Without uv, it is `python tone.py`, or `python3 tone.py` on some computers.

## Can you make a sound without a microphone?

Yes. Nobody checks where the numbers come from. The curve in the drawing is called a sine, and Python can calculate it. Save this as `tone.py` and run it:

```python title="tone.py"
"""Writes a tone into the sound file tone.wav."""

import math
import struct
import wave

RATE = 48_000  # So many measurements make one second.


def make_tone(
    hertz: float,
    seconds: float,
    *,
    rate: int = RATE,
) -> list[int]:
    """Measures a tone, as a microphone would do it."""
    numbers = []
    for index in range(int(seconds * rate)):
        moment = index / rate
        height = math.sin(2 * math.pi * hertz * moment)
        numbers.append(round(4000 * height))
    return numbers


def write(
    name: str, numbers: list[int], *, rate: int = RATE, ears: int = 1
) -> None:
    """Writes measurements into a sound file."""
    with wave.open(name, "wb") as file:
        file.setnchannels(ears)
        file.setsampwidth(2)  # Each number takes 2 bytes.
        file.setframerate(rate)
        file.writeframes(struct.pack(f"<{len(numbers)}h", *numbers))


if __name__ == "__main__":
    write("tone.wav", make_tone(440, 2))
```

There is a new file beside it, `tone.wav`. Open it with a double click, and you hear the tone from above.

- `make_tone` asks for each measurement: how far has the swing come at this moment? `hertz * moment` is how many swings are over. `math.sin` counts one whole swing as 2 × pi, so the program multiplies by that. It gives back a height between -1 and 1. You can copy this line without thinking about it.
- `4000 *` makes it loud enough to hear. The biggest number that fits into 2 bytes is 32,767, so 4,000 is gentle. Keep it low while you wear headphones.
- `write` puts the numbers into a WAV file. That is the simplest kind of sound file: a short head that says how to read it, and then the plain numbers.
- `struct.pack` turns the list into bytes, 2 for each number. `h` is its letter for a number of this size.

Do you want to see the numbers? This program shows the first eight:

```python title="first_eight.py"
"""Shows how our tone begins."""

import tone

print(tone.make_tone(440, 1)[:8])
```

```text
[0, 230, 460, 688, 913, 1136, 1355, 1569]
```

## Why 48,000 measurements, and not fewer?

Try it with half of them:

```python title="half.py"
"""Measures the same tone only half as often."""

import tone

numbers = tone.make_tone(440, 2, rate=24_000)
tone.write("half.wav", numbers, rate=24_000)
```

`half.wav` has 96,044 bytes, and `tone.wav` has 192,044. But the two sound the same. For this tone, half of the work was enough.

It goes wrong with high tones. This one has 7,560 Hz, a thin whistle:

<audio controls preload="none" aria-label="A thin, high whistle of 7,560 Hz" src="../../assets/sounds/high.mp3"></audio>

This program measures it only 8,000 times a second, and our low tone too:

```python title="whistle.py"
"""Measures a whistle and our tone, but not often enough."""

import tone

print(tone.make_tone(7_560, 1, rate=8_000)[:6])
print(tone.make_tone(440, 1, rate=8_000)[:6])
```

```text
[0, -1355, -2550, -3443, -3929, -3951]
[0, 1355, 2550, 3443, 3929, 3951]
```

These are the same numbers, only with another sign. That is no accident, because 7,560 is 8,000 minus 440. The sign says in which direction a swing starts, and an ear does not hear that. So if you write the whistle into a file with this rate, a player plays the tone of 440 Hz. The whistle is lost, and a tone that was never there is in its place.

The next drawing shows why. Between two measurements, the fast tone makes almost one whole swing, and the computer does not see that:

<figure class="diagram">
--8<-- "docs/assets/diagrams/sound-too-fast.svg"
</figure>

The rule is short: measure more than twice for each swing. People can hear tones up to about 20,000 Hz, so a good sound needs more than 40,000 measurements a second. Discord wants 48,000.

??? question "What do you hear if you write `half.wav` and forget `rate=24_000` in the line with `tone.write`?"

    The file then says "48,000 measurements a second", but it has only 48,000 for the two seconds. So the player is done after one second, and everything swings twice as fast. You hear a tone of 880 Hz. The numbers alone are not enough: somebody has to say how fast to read them.

## How do numbers become a melody?

One list after the other. A tone from `math.sin` sounds like a machine, so this program uses a trick that sounds like a string of a guitar:

```python title="melody.py"
"""Plays a small melody on a string that does not exist."""

import random

import tone

SONG = [440, 659, 587, 392, 523, 494, 440]


def pluck(hertz: float, seconds: float) -> list[int]:
    """Makes the sound of a string that somebody plucks."""
    count = round(tone.RATE / hertz)
    string = [random.uniform(-4000, 4000) for _ in range(count)]
    numbers = []
    for index in range(int(seconds * tone.RATE)):
        place = index % count
        numbers.append(round(string[place]))
        neighbor = string[(place + 1) % count]
        string[place] = (string[place] + neighbor) / 2
    return numbers


if __name__ == "__main__":
    melody = []
    for hertz in SONG:
        melody += pluck(hertz, 0.4)
    tone.write("melody.wav", melody)
```

<audio controls preload="none" aria-label="A small melody of seven notes that sounds like a guitar" src="../../assets/sounds/melody.mp3"></audio>

The string is a short list of random numbers. For 440 Hz it has 109 of them, because 109 measurements are one swing. The program reads the list round and round. After each number, it replaces it with the middle between it and its neighbor. So the list gets smoother with each round, and the note gets softer and quieter, as on a real string. The trick is known as Karplus-Strong.

Now write your own melody: change the numbers in `SONG`.

??? question "Which numbers are the other notes?"

    From one key of a piano to the next, black keys included, a tone gets about 6 % faster. After 12 keys it is exactly twice as fast. So `440 * 2 ** (keys / 12)` is the tone that lies `keys` keys to the right of the A. With 3 you get 523, and with -2 you get 392. Both are in the melody above.

## How do you hear left and right?

With two lists, one for each ear. In the file they are mixed: left, right, left, right.

```python title="ears.py"
"""Plays a tone in the left ear, and then in the right one."""

import tone

sound = tone.make_tone(440, 1)
silence = [0] * len(sound)
left = sound + silence
right = silence + sound

both = []
for one, other in zip(left, right, strict=True):
    both += [one, other]
tone.write("ears.wav", both, ears=2)
```

With headphones, the tone jumps from the left ear to the right one:

<audio controls preload="none" aria-label="The tone of 440 Hz, one second in the left ear and one second in the right ear" src="../../assets/sounds/ears.mp3"></audio>

Discord always wants sound for two ears. When you have only one list, as in `tone.wav`, both ears get the same.

## How big is one second?

48,000 measurements, for two ears, with 2 bytes each:

```python
print(48_000 * 2 * 2)
```

```text
192000
```

That is 192,000 bytes a second, and 691 million bytes in an hour. Everybody in the call would have to receive this from each person who speaks. It has to get smaller.

## How does a sound get small?

With Opus. Opus is a codec: a program that turns sound into few bytes, and later turns the bytes into sound again. Discord uses it for every call.

Opus does not work on the whole song but on short pieces. A **piece** lasts 20 milliseconds, so 50 of them make a second. Opus itself calls it a frame. In this course, it is always a piece.

For our tone, the plain list says 960 times where the air is. One could also say: "a tone of 440 Hz, this loud, for 20 ms". That is the first idea of Opus: it describes the sound and does not list the numbers. A voice or a guitar is a mix of many tones, so there is more to describe.

The second idea is to leave things out. A quiet tone beside a loud one is hard to hear. So Opus describes it roughly, or not at all. The program that uses Opus says how many bytes it may take. With fewer bytes, it has to be rougher.

This number is called the bit rate, and people count it in bits. A byte has 8 bits. Phobos takes 96 kbit/s. That is 96,000 bits a second, or 12,000 bytes, or 240 bytes for each piece:

<figure class="diagram">
--8<-- "docs/assets/diagrams/sound-sizes.svg"
</figure>

This is the melody with 96 kbit/s. It has a sixteenth of the bytes, and it is hard to hear a difference:

<audio controls preload="none" aria-label="The melody with 96 kbit/s, almost the same as before" src="../../assets/sounds/melody-96.mp3"></audio>

And this is the melody with 12 kbit/s. You still know it, but it is dull and rough. The highest tones are gone, and noise has taken the place of many others:

<audio controls preload="none" aria-label="The melody with 12 kbit/s, dull and rough" src="../../assets/sounds/melody-12.mp3"></audio>

What Opus has left out does not come back. After Opus, the numbers are other numbers. They only sound the same.

## How many bytes has a piece of your own sound?

Now you need Phobos, with its two extras for sound:

=== "uv"

    ```bash
    uv add "phobos-discord[voice,audio] @ https://github.com/artyyykiwi/phobos/archive/refs/heads/main.zip"
    ```

=== "pip"

    ```bash
    pip install "phobos-discord[voice,audio] @ https://github.com/artyyykiwi/phobos/archive/refs/heads/main.zip"
    ```

[`audio.open_file`][phobos.audio.open_file] reads a sound file and gives you its pieces, one after another. It makes two ears and 48,000 measurements out of whatever is in the file. This program looks at how long each piece is:

```python title="pieces.py"
"""Shows how many bytes Opus needs for each piece of a sound."""

import asyncio

import tone
from phobos import audio


async def main() -> None:
    """Reads a file and counts."""
    tone.write("tone.wav", tone.make_tone(440, 2))
    sizes = [len(piece) async for piece in audio.open_file("tone.wav")]
    print("Pieces:", len(sizes))
    print("Bytes of the first ten:", sizes[:10])
    print("Bytes of all together:", sum(sizes))


asyncio.run(main())
```

```text
Pieces: 101
Bytes of the first ten: [453, 319, 311, 286, 298, 310, 306, 296, 293, 304]
Bytes of all together: 30556
```

Two seconds are 100 pieces. There is one more, because Opus itself needs a few milliseconds before the sound begins, and so the end moves into the next piece.

Did you expect 240 bytes? This is only what Opus aims for. It takes more for a sound in which you would hear every mistake, and a clean tone is such a sound. In a test, plain noise got only 160 bytes for a piece, because a mistake in it is hard to hear. Our tone does not need 300 bytes either. When Opus had to aim for 12 kbit/s, it described the tone with 32, only less exactly.

Opus also takes more when something new begins. Put `melody.wav` into this program, and print all the sizes. Each note has 20 pieces, and you can see where it begins:

```text
... 286, 284, 288, 283, 480, 343, 365, 365 ...
```

The piece with 480 bytes is the moment when the string is plucked. Your numbers will be a little different, because the string starts with random ones.

A piece of silence is the smallest one. It has 3 bytes.

??? question "How many pieces and how many bytes has a song of three minutes, with 96 kbit/s?"

    180 seconds with 50 pieces each are 9,000 pieces. With 240 bytes for each piece, that is about 2.2 million bytes. As plain numbers, the song would have 34.6 million.

## Why 20 milliseconds?

Opus can make pieces of 2.5, 5, 10, 20, 40 and 60 milliseconds. In a call, both short and long pieces have a price.

**Short pieces need more wrapping.** Each piece travels alone, and it needs an address, numbers and locks around it. The next pages explain them. Together they are about 70 bytes, and 28 of these are the address. With 50 pieces a second, this makes 3,500 bytes a second. With pieces of 2.5 milliseconds, it would be 28,000, more than twice as much as the sound itself.

**Long pieces make people wait.** Nobody can send a piece before it is complete. With 60 milliseconds, everybody would hear you at least 60 milliseconds late. And when a piece gets lost on the way, more of a word is missing.

20 milliseconds are a good middle, and the inventors of Opus recommend them for most uses. That is why this number is everywhere in a call: one piece, one packet, every 20 milliseconds.

## What goes wrong

### ``error: No `pyproject.toml` found in current directory or any parent directory``

The terminal is not in your folder. Go into it with `cd voice-course`. If you have not made one yet, [do it now](#where-do-the-programs-go).

### `No module named 'phobos'`

You have not installed Phobos yet, or you have started the program with `python` and not with `uv run`. `uv add` puts Phobos only into your folder, and `uv run` finds it there.

### ``phobos.audio needs the package av. Install Phobos with its extra `audio`.``

You have Phobos without the part that reads sound files. Run the command with `[voice,audio]` from [this section](#how-many-bytes-has-a-piece-of-your-own-sound).

### `No module named 'tone'`

Most programs on this page use the functions in `tone.py`. Save all of them in the same folder.

## What you know now

- A sound is air that swings. For a computer it is a list of numbers, 48,000 for each second and each ear.
- To catch a tone, you have to measure more than twice for each swing.
- Opus describes the sound and leaves out what one hardly hears. So the 3,840 bytes of a piece become a few hundred.
- A piece lasts 20 milliseconds, and 50 pieces are a second.

Your tone is now a row of small pieces. Before Moon can send them to anybody, it has to get into a call: [Getting into a call](joining.md).
