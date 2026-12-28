# Packets that keep the beat

The line is open, and Moon has a song. The song is cut into [pieces of 20 milliseconds](sound.md). Now each piece goes into a packet of its own, and 50 packets leave every second. On this page you see why some of them get lost, why nobody sends them again, and why it matters so much when each one leaves.

You can run all programs on this page without Phobos and without Discord. You only need Python.

## What happens when a packet gets lost?

On its way through the internet, a packet passes many computers. When one of them has too much to do, it throws packets away. This is normal, and there are two ways to live with it. Each one is a set of rules for programs that talk to each other:

- **TCP** promises that everything arrives, and in the right order. A lost packet is sent again, and all packets behind it have to wait. Most web pages use it, and so do the gateway and the voice gateway.
- **UDP** promises nothing. Each packet travels alone. When it is lost, it is lost, and the others go on.

This program shows both. Moon and Ada are two sockets on your computer. Every 20 milliseconds, Moon sends a packet, and every tenth one gets lost on purpose.

The packets really travel by UDP. For TCP, the program only calculates when Ada could use each packet. Moon first has to notice a loss, and then it sends the packet again. Here that takes 80 milliseconds, and this number is invented. A test with real TCP comes below.

```python title="two_ways.py"
"""Moon sends 25 packets to Ada, and every tenth one gets lost."""

import socket
import time

AGAIN = 80  # Milliseconds until a lost packet has come again.

moon = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
ada = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
ada.bind(("127.0.0.1", 0))  # 0 means: any port that is free.
ada.settimeout(5)

start = time.perf_counter()
in_order = 0.0  # When TCP would hand out the newest packet.

print("packet     UDP     TCP")
for number in range(1, 26):
    time.sleep(0.02)
    if number % 10 == 0:
        # This one gets lost. TCP notices it, and sends it again.
        in_order = (time.perf_counter() - start) * 1000 + AGAIN
        print(f"{number:6}    lost{in_order:5.0f} ms")
        continue
    moon.sendto(bytes([number]), ada.getsockname())
    ada.recv(100)
    now = (time.perf_counter() - start) * 1000
    in_order = max(in_order, now)
    print(f"{number:6}{now:5.0f} ms{in_order:5.0f} ms")

moon.close()
ada.close()
```

This is what it prints around the first loss:

```text
packet     UDP     TCP
     8  161 ms  161 ms
     9  181 ms  181 ms
    10    lost  281 ms
    11  221 ms  281 ms
    12  241 ms  281 ms
    13  262 ms  281 ms
    14  282 ms  282 ms
    15  302 ms  302 ms
```

Your times are a little different, and they change with each run. Two things stay the same. In the column for UDP, only number 10 is missing. In the column for TCP nothing is missing, but the packets 10 to 14 come at almost the same moment.

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-wait.svg"
</figure>

Real TCP is not kinder. In another test, 500 pieces went over a line that loses one packet out of ten. That is a bad line. A packet needs 20 milliseconds on it, and up to 35 counted as on time:

| | UDP | TCP |
| --- | --- | --- |
| Pieces that arrived | 444 | 500 |
| Pieces that arrived on time | 444 | 252 |
| The slowest piece | 0.02 seconds | 0.8 seconds |

In two more runs, about half of the pieces were late again, and the slowest ones needed more than a second.

For a message, TCP is right. Nobody minds half a second, but a missing word is bad. For a song it is the other way round. A hole of 20 milliseconds is easy to hide, and a song that stops again and again is not. So the sound line uses UDP.

??? question "Ada gets packet 19, and then nothing more. Did packet 20 get lost?"

    She cannot know it. Maybe it got lost, or maybe Moon has stopped. She would know only when packet 21 arrives. Remember this, because it makes the end of a song difficult. You will see how Moon solves it.

## How does Ada's app know what is missing?

Every packet starts with 12 bytes that say what is in it. They are called the header:

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-header.svg"
</figure>

This form of a header has the name RTP. It is older than Discord, and many programs for calls use it. In Python, `struct` writes it in one line. This makes the headers of the first four packets of a song:

```python
import struct

for count in range(4):
    header = struct.pack(">BBHII", 0x80, 0x78, count, count * 960, 100)
    print(header.hex(" "))
```

```text
80 78 00 00 00 00 00 00 00 00 00 64
80 78 00 01 00 00 03 c0 00 00 00 64
80 78 00 02 00 00 07 80 00 00 00 64
80 78 00 03 00 00 0b 40 00 00 00 64
```

