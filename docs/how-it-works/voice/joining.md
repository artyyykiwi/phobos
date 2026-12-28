# Getting into a call

You press a voice channel, and a second later you are in the call. In that second, two programs ask each other questions. On this page you follow Moon, a bot, from "I want to join" to an open line for sound, and you read every message.

You do not have to remember the messages. Look at what each side wants to know.

## How many connections does a call need?

Three. A bot has one of them all day, and it opens the other two for the call.

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-ways.svg"
</figure>

| Connection | What travels there | How long it lives |
| --- | --- | --- |
| [The gateway](../gateway.md) | "I want to join", and what happens in your server | as long as the bot runs |
| The voice gateway | addresses, keys, who speaks | one call |
| The sound line | sound | one call |

The gateway and the voice gateway are WebSockets. A WebSocket is a line that stays open, and both sides can send messages on it at any time. The sound line works in another way. It sends small packets of bytes, one by one, by the rules of UDP.

The voice gateway and the sound line both lead to the voice server. That is Discord's computer for this call, and it passes the sound of one person on to all others. Do not mix it up with a server on Discord, where people meet. Discord's code calls that one a guild, and so do the messages below.

Why not do all of this over the gateway? It leads to another computer, and that one has nothing to do with sound. And why two lines to the voice server? Messages and keys must arrive, even if they are late. Sound must be on time, even if a little of it gets lost. No line is good at both, and [the next page](packets.md) shows why.

## How does Moon ask for a place?

Over the gateway, with one message:

```json
{
  "op": 4,
  "d": {
    "guild_id": "111",
    "channel_id": "222",
    "self_mute": false,
    "self_deaf": false
  }
}
```

Every message on this page looks like this. `op` is a number that says what kind of message it is, and `d` holds the content. The IDs on this page are short, so that you can read them. Real ones have 17 digits or more.

| Field | What it says |
| --- | --- |
| `guild_id` | the server |
| `channel_id` | the voice channel. With `null`, Moon leaves the call |
| `self_mute` | Moon shows that it does not speak |
| `self_deaf` | Moon shows that it does not listen |

## Why does the ticket come in two halves?

Discord does not answer with "Yes, come in". It sends two events, and they come in any order. This is one of them:

```json
{
  "op": 0,
  "t": "VOICE_STATE_UPDATE",
  "d": {
    "guild_id": "111",
    "channel_id": "222",
    "user_id": "333",
    "session_id": "half-one"
  }
}
```

In an event, `op` is 0, and `t` says what has happened. This one says: the user 333 is now in the channel 222. The real event has some more fields. Moon gets one like it whenever somebody enters or leaves a call in the server. When `user_id` is Moon's own ID, Moon keeps the `session_id`. That is the ID of this stay in the call.

The other event is about Moon only:

```json
{
  "op": 0,
  "t": "VOICE_SERVER_UPDATE",
  "d": {
    "guild_id": "111",
    "token": "half-two",
    "endpoint": "voice-1234.discord.media:443"
  }
}
```

| Field | What it says |
| --- | --- |
| `token` | a password for this one call. It is not the token of your bot |
| `endpoint` | the address of the voice server. With `null`, Discord is still looking for one, and another event follows |

The voice server wants to see both. The `session_id` says who comes, and the `token` proves that Discord has allowed it. So the two events are the two halves of one ticket, and Moon has to wait until it has both.

Why does Discord not put everything into one event? It does not say so, but look at who gets them. The first one is news for everybody, and every bot in the server can get it. So no password may stand in it. The password comes alone, and only to Moon.

