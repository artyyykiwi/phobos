# Two locks

Moon's packets travel through many computers, and each of them could read along. On this page you lock a sound, try to break in, and find out why one lock is not enough. Then you see how the people in a call agree on a secret, although Discord carries every message between them.

The programs need the package `nacl`. You have it when you have [Phobos with its extra `voice`](sound.md#how-many-bytes-has-a-piece-of-your-own-sound). None of them needs Discord.

## How do you lock a sound?

With a key. For a computer, a key is a row of random bytes, and here it has 32 of them. Whoever has the key can lock and open. Everybody else sees only noise:

```python
from nacl import secret
from nacl import utils

key = utils.random(32)
box = secret.Aead(key)

locked = box.encrypt(b"the sound of Moon")
print(locked.hex(" "))
print(box.decrypt(locked))
```

The first line that it prints is long, and it is different each time. This is how it begins, [in hex](joining.md#how-do-you-read-these-bytes). The second line is the open text again:

```text
c3 09 6d d3 25 80 39 9d 4c 69 be e0 e6 71 cb 04 31 9e a7 17 89 ...
b'the sound of Moon'
```

A real piece of sound is a row of bytes too. A text is only easier to read here.

People call this encryption. To encrypt means to lock, and to decrypt means to open. The way to do it is not secret at all: it has the name XChaCha20-Poly1305, and everybody can read how it works. Only the key is secret.

Could somebody try all keys? There are so many that their number has 78 digits. All computers of the world together would not get far.

This is our tone, after somebody has locked its numbers. A player has read the locked bytes as if they were sound. It is turned down a lot, because it would be very loud:

<audio controls preload="none" aria-label="Quiet, even noise. Nothing of the tone is left" src="../../assets/sounds/locked.mp3"></audio>

## What if somebody changes a byte?

Then the lock does not open any more. Try it:

```python title="seal.py"
"""Changes one byte of a locked piece, and tries to open it."""

from nacl import exceptions
from nacl import secret
from nacl import utils

box = secret.Aead(utils.random(32))
locked = box.encrypt(b"the sound of Moon")

changed = bytearray(locked)
changed[30] = (changed[30] + 1) % 256

try:
    print(box.decrypt(bytes(changed)))
except exceptions.CryptoError as error:
    print("It stays closed:", error)
```

```text
It stays closed: Decryption failed.
```

When you lock something, 16 more bytes are made out of the key and everything that you lock. They are the **seal**, like wax on a letter. The one who opens it calculates the seal again. If a single byte is different, the two seals do not match, and nothing is opened. And nobody can make a new seal without the key.

A seal can also protect something that everybody may read. That is what Moon needs for [the header](packets.md#how-does-adas-app-know-what-is-missing). The voice server has to read it before it opens anything. So the header is not locked, but the seal covers it:

```python
from nacl import secret
from nacl import utils

box = secret.Aead(utils.random(32))
header = bytes.fromhex("80 78 00 01 00 00 03 c0 00 00 00 64")
sealed = box.encrypt(b"the sound of Moon", header)
print(box.decrypt(sealed, header))
```

```text
b'the sound of Moon'
```

Give another header to `decrypt`, and it fails like the program before it.

## Why must no two packets be locked in the same way?

Because somebody could compare them. One key locks thousands of packets. This program takes two that are locked in exactly the same way, and reads one of them without the key:

```python title="counter.py"
"""Locks two texts in the same way, and reads one without the key."""

from nacl import secret
from nacl import utils

box = secret.Aead(utils.random(32))
counter = bytes(24)  # The same one for both. Never do this.

known = b"Hello from Moon"
hidden = b"Meet me at nine"
one = box.encrypt(known, b"", counter).ciphertext
two = box.encrypt(hidden, b"", counter).ciphertext

# From here on, nobody uses the key.
guess = [one[n] ^ two[n] ^ known[n] for n in range(len(known))]
print(bytes(guess))
```

```text
b'Meet me at nine'
```

The sign `^` compares two numbers bit by bit. You do not have to understand the trick. What counts is this: whoever knows one of the texts gets the other one as a present. And in a call, everybody knows some of the pieces, for example silence.

The cure is simple. Each packet gets a number of its own, and this number changes the way in which it is locked. This is the **counter**. It is not secret, and it travels with the packet. It only must never be the same twice with the same key. If you change it for `two`, the program above prints nothing but nonsense.

`nacl` calls the counter a nonce. In the first two programs, it has chosen a random one by itself. Moon just counts: 0, 1, 2, 3.

Why does Moon not take the number in [the header](packets.md#how-does-adas-app-know-what-is-missing)? That one has only 2 bytes, so it starts again after 22 minutes. Then a new packet would be locked like an old one. So the counter is a number of its own, and it has 4 bytes.

??? question "Moon's counter has 4 bytes. When are all numbers used up?"

    4 bytes have room for 4,294,967,296 numbers, and Moon uses 50 in a second. That lasts for 2.7 years in one call. A new call has a new key, so there Moon can start at 0 again.

## Who can open the first lock?

Moon has [got a key from the voice server](joining.md#where-does-the-key-come-from). Both of them know it, and nobody else. With this key, Moon closes the first lock around every packet. So nobody on the way can listen: not somebody in the same Wi-Fi, and not the company that brings the internet to your house.

But the voice server can open it. It even has to, because Ada's line has another key. So it opens each packet and closes it again for each listener. If this were the only lock, the sound would lie open on a computer of Discord for a moment.

That is why there is a second one. Read the drawing from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/locks-way.svg"
</figure>

Moon closes the second lock first, so it lies inside. The voice server opens the outer one and finds a closed one below. It can pass the piece on, but it cannot listen. This has a name: end-to-end encryption. One end is Moon, the other end is Ada, and only the ends can open it.

??? question "Would the second lock alone be enough?"

    The sound would stay secret. But everybody in the call has the keys of the second lock, because everybody has to hear everybody. So Ben could lock a sound and say that it is from Moon. The first lock stops that: the voice server sees over which line a packet has come, and only Moon has the key of Moon's line.

## How can two people share a key when somebody listens?

Now the hard part. Ada and Moon need a key that Discord does not know. But they can only talk through Discord. If Moon simply sent the key, Discord could keep a copy.

The answer is a padlock. Everybody can press an open padlock shut, but only the one with the key can open it. So Ada sends Moon an open padlock and keeps its key at home. Moon puts a secret into a parcel, closes it with Ada's padlock, and sends it back. Discord carries both, the padlock and the parcel, and can do nothing with them.

```python title="padlock.py"
"""Moon sends a secret to Ada, and Discord carries it."""

from nacl import public
from nacl import utils

key = public.PrivateKey.generate()  # It never leaves Ada's computer.
padlock = key.public_key  # Everybody may see this one.

shared = utils.random(32)  # Moon makes a secret, and locks it up.
parcel = public.SealedBox(padlock).encrypt(shared)

opened = public.SealedBox(key).decrypt(parcel)
print("Ada has the same secret:", opened == shared)
```

```text
Ada has the same secret: True
```

`padlock` and `parcel` have travelled through Discord. `key` has not, and without it nobody opens the parcel. Not even Moon can, after it has closed it.

Here the comparison ends: this padlock is only a number. Somebody could keep a copy, and use it again later. That is why an app on Discord uses each padlock for one group only, and makes a new one for the next.

??? question "What if Discord keeps Ada's padlock, and gives Moon one of its own?"

    Then Moon would lock the secret for Discord, and Discord could read it, lock it again with Ada's real padlock, and pass it on. The padlock alone does not show whose it is. So the people need a way to check that. It comes [further down](#how-do-you-know-that-nobody-stands-in-between).

## How does a whole group agree?

In the same way, but with rules for who does what. Let us start with two: Moon is alone in the call, and Ada joins. Time goes from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/locks-group.svg"
</figure>

1. Ada's app sends an open padlock.
2. The voice server passes it on to Moon and says: let Ada in.
3. Moon makes a new secret. It locks it with Ada's padlock, and sends it.
4. The voice server passes the parcel on, and Ada opens it. Now both have the same secret.

Moon has sent a padlock too, when it came in. So Ada's app does the same for Moon, at the same time. The voice server takes the secret that arrives first, and forgets the other one. It can open neither of them.

### What if Ben joins too?

Now Moon and Ada are a group, and they share a secret. Ben sends his padlock, and both hear: let Ben in. Each of them makes the next secret, and again the first one wins. Let us say that it is Moon's.

- **Ben** gets a parcel, as Ada did before. Only he can open it.
- **Ada** is in the group already, so she knows the old secret. She gets a short message from Moon. Out of the old secret and this message, she works out the new one.

Discord sees the message too. But it does not know the old secret, so it cannot work out the new one.

### Who may say "let Ben in"?

Only the voice server, and the apps check that. The seal from above does not help here: whoever can check it has the key, and so can make one too. There is another kind that everybody can check, but only one can make. It is called a signature. The voice server puts one on every "let somebody in" and every "somebody is out".

### What are the real names?

If you read the documentation of Discord, you find other names:

| On this page | Real name |
| --- | --- |
| an open padlock | key package |
| "let Ada in" | proposal |
| the message that leads to the next secret | commit |
| the parcel for somebody new | welcome |
| the time in which one secret counts | epoch |

These rules are called MLS. They are a public standard, made for groups that write messages. What Discord has added for sound and video has the name DAVE.

### Why does each person need a key of their own?

With one key for all, Moon and Ada would both lock a packet with the counter 0, and you have seen what that leads to. So everybody calculates one key for each person out of the secret. The real calculation is longer, but the idea fits into three lines:

```python
import hashlib

shared = bytes(32)  # A real one is random.
for name in ("Moon", "Ada", "Ben"):
    print(name, hashlib.sha256(shared + name.encode()).hexdigest()[:16])
```

```text
Moon 49c0f04986d1bb96
Ada c05b26c01798380e
Ben 52bb95fd51496181
```

`sha256` makes a number out of any bytes. The same bytes always give the same number, but nobody can go back from the number to the bytes. So all three get the same keys on their own computers, and nobody has to send one. And a key does not give away the secret.

## What does a whole packet look like now?

Like this. The parts of the second lock are smaller than those of the first one, but you know them all: a seal and a counter. The size and the mark at the end tell Ada's app that there is a second lock at all, and where it ends:

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-packet.svg"
</figure>

The second lock always uses AES, and only 8 bytes for its seal. Its counter is written as short as possible: numbers up to 127 need 1 byte, then it is 2 bytes, and later 3. Every byte counts here, because it travels 50 times a second.

## What happens when somebody comes or goes?

The group makes a new secret, each time.

- **Ben joins.** You have just seen it. He gets the new secret, and not the old one. So he cannot open what was said before he came, even if he has kept all the packets.
- **Ada leaves.** She still knows the old secret, so this time it is not enough. The next secret needs a new part. Moon or Ben makes one up, and locks it with the padlocks of those who stay. Nobody locks it for Ada, so she cannot open what comes later.

For a moment, packets with old and new keys are on the way at the same time. So each app keeps the old keys for up to ten seconds. And nobody uses the new ones too early. Each app says "I am ready" when it has them. When all are ready, or some time has passed, the voice server says "now". This can be in the middle of a word, and nobody hears it.

## Why is Moon silent when it is alone?

Because a secret needs two people. The first one is made when somebody joins Moon. When everybody else has left, the group is over, and its secret does not count any more.

Without a secret, there is no key for the second lock. Moon could close only the first one. But who would open that? Only Discord, because nobody else is there. So Phobos sends nothing. The song waits, and it goes on when somebody joins.

One more case has no second lock: Stage channels, where a few people speak to many. Discord does not encrypt them from end to end. All other calls are, since March 2026.

## How do you know that nobody stands in between?

You compare a number. Every app in the call calculates it out of the secret of the group, and it has 30 digits. In Discord's app it is called **Voice Privacy Code**. You find it in the details of the call, and [Discord describes the way](https://support.discord.com/hc/en-us/articles/25968222946071).

Read yours to a friend. If Discord had given out a wrong padlock, there would be two groups with two secrets, and your numbers would be different. If they are the same, you two are in one group, and nobody stands between you.

This says nothing about the others in the call. The voice server says who they are, and it could call a stranger "Ben". So there is a second code, with 45 digits, for you and one other person. If Ben sees the same one as you, the Ben in your call is really him.

Do not compare over a chat on Discord, because Discord could change the message. And not in this call either: whoever stands in between would pass on your voice too. Meet, or use another app. When somebody joins or leaves, there is a new secret, and so new 30 digits.

In Phobos, [`call.privacy_code`][phobos.voice.VoiceClient.privacy_code] is the code with 30 digits. Phobos does not show the one with 45. On [the last page of this course](build-one.md#6-how-does-moon-get-into-the-group), your own program prints the one with 30 digits too.

## What can Discord still see?

Two locks hide what you say. They do not hide that you say it. Discord still knows:

- who is in the call, and how long
- who speaks when
- how big each piece is
- from which address it comes
- the silent pieces at the end of a sound. They have only the first lock, because everybody knows these 3 bytes anyway

It cannot hear what anybody says, or the song that Moon plays. But if you have asked for the song with a command, Discord has read its name there. Commands and messages in a chat have no second lock.

And there is something that no lock can do. Whoever is in the call has the keys. This person can record everything, or put a phone beside the loudspeaker. A lock keeps strangers out. It does not choose your friends.

## What goes wrong

### `nacl.exceptions.CryptoError: Decryption failed.`

The key, the counter, the header or one byte of the locked text is not the one from before. The error does not say which one, and it cannot know it. Print the length of each on both sides first. Often one side has cut off a byte too many.

### `ModuleNotFoundError: No module named 'nacl'`

The package has the name `pynacl`, and it comes with the extra `voice` of Phobos. The command is on [the page about sound](sound.md#how-many-bytes-has-a-piece-of-your-own-sound).

### Moon is in the call, and nobody hears it

There is no error for this. Is Moon alone? Then it waits for somebody. Is it a Stage channel? Then there may be no second lock. Phobos stays silent, and its log says `This call has no end-to-end encryption`.

## What you know now

- A key locks a sound, a seal shows whether somebody has changed it, and a counter makes every packet different.
- The first lock closes the line to the voice server. The second one closes the sound for everybody who is not in the call, also for Discord.
- With an open padlock, two people can share a secret while somebody listens.
- The secret of the group changes when somebody comes or goes. Alone, there is no secret, and Moon is silent.
- Discord still sees who speaks when. And people can always record.

Moon can speak now, and only the right people hear it. On the next page it learns to listen: [Hearing the others](listening.md).
