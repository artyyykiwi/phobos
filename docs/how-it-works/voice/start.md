# Voice from zero

A bot joins a call, and a second later people hear a song. This course shows what happens in between. It starts with nothing, and at the end you have written a small program that joins a call and plays a tone. Phobos has a finished part for that, `phobos.voice`, but you build your own.

## The short version

This is the whole way, from the moment when the bot joins until people hear the song:

1. **Ask.** Somebody wants music in a call. The bot asks Discord for a place in it.
2. **Get a ticket.** Discord sends the bot a password for this one call, and the address of a voice server. That is the computer that passes on all sound of the call.
3. **Go in.** The bot shows its ticket to the voice server. It gets a number, so that everybody knows which sound is from the bot, and a key that locks the line between the two.
4. **Share a secret.** The bot and the apps of the people agree on more keys, and these are secret from Discord. So only the people in the call can listen.
5. **Send.** The bot cuts the song into pieces of 20 milliseconds, makes each piece small, and locks it twice. Every 20 milliseconds, one piece leaves.
6. **Hear.** The voice server passes each piece on to the others in the call. Their apps open the locks and play one piece after another, and that is the song.

If you stop reading here, you have understood voice. Do you only want your bot to play a song? Then the guide about [voice](../../guides/voice.md) is enough. The rest of the course opens each step and looks inside.

## Why is a call not like a message?

A message is like registered mail. The sender wants to know that it has arrived. If no answer comes, the sender sends it again. It may be late, but it has to arrive, and nothing in it may be missing.

A call is like a live radio show. You drive through a tunnel, and you miss a word. Nobody stops the show to repeat it for you. It goes on, and you understand the sentence anyway.

So Discord uses two kinds of connections. One is careful and may be late, and it carries messages, tickets and keys. The other one is quick and may lose something, and it carries the sound.

The comparison ends at the walls of the studio. A radio show is for everybody who turns on a radio. In a call, the voice server sends a copy to each listener, and every copy is locked.

## Where are you on the way?

Each page explains one part. Read the drawing from top to bottom. The name of the page stands below each step:

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-map.svg"
</figure>

| Page | At the end, you have |
| --- | --- |
| [What sound is for a computer](sound.md) | made a tone and a melody out of numbers |
| [Getting into a call](joining.md) | read every message between the bot and Discord |
| [Packets that keep the beat](packets.md) | lost packets on purpose, and written a loop that keeps the beat |
| [Two locks](locks.md) | locked a sound, and seen what happens when somebody changes one byte |
| [Hearing the others](listening.md) | a bot that saves your voice in a sound file, if you ask it to |
| [Build a voice client yourself](build-one.md) | a program of your own that plays a tone in a call |

On all pages, the bot is called Moon, and its number in the call is 100. Two people are in the call with it, Ada and Ben. The song is always the same tone:

<audio controls preload="none" aria-label="A clean, even tone of 440 Hz" src="../../assets/sounds/tone.mp3"></audio>

## What do you need?

- **Python 3.12 or newer.** For most pages, it is enough to know what a function, a list and a loop are. The last page is harder, because it uses classes and `async with`. You can run its programs and understand the way without knowing every word in them.
- **Phobos, for some of the programs.** [The next page](sound.md#how-many-bytes-has-a-piece-of-your-own-sound) shows how to install it as soon as you need it.
- **A bot and its token, only for the last two pages.** You have both when you have made [your first bot](../../tutorial/first-bot.md). All other programs run on your computer alone, without Discord.
- **Curiosity.** You do not have to know anything about networks, secret codes or mathematics. When a line calculates something difficult, you can copy it.

Headphones are nice to have, but every page also works without sound.

--8<-- "state.md"

## Which words will you meet?

Each word is explained when you need it. Come back to this table when you have forgotten one:

| Word | What it is |
| --- | --- |
| [Measurement](sound.md#how-does-air-become-numbers) | One number that says where the air is. 48,000 of them make a second |
| [Hertz, Hz](sound.md#what-is-a-sound) | Swings a second. More of them make a higher tone |
| [Opus](sound.md#how-does-a-sound-get-small) | The program that makes sound small, and turns it back into sound |
| [Piece](sound.md#how-does-a-sound-get-small) | 20 milliseconds of sound. Opus calls it a frame |
| [Gateway](joining.md#how-many-connections-does-a-call-need) | The line to Discord that is open as long as the bot runs |
| [Voice server](joining.md#how-many-connections-does-a-call-need) | The computer that passes on the sound of a call |
| [Voice gateway](joining.md#how-many-connections-does-a-call-need) | The careful line to the voice server, for messages and keys |
| [Sound line](joining.md#how-many-connections-does-a-call-need) | The quick line to the voice server, only for sound |
| [Ticket](joining.md#why-does-the-ticket-come-in-two-halves) | What lets the bot into one call. It works once |
| [Packet](packets.md#what-happens-when-a-packet-gets-lost) | What travels: one piece with its header and its locks |
| [Header](packets.md#how-does-adas-app-know-what-is-missing) | 12 bytes in front of a piece. They say which packet it is, and whose |
| [Beat](packets.md#why-does-moon-need-a-clock) | One packet every 20 milliseconds, not faster and not slower |
| [Hex](joining.md#how-do-you-read-these-bytes) | A way to write bytes with two signs each. `64` is 100 |
| [First lock](locks.md#who-can-open-the-first-lock) | Closes the line between the bot and the voice server |
| [Second lock](locks.md#who-can-open-the-first-lock) | Closes the sound for everybody who is not in the call, also for Discord |
| [Seal](locks.md#what-if-somebody-changes-a-byte) | A few bytes that show whether somebody has changed a packet |
| [Counter](locks.md#why-must-no-two-packets-be-locked-in-the-same-way) | A number that makes every packet different, even with the same sound in it |
| [Padlock](locks.md#how-can-two-people-share-a-key-when-somebody-listens) | Everybody can close it, and only one person can open it |

??? question "The voice server passes on all the sound. Can it listen?"

    No. It has a key for the line to the bot, so it can open the first lock. Below that is the second one, and only the people in the call have the keys for it. But the voice server does know who is in the call, and who speaks when.

??? question "Why does the bot not send the whole song at once, as a file?"

    You can do that in a message, and then everybody plays the file alone, whenever they like. In a call, everybody hears the same thing at the same moment. So the sound has to leave as fast as people hear it. That is also why somebody can stop it in the middle.

## What you know now

- A bot needs a ticket to get into a call, and it gets a number and keys there.
- Sound travels in pieces of 20 milliseconds, one after another.
- A lost piece stays lost, because in a call it is better to go on than to wait.
- Two locks close each piece. Discord can open only the first one.

Before anything can travel, there has to be a sound. So the course starts with a question: [What is sound for a computer?](sound.md)