In Phobos, [`voice.Handshake`][phobos.voice.Handshake] puts the halves together. You give it every event, and it tells you when the ticket is complete. You can try it without Discord. The program needs [Phobos with its extra `voice`](sound.md#how-many-bytes-has-a-piece-of-your-own-sound):

```python title="ticket.py"
"""Shows when a ticket for a call is complete."""

from phobos import events
from phobos import models
from phobos import voice

place = events.VoiceStateUpdate(
    guild_id=models.Snowflake(111),
    channel_id=models.Snowflake(222),
    user_id=models.Snowflake(333),
    session_id="half-one",
)
server = events.VoiceServerUpdate(
    guild_id=models.Snowflake(111),
    token=models.Secret("half-two"),
    endpoint="voice-1234.discord.media:443",
)

handshake = voice.Handshake(user_id=333, guild_id=111)
for half in (place, server):
    print(handshake.feed(half))
```

```text
None
VoiceSession(guild_id=111, channel_id=222, user_id=333, session_id='half-one', token=Secret('***'), endpoint='voice-1234.discord.media:443')
```

`None` means that a half is still missing. After the second one, the ticket is there. Phobos hides the token when you print it.

Now write `(server, place)` in the line with `for`. The other half comes first, and the result is the same.

??? question "Somebody drags Moon into another channel. Can Moon keep its ticket?"

    No. A ticket is good for one channel. Discord sends two new events, and Moon starts again with the new ticket, even if the address in it is the same as before.

## What does the voice server ask?

Moon opens a WebSocket to the address in the ticket. The address has no beginning, so Moon puts `wss://` in front. The second `s` stands for secure: this line is encrypted, like a web page with `https://`.

Now Moon shows its ticket. Discord calls this message Identify:

```json
{
  "op": 0,
  "d": {
    "server_id": "111",
    "user_id": "333",
    "session_id": "half-one",
    "token": "half-two",
    "max_dave_protocol_version": 1
  }
}
```

The first four fields are the ticket. Here `server_id` means the same as `guild_id`. The last field is about a lock that keeps even Discord out of the sound. It says which version of it Moon knows. This is the second lock, and you meet it on [its own page](locks.md).

The numbers in `op` have another meaning here than on the gateway. `0` was an event there, and here it is Identify.

The voice server says hello at the same time:

```json
{
  "op": 8,
  "d": {
    "heartbeat_interval": 41250,
    "v": 8
  }
}
```

`v` is the version of the voice gateway. `heartbeat_interval` is a time in milliseconds. This often, here every 41.25 seconds, Moon has to say "I am still here". That message is a heartbeat:

```json
{
  "op": 3,
  "d": {
    "t": 1000,
    "seq_ack": 4
  }
}
```

This `t` has nothing to do with the `t` of an event. It can be any number, and the voice server sends it back. So Moon knows that the line still works in both directions. `seq_ack` is the number of the newest message that Moon has got. Many messages from the voice server have such a number, in a field called `seq`. Before the first one, Moon sends `-1`.

If the ticket is good, the voice server answers with Ready:

```json
{
  "op": 2,
  "d": {
    "ssrc": 100,
    "ip": "198.51.100.20",
    "port": 50004,
    "modes": [
      "aead_aes256_gcm_rtpsize",
      "aead_xchacha20_poly1305_rtpsize"
    ]
  }
}
```

| Field | What it says |
| --- | --- |
| `ssrc` | Moon's number in this call. It will stand in every packet of sound |
| `ip`, `port` | where the sound line ends |
| `modes` | the ways to lock the sound line. Moon chooses one |

An IP address leads to a computer. A computer runs many programs, so a port says which of them a packet is for.

Moon can open the sound line now. It knows where to send sound. But the voice server does not know yet where to send the sound of the others.

## What is my address?

Why does Moon not just look up its own address and tell the voice server? Because Moon sees only its address at home, and nobody outside can use that one.

At home, many devices share one way into the internet, and a router stands at the door. When a packet leaves, the router takes off the address of the device and writes its own on it, with a port that it chooses. It remembers whose port that is, so it can bring the answers to the right device.

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-router.svg"
</figure>

So the address that counts is written on the packet after it has left Moon's computer. Moon can never see it. Somebody outside can.

This program plays all three parts on your computer. The router in it is only a few lines long, and it does what a real one does:

```python title="address.py"
"""Shows why Moon has to ask somebody outside for its own address."""

import socket


def open_socket() -> socket.socket:
    """Opens a socket for UDP, on a free port of this computer."""
    opened = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    opened.bind(("127.0.0.1", 0))  # 0 means: any port that is free.
    opened.settimeout(5)
    return opened


moon = open_socket()
router = open_socket()
voice_server = open_socket()

# Moon asks. The router passes the question on, from its own port.
moon.sendto(b"What is my address?", router.getsockname())
question, home = router.recvfrom(100)
router.sendto(question, voice_server.getsockname())

# The voice server answers with the address that it sees.
question, seen = voice_server.recvfrom(100)
voice_server.sendto(f"port {seen[1]}".encode(), seen)

# The router remembers who has asked, and brings the answer home.
answer, _ = router.recvfrom(100)
router.sendto(answer, home)

print("Moon knows only: port", moon.getsockname()[1])
print("The voice server sees:", moon.recv(100).decode())

for each in (moon, router, voice_server):
    each.close()
```

```text
Moon knows only: port 45171
The voice server sees: port 36620
```

A socket is the end of a line inside of a program. The ports are different each time, because your computer picks free ones. But the two lines never show the same port.

This model has one limit. All three sockets are on one computer, so they share the address `127.0.0.1`, and only the port changes. At home, the router changes both.

### The real question

The real question is a packet of 74 bytes, and most of them are empty. `struct` writes it, as it has written the numbers of [your first tone](sound.md#can-you-make-a-sound-without-a-microphone):

```python
import struct

question = struct.pack(">HHI64sH", 1, 70, 100, b"", 0)
print(len(question))
print(question[:12].hex(" "))
```

```text
74
00 01 00 46 00 00 00 64 00 00 00 00
```

### How do you read these bytes?

`hex` writes each byte with two signs, and they count in sixteens and not in tens. After 9 come the letters `a` to `f`, and they mean 10 to 15. So `46` is 4 × 16 + 6, and that is 70. `64` is 6 × 16 + 4, and that is 100. The biggest byte is `ff`, and that is 255.

The text `">HHI64sH"` tells `struct` how to write the five values. `H` is a number of 2 bytes, `I` is one of 4 bytes, and `64s` is room for 64 bytes of text. The `>` puts the big part of a number first, as on paper.

| In hex | Number | What it says |
| --- | --- | --- |
| `00 01` | 1 | this is a question. The answer has a 2 here |
| `00 46` | 70 | so many bytes follow |
| `00 00 00 64` | 100 | Moon's number in the call |
| `00 00 ...` | none | 64 empty bytes, room for the address |
| `00 00` | 0 | room for the port |

The voice server sends 74 bytes back, with the address and the port filled in.

A packet on the sound line can get lost, and nobody tells Moon. So Phobos asks again after a second, up to ten times.

??? question "Moon runs on a rented computer without a router in front of it. Does it still have to ask?"

    In that case Moon's own address would be right. But Moon cannot know whether there is a router on the way, so Phobos always asks. It costs one packet.

## Where does the key come from?

Now Moon tells the voice server its address, and which of the `modes` it takes. This message is called Select Protocol:

```json
{
  "op": 1,
  "d": {
    "protocol": "udp",
    "data": {
      "address": "203.0.113.5",
      "port": 61000,
      "mode": "aead_aes256_gcm_rtpsize"
    }
  }
}
```

The names of the modes look wild, but they are only two well-known ways to encrypt: AES and XChaCha20. Discord always offers the second one, and it prefers the first one when both sides can do it.

The voice server answers with Session Description, and it holds the key:

```json
{
  "op": 4,
  "d": {
    "mode": "aead_aes256_gcm_rtpsize",
    "secret_key": [243, 16, 240, 41],
    "dave_protocol_version": 1
  }
}
```

| Field | What it says |
| --- | --- |
| `mode` | the way to lock, once more |
| `secret_key` | the key of the first lock. It has 32 numbers, and you see only four of them here |
| `dave_protocol_version` | the version of the second lock in this call. With `0`, there is none, and Phobos stays silent |

From here on, every packet of sound on this line is locked with this key. This is the first lock.

??? question "The key itself travels over the internet. Who can read it on the way?"

    Nobody on the way, because the voice gateway is encrypted too, like a web page with `https://`. But the voice server has made the key, so it can open this lock. That is why there is a second lock, which the voice server cannot open.

## Is Moon in the call now?

Almost. People see Moon in the channel, and the line is open and locked. This is the whole way once more, from top to bottom. The frames say which of the three connections is used:

<figure class="diagram">
--8<-- "docs/assets/diagrams/voice-getting-in.svg"
</figure>

Three things are missing before Ada hears a song: packets that leave at the right moment, a second lock, and the message "I speak now". The next two pages are about them.

## Where does Phobos do this?

| What | Where |
| --- | --- |
| Ask for a place | [`gateway.GatewayClient.update_voice_state`][phobos.gateway.GatewayClient.update_voice_state] |
| Put the halves together | [`voice.Handshake`][phobos.voice.Handshake] gives you a [`voice.VoiceSession`][phobos.voice.VoiceSession]. That is the ticket |
| Everything from Identify to the key | [`voice.VoiceClient`][phobos.voice.VoiceClient] |
| All of it, and leaving at the end | [`voice.join`][phobos.voice.join], and in a whole bot [`app.join_call`][phobos.bot.Bot.join_call] |

In your own program, you write only the last one. It joins, waits for the keys, plays a file and leaves:

```python
async def play(guild_id: int, channel_id: int) -> None:
    async with app.join_call(guild_id, channel_id) as call:
        await call.play(audio.open_file("song.mp3"))
```

[Voice](../../guides/voice.md#without-a-bot) shows a program without a bot.

## What goes wrong

### `Discord did not let the bot into the channel 222 within 10 seconds, and it never says why.`

The ticket never came. Discord does not send an error for this, so Phobos stops waiting after 10 seconds.

- May the bot see the channel and connect to it?
- Is the channel full? Then Discord does not answer at all. Only a bot with the permission **Move Members** gets in.

If you put the ticket together yourself, with a `Handshake`, nobody stops for you. Put `asyncio.timeout` around the wait. And look at the intent `GUILD_VOICE_STATES`: without it, the first half of the ticket does not come.

### `Discord closed it with code 4006. The session is no longer valid.`

The ticket was used before, or it is too old. Never keep one for later. Join again, and you get a new one.

### `Discord did not answer over UDP. A firewall may block it.`

The voice gateway works, but nobody has answered the question for the address, ten times in ten seconds. Some networks, such as those in schools and offices, let web pages through and no UDP. Try another network, or allow UDP to the outside in your firewall.

### `Joining took longer than 20.0 seconds.`

The voice server took the connection, and then it did not say what Moon needs. Ask for a place again.

## What you know now

- A call has three connections: the gateway, the voice gateway and the sound line.
- The ticket has two halves, comes in two events, and works once.
- Only somebody outside can see Moon's real address, so Moon asks the voice server.
- The voice server makes the key of the first lock, and sends it over the voice gateway.

The line is open, and [the next page](packets.md) sends a song over it, one small packet every 20 milliseconds.