You know the letters and the hex numbers from [the question for the address](joining.md#how-do-you-read-these-bytes). Only `B` is new: a number of 1 byte.

How is `03 c0` the number 960? `c0` is 12 × 16, and that is 192. One byte ends at 255, so the byte to its left counts in steps of 256. That makes 3 × 256 + 192, and this is 960.

The other direction works too:

```python
import struct

header = bytes.fromhex("80 78 00 02 00 00 07 80 00 00 00 64")
version, kind, number, moment, who = struct.unpack(">BBHII", header)
print(number, moment, who)  # 2 1920 100
```

| Bytes | Name | What it says |
| --- | --- | --- |
| 1 | version | the bits of `80` say: version 2 of RTP, and nothing special follows |
| 1 | kind | `78` means that the sound is Opus. Discord chose this number |
| 2 | number | the number of the packet. It grows by 1 |
| 4 | moment | where in the sound this piece belongs. It grows by 960, because each piece has 960 measurements for each ear |
| 4 | who | whose sound it is. 100 is the number that Moon got when it joined |

After packet 9 comes packet 11, so Ada's app sees that 10 is missing. When 12 comes before 11, the app sees that too, and puts them in order.

Why a number and a moment, when both grow together? In the packets of Phobos they always do, because it counts only the pieces that it sends. But another program can send longer pieces, or count the time while it sends nothing. Then the number still grows by 1, and the moment grows by more. The number says what is missing, and the moment says when to play it.

Everybody on the way can read the header. The sound behind it is locked, and [the next page](locks.md) shows how.

??? question "The number has only 2 bytes, so 65,535 is the biggest one. What comes after it?"

    0 comes after it, and the count starts again. With 50 packets a second, this happens every 22 minutes. Ada's app knows this, so 0 after 65,535 is no loss for it.

## Why does Moon need a clock?

Ada's app plays one piece every 20 milliseconds, so a piece has to leave every 20 milliseconds. That sounds like a loop with `sleep(0.02)`. This program plays one second of a tone with such a loop, and then with a better one:

```python title="beat.py"
"""Plays one second of a tone, once with pauses and once by the clock."""

import math
import time

PIECES = 50  # One second of sound.


def make_piece(count: int) -> list[int]:
    """Returns the 960 numbers of one piece, a tone of 440 Hz."""
    first = count * 960
    return [
        round(4000 * math.sin(2 * math.pi * 440 * number / 48000))
        for number in range(first, first + 960)
    ]


def play_with_pauses() -> float:
    """Waits 20 milliseconds after each piece."""
    start = time.perf_counter()
    for count in range(PIECES):
        make_piece(count)
        time.sleep(0.02)
    return time.perf_counter() - start


def play_by_the_clock() -> float:
    """Waits until the next piece is due."""
    start = due = time.perf_counter()
    for count in range(PIECES):
        make_piece(count)
        due += 0.02
        time.sleep(max(0, due - time.perf_counter()))
    return time.perf_counter() - start


print(f"With pauses:  {play_with_pauses() * 1000:.1f} ms")
print(f"By the clock: {play_by_the_clock() * 1000:.1f} ms")
```

```text
With pauses:  1026.9 ms
By the clock: 1000.1 ms
```

Your numbers are a little different. On a slow computer, the first one can be much bigger. It is always more than 1,000, because making a piece takes time too, and `sleep` always wakes up a little late. The first loop adds these small delays up. After a song of three minutes, 27 milliseconds a second have become almost 5 seconds.

The second loop looks at the clock. `due` is the moment when the next piece has to leave, and it grows by exactly 20 milliseconds. When one piece is 3 milliseconds late, the pause behind it is 3 milliseconds shorter. The delays do not add up. This is the beat.

Phobos keeps the beat like the second loop, with one more rule. When a piece is more than 0.1 seconds late, it does not hurry to catch up. It goes on from there, because nobody wants to hear many pieces at once. And it writes into the log that there was a hole.

### What if Moon is too slow?

Ada's app plays 50 pieces a second, and with the first loop, Moon sends fewer than 49. So about once a second, Ada's app has nothing to play. For her, this is the same as a lost packet.

### What if Moon is too fast?

Moon could send a whole song within a second. But an app for calls keeps only a small supply of sound. It has no use for thousands of pieces at once, and the standard of Opus allows it to skip them. And if somebody types `/stop`, it is too late, because the whole song has left already.

## What does Ada's app do with a late packet?

No packet takes exactly as long as the one before it. If Ada's app played each piece at once, every small delay would be a hole. So it waits a little before it plays the first one. Then it always has some pieces on a shelf, and a late packet can still arrive before its turn.

This program calculates it for nine packets:

```python title="shelf.py"
"""Ada's app keeps a small supply, so that late packets are no problem."""

SUPPLY = 60  # So many milliseconds of sound wait on the shelf.

# How long each packet was on its way, in milliseconds.
ways = [40, 42, 40, 95, 60, 41, 130, 90, 40]

for number, way in enumerate(ways):
    came = number * 20 + way
    due = number * 20 + ways[0] + SUPPLY
    if came <= due:
        print(f"Packet {number}: {due - came} ms before its turn")
    else:
        print(f"Packet {number}: {came - due} ms too late")
```

```text
Packet 0: 60 ms before its turn
Packet 1: 58 ms before its turn
Packet 2: 60 ms before its turn
Packet 3: 5 ms before its turn
Packet 4: 40 ms before its turn
Packet 5: 59 ms before its turn
Packet 6: 30 ms too late
Packet 7: 10 ms before its turn
Packet 8: 60 ms before its turn
```

Packet 3 was slow, but it came before its turn. Ada hears it like all the others, and notices nothing. Packet 6 was too slow. Its turn is over, so the app throws it away. It is as good as lost.

Programmers call this shelf a jitter buffer. The numbers here are invented, because Discord does not say how much sound its app keeps.

??? question "What happens with `SUPPLY = 0`, and what with `SUPPLY = 200`? Try it."

    With 0, six of the nine packets are too late. With 200, none is too late, but Ada hears everything 200 milliseconds later. In a song that is no problem. In a talk, the answers come late, and people start to speak at the same time. So a shelf must be neither too small nor too big.

## What does Ada hear in a hole?

If her app played nothing for 20 milliseconds, she would hear a crackle. Here every tenth piece of the tone is missing, five in a second:

<audio controls preload="none" aria-label="The tone of 440 Hz with a short hole five times a second, so it crackles" src="../../assets/sounds/tone-lost.mp3"></audio>

So the app fills the hole. Opus looks at the last piece, and guesses how the sound goes on. The same pieces are missing here:

<audio controls preload="none" aria-label="The same tone with a guess in each hole. It sounds almost even" src="../../assets/sounds/tone-guess.mp3"></audio>

The drawing shows one of these holes. The wave in the frame is the lost piece, from a real run of Opus:

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-gap.svg"
</figure>

A tone is easy to guess, because it stays the same. With a melody, you may hear a small mistake here and there. This is the melody with holes, and then with guesses:

<audio controls preload="none" aria-label="A small melody that crackles, because every tenth piece is missing" src="../../assets/sounds/melody-lost.mp3"></audio>

<audio controls preload="none" aria-label="The same melody with a guess in each hole. It sounds almost whole" src="../../assets/sounds/melody-guess.mp3"></audio>

When many pieces in a row are lost, Opus trusts its guess less and less, and makes it quieter. This is how loud the guess was in a test, compared with the real tone:

| Lost in a row | How loud the guess is |
| --- | --- |
| first piece | 98 % |
| second | 77 % |
| third | 61 % |
| fourth | 48 % |
| fifth | 37 % |

## Why does a song end with silence?

When Moon simply stops, no packet says that the song is over. For Ada's app it looks as if the next packets got lost, so Opus guesses on. In this sound, the tone stops after 0.6 seconds. Everything after that is a guess:

<audio controls preload="none" aria-label="A tone that stops, gets quieter, and goes on as a soft, rough hum for more than a second" src="../../assets/sounds/end-guess.mp3"></audio>

You hear how the tone gets quieter, and then a soft, rough hum that nobody has played. So Moon must say that the song is over. After the last piece, it sends five pieces of silence. Each one is only 3 bytes long, `f8 ff fe`:

<audio controls preload="none" aria-label="The same tone, and right after its end it is quiet" src="../../assets/sounds/end-silence.mp3"></audio>

In a test with Opus, one silent piece was enough to stop the guess. But it travels by UDP, so it can get lost like every other packet. Discord asks for five.

Phobos sends the five silent pieces after each sound. It also does so when you pause the sound, and when your own sound comes too slowly and there is a break.

These sounds come from Opus alone. Discord's app may hide such an end in another way, and Discord does not describe it.

## What does Moon say before the first packet?

It says "I speak now". This message is called Speaking, and it goes over the voice gateway:

```json
{
  "op": 5,
  "d": {
    "speaking": 1,
    "delay": 0,
    "ssrc": 100
  }
}
```

| Field | What it says |
| --- | --- |
| `speaking` | 1 is a normal voice. Phobos sends 0 when the sound is over |
| `delay` | always 0 for a bot |
| `ssrc` | the number that stands in Moon's packets |

Moon must send it at least once before the first sound. Without it, Discord throws Moon out of the call. The voice server also passes it on to the others, and adds Moon's ID. So Ada's app learns that the packets with the number 100 are from Moon.

## What does Moon send while it is silent?

Every 5 seconds, a packet of 8 empty bytes. Phobos does that as long as the call lasts.

Remember [the router](joining.md#what-is-my-address). It keeps a note which port belongs to Moon, and it throws the note away when no packet has passed for some time. Then it does not know any more where to bring the sound of the others. Each router has its own idea of "some time", so Phobos sends something often. While a song plays, its packets do the same job.

??? question "Moon sends heartbeats to the voice server anyway. Why are they not enough?"

    Heartbeats travel over the voice gateway, and that is another line, with another port. The router has one note for each line. A note that nobody uses gets thrown away, even if the line beside it is busy.

## Why does a call need a thread of its own?

A bot does its work in one loop of asyncio. That is not a `for`. It is the part of Python that decides which `await` goes on next, and it does one thing after another. While a command computes something, everything else waits, and the next packet of the song waits too.

A thread is a second worker inside the same program. This program plays twice while a command computes for 200 milliseconds. First both share one loop, and then the sound has a thread of its own:

```python title="busy.py"
"""Keeps the beat while another part of the program is busy."""

import asyncio
import threading
import time


async def play(moments: list[float]) -> None:
    """Notes when each of 20 packets leaves."""
    due = time.perf_counter()
    for _ in range(20):
        moments.append(time.perf_counter())
        due += 0.02
        await asyncio.sleep(max(0, due - time.perf_counter()))


async def answer_command() -> None:
    """Computes for 200 milliseconds, and never waits."""
    await asyncio.sleep(0.1)
    end = time.perf_counter() + 0.2
    while time.perf_counter() < end:
        pass


def find_longest_pause(moments: list[float]) -> str:
    """Returns the longest time between two packets."""
    pauses = [moments[n + 1] - moments[n] for n in range(19)]
    return f"{max(pauses) * 1000:.0f} ms"


async def main() -> None:
    """Plays twice, and both times a command comes."""
    moments: list[float] = []
    await asyncio.gather(play(moments), answer_command())
    print("In the same loop:", find_longest_pause(moments))

    moments = []
    loop = asyncio.new_event_loop()
    thread = threading.Thread(
        target=loop.run_until_complete, args=(play(moments),)
    )
    thread.start()
    await answer_command()
    await asyncio.to_thread(thread.join)
    loop.close()
    print("In a thread of its own:", find_longest_pause(moments))


asyncio.run(main())
```

```text
In the same loop: 200 ms
In a thread of its own: 25 ms
```

This is the longest time between two packets, and 20 would be perfect. The first number is never below 200, and that is a hole of about ten pieces. The second one changes with each run. If your computer has a lot to do, it can be bigger.

These lines make the thread:

- `asyncio.new_event_loop()` makes a second loop.
- `threading.Thread(...)` lets a second worker run that loop. Its work is `play`, and it begins with `thread.start()`.
- `asyncio.to_thread(thread.join)` waits until the thread is done, and the first loop can go on meanwhile.

So in Phobos, each call has a thread of its own. Phobos also takes about one second of sound from you ahead of time. Then your own code can be busy for a moment, and the thread still has something to send.

A thread does not help against everything. In normal Python, only one thread computes at a time, and they take turns every few milliseconds. But a single call of a function that is written in C can keep its turn until it is finished. In a test, `sorted` with a list of 1.5 million numbers stopped the beat for 0.7 seconds, also in a thread of its own. Give such work to another process, for example with `concurrent.futures.ProcessPoolExecutor`.

## What goes wrong

### The song stutters

Ask first who hears it. If your computer was too slow, the log of Phobos has a line that begins with `The sound was` and says how late it was.

- **Only one person hears it.** Then the problem is probably between Discord and this person. Your bot cannot change that.
- **Everybody hears it, and your program makes the sound itself.** Maybe it needs more than 20 milliseconds for each piece. Phobos has a supply of one second, and when it is empty, there is a break.
- **Everybody hears it when a command is used.** Look for one long call in that command, as in the last part above.
- **Everybody hears it all the time.** The computer may have too much to do, or its connection to the internet is bad.

## What you know now

- UDP loses some packets, but no packet waits for another. For sound, that is better.
- 12 bytes in front of each piece say which number it has, when to play it, and whose it is.
- A packet leaves every 20 milliseconds, by the clock and not with pauses.
- Late packets wait on a shelf, and Opus fills small holes with a guess.
- Five silent pieces say that the song is over.

Everybody on the way can see these packets. [The next page](locks.md) makes sure that nobody can listen to them.
