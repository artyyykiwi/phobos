# IDs and permissions

Two numbers appear everywhere in Discord. An ID says which message, person or channel you mean. Permissions say what somebody may do. Both look like random digits, but both have a plan inside. On this page you take each of them apart with paper and pencil, and then with a few lines of code.

## An ID is a time and a counter

This is an ID. It is made up, so it belongs to nobody:

```text
1588346014924939267
```

Discord needs new IDs all the time, on many computers at once, and no two may be the same. If every computer had to ask one central list for the next free number, all of them would wait in a line. So each one makes its own numbers, and builds them from four parts that together never come twice. Such a number is called a snowflake. Twitter invented this form, and Discord uses it for everything.

A computer writes a number with ones and zeros, the bits. An ID has 64 of them. The strip at the top shows how long the four parts are, and below it stands what is in them:

<figure class="diagram">
--8<-- "docs/assets/diagrams/snowflake.svg"
</figure>

| Part | Bits | What it says |
| --- | --- | --- |
| Time | 42 | when the ID was made, in milliseconds since the start of 2015 |
| Worker | 5 | which worker at Discord made it, from 0 to 31 |
| Process | 5 | which process of this worker, from 0 to 31 |
| Counter | 12 | goes up by one with every ID |

Discord does not say more about the worker and the process. You will only ever need the time. Two IDs from the same process and the same millisecond differ in the counter, which has room for 4,096 numbers. And the time will not run out soon: 42 bits last until the year 2154.

### With paper and pencil

You can do this by hand. A calculator that shows all digits is faster.

**1. Cut off the last 22 bits.** The worker, the process and the counter have 5 + 5 + 12 = 22 bits. In normal digits, cutting off 22 bits means to divide by 2 × 2 × 2 ..., 22 times. That is 4,194,304. Keep the remainder, which is what is left over:

```text
1588346014924939267 / 4194304 = 378691200000
                    remainder = 139267
```

If your calculator shows a fraction, take only the whole number. Multiply it by 4,194,304 again and subtract the result from the ID. That is the remainder.

**2. Turn the time into days.** The result counts milliseconds. Divide by 1,000 to get seconds. A day has 86,400 seconds, so divide by that to get days:

```text
378691200000 / 1000  = 378691200 seconds
   378691200 / 86400 = 4383 days
```

**3. Count from 1 January 2015.** Twelve years have 12 × 365 = 4,380 days, and the leap years 2016, 2020 and 2024 bring three more. That is exactly 4,383. So this ID is from the first moment of 1 January 2027, in UTC. That is the time that computers use all over the world. In winter, clocks in London show the same.

**4. Take the remainder apart.** The counter has 12 bits, which is 4,096 numbers. The process has 5 bits, which is 32 numbers:

```text
139267 / 4096 = 34, remainder 3
    34 / 32   =  1, remainder 2
```

The first remainder is the counter: 3. The second one is the process: 2. What stays at the end is the worker: 1.

### With code

The same in Python. `divmod` divides and keeps the remainder. `assert` stops the program if the thing behind it is not true, so you can see that the numbers above are right:

```python
number = 1588346014924939267

milliseconds, others = divmod(number, 4_194_304)
others, counter = divmod(others, 4_096)
worker, process = divmod(others, 32)

assert milliseconds == 378_691_200_000
assert (worker, process, counter) == (1, 2, 3)

start = datetime.datetime(2015, 1, 1, tzinfo=datetime.UTC)
made = start + datetime.timedelta(milliseconds=milliseconds)
assert made == datetime.datetime(2027, 1, 1, tzinfo=datetime.UTC)
```

In Phobos, every ID from Discord is a [`models.Snowflake`][phobos.models.Snowflake]. It is a normal number that also knows its time:

```python
found = models.Snowflake(1588346014924939267)
new_year = datetime.datetime(2027, 1, 1, tzinfo=datetime.UTC)
assert found.created_at == new_year
```

So you never have to ask Discord when somebody made an account or a server. The ID says it:

```python
@app.command()
async def age(context: bot.Context) -> None:
    """See how old your account is."""
    made = markdown.time(context.user.created_at, "relative")
    await context.respond(f"You have made your account {made}.")
```

### Try it with your own ID

Discord can show you the ID of a person, a channel, a role or a server. On a computer, open your settings, go to **Advanced** and turn on **Developer Mode**. From then on, the menu of a right click has one more entry, which copies the ID. For a person it is **Copy User ID**. Take your own one apart, and you see when your account was made.

### A larger ID is newer

The time stands at the front. So if you sort IDs by size, you sort them by time. Discord uses that itself. When a bot reads old messages, it asks for "100 messages before this ID", and gets the next older ones.

It also works the other way round. You can make an ID for any moment, and use it as a border, although nothing has this ID:

```python
def first_id_of(moment: datetime.datetime) -> int:
    """Returns the smallest ID that this moment can have."""
    start = datetime.datetime(2015, 1, 1, tzinfo=datetime.UTC)
    passed = moment - start
    milliseconds = passed // datetime.timedelta(milliseconds=1)
    return milliseconds * 4_194_304


new_year = datetime.datetime(2027, 1, 1, tzinfo=datetime.UTC)
assert first_id_of(new_year) == 1588346014924800000
```

This finds the messages about pizza that are not older than one hour. Guild is Discord's word for a server, and you see it often in code:

```python
now = datetime.datetime.now(datetime.UTC)
hour_ago = now - datetime.timedelta(hours=1)
found = await rest.search_guild_messages(
    guild_id, content="pizza", min_id=first_id_of(hour_ago)
)
```

For this call, the bot needs the [Message Content Intent](../guides/intents.md) and the right to read old messages. Sometimes Discord has to read the server first. Then you get a [`models.SearchIndexNotReady`][phobos.models.SearchIndexNotReady] and no messages, and you try again a little later.

### When two things have the same ID

An ID is unique, but sometimes one thing takes over the ID of another one:

- The role `@everyone` has the ID of its server.
- A thread that somebody starts from a message has the ID of this message.

### Why an ID is text in JSON

In [the bytes of a call](rest.md#see-the-bytes-of-a-call), an ID stands in quotes, like a word: `"channel_id": "2"`. The reason is that some languages cannot hold such a large number. JavaScript, for example, normally keeps numbers in a form that is exact only up to 9,007,199,254,740,992. This is what happens to our ID in that form:

```python
assert int(float(1588346014924939267)) == 1588346014924939264
```

The last digit is wrong, and it would be the ID of something else. Python counts as far as you want, so an ID in Phobos is a number. Phobos writes the quotes when it sends one, and takes them off when one comes.

## Permissions are switches

Think of a row of switches on a wall. Each one stands for one right: see the channel, send messages, ban people. A permission value is the whole row at one moment, and each switch is one bit:

```python
P = permissions.Permissions

assert int(P.ADD_REACTIONS) == 64
assert int(P.VIEW_CHANNEL) == 1_024
assert int(P.SEND_MESSAGES) == 2_048
assert int(P.ATTACH_FILES) == 32_768
assert int(P.READ_MESSAGE_HISTORY) == 65_536
```

Each switch has a number that you get by doubling 1 again and again: 1, 2, 4, 8 and so on. No two sums of such numbers are the same. So from a sum you can always tell which switches are on:

```text
  1024    VIEW_CHANNEL
+ 2048    SEND_MESSAGES
------
  3072    both, and it cannot be anything else
```

Discord sends this sum as text, for the same reason as an ID: there are already more than 50 switches.

Three signs do all the work:

| Sign | What it does | Example |
| --- | --- | --- |
| `a | b` | everything that is on in one of them | add rights |
| `a & b` | only what is on in both | look if a right is there |
| `a & ~b` | what is on in the first, but not in the second | take rights away |

```python
both = P.VIEW_CHANNEL | P.SEND_MESSAGES
assert both == 3_072
assert both & P.SEND_MESSAGES
assert both & ~P.SEND_MESSAGES == P.VIEW_CHANNEL
```

`P` is only a short name for this page. [`permissions.Permissions`][phobos.permissions.Permissions] lists all of them.

## Who may do what

In a server, rights come from roles. A person can have several, and everybody has the role `@everyone`. On top of that, every channel can make exceptions for a role or for one person. Discord's word for such an exception is overwrite. It has two rows of switches: `allow` and `deny`.

What if one role allows something and another one forbids it? Then the order decides. This is Discord's order, from top to bottom:

<figure class="diagram">
--8<-- "docs/assets/diagrams/permissions.svg"
</figure>

1. Start with what `@everyone` may do in the server.
2. Add everything that the roles of the person allow. A role in the server can only give. It cannot forbid.
3. In the channel, take away what is denied for `@everyone`, then add what is allowed for `@everyone`.
4. Take the exceptions of all roles of the person together. First take away everything that one of them denies, then add everything that one of them allows.
5. Do the same with the exception for this one person.

After step 2 there is a shortcut. The owner of the server may do everything, and so does everybody with the permission `ADMINISTRATOR`. For them it ends there, and no channel can take anything away.

Two rules follow from this, and many people get them wrong:

- **Among roles, "allow" wins.** If one role denies something in a channel and another role of the same person allows it, they may do it.
- **It does not matter which role stands higher in the list.** For adding up, all roles are equal.

### An example, step by step

A server has three roles, and Ada has both Pilot and Cadet:

| Role | What it allows in the server |
| --- | --- |
| `@everyone` | see channels, send messages, read old messages |
| Pilot | attach files |
| Cadet | add reactions |

The channel `#cockpit` has four exceptions:

| For whom | Deny | Allow |
| --- | --- | --- |
| `@everyone` | see the channel, send messages | |
| Pilot | | see the channel, send messages |
| Cadet | send messages, attach files | |
| Ada | add reactions | attach files |

What may Ada do in `#cockpit`? Write down five switches: **V**iew the channel, **S**end messages, read the **H**istory, attach **F**iles, and add **R**eactions.

```text
                             V S H F R
1. @everyone, server         1 1 1 0 0
2. + Pilot and Cadet         1 1 1 1 1
3. @everyone, take away      0 0 1 1 1
   @everyone, give           0 0 1 1 1
4. both roles, take away     0 0 1 0 1
   both roles, give          1 1 1 0 1
5. Ada, take away            1 1 1 0 0
   Ada, give                 1 1 1 1 0
```

In the end Ada can see the channel, send messages, read old ones and attach files. She cannot add reactions, although her role Cadet allows it in the server.

Look at step 4. Cadet says that she may not send messages here, and Pilot says that she may. Pilot wins, because giving comes after taking away.

As a number, this is 1,024 + 2,048 + 65,536 + 32,768 = 101,376. If Ada uses a command in this channel, Discord sends `"permissions": "101376"` with it.

### The same with code

This function goes through the same steps. It works with the objects that Phobos gives you, for example from [the cache](../guides/cache.md):

```python title="adding.py"
from phobos import models
from phobos import permissions

EVERYTHING = ~permissions.Permissions(0)


def add_up(
    user_id: int,
    role_ids: tuple[int, ...],
    guild: models.Guild,
    channel: models.Channel,
) -> permissions.Permissions:
    """Returns what a person may do in a channel."""
    found = permissions.Permissions(0)
    for role in guild.roles:  # Steps 1 and 2.
        if role.id == guild.id or role.id in role_ids:
            found |= role.permissions
    is_admin = permissions.Permissions.ADMINISTRATOR in found
    if is_admin or user_id == guild.owner_id:
        return EVERYTHING
    # Steps 3, 4 and 5: everyone, then the roles, then the person.
    overwrites = channel.permission_overwrites
    for ids in ((guild.id,), role_ids, (user_id,)):
        mine = [one for one in overwrites if one.id in ids]
        for one in mine:
            found &= ~one.deny
        for one in mine:
            found |= one.allow
    return found
```

And this is the example from above. The server has the ID 1, Pilot is 11, Cadet is 12, and Ada is 21:

```python title="cockpit.py"
import adding

from phobos import models
from phobos import permissions

P = permissions.Permissions
SEE_AND_SEND = P.VIEW_CHANNEL | P.SEND_MESSAGES

everyone = models.Role(
    id=models.Snowflake(1),
    permissions=SEE_AND_SEND | P.READ_MESSAGE_HISTORY,
)
pilot = models.Role(
    id=models.Snowflake(11),
    permissions=P.ATTACH_FILES,
)
cadet = models.Role(
    id=models.Snowflake(12),
    permissions=P.ADD_REACTIONS,
)
guild = models.Guild(
    id=models.Snowflake(1),
    owner_id=models.Snowflake(20),
    roles=(everyone, pilot, cadet),
)

cockpit = models.Channel(
    id=models.Snowflake(2),
    type=models.ChannelType.GUILD_TEXT,
    permission_overwrites=(
        models.PermissionOverwrite.for_role(1, deny=SEE_AND_SEND),
        models.PermissionOverwrite.for_role(11, allow=SEE_AND_SEND),
        models.PermissionOverwrite.for_role(
            12, deny=P.SEND_MESSAGES | P.ATTACH_FILES
        ),
        models.PermissionOverwrite.for_member(
            21, deny=P.ADD_REACTIONS, allow=P.ATTACH_FILES
        ),
    ),
)

ada = adding.add_up(21, (11, 12), guild, cockpit)
print(int(ada))
print(*ada.titles(), sep=", ")

assert ada == 101_376
assert ada.allows(P.SEND_MESSAGES)
assert not ada.allows(P.ADD_REACTIONS)
```

```text
101376
View Channel, Send Messages, Attach Files, Read Message History
```

[`allows`][phobos.permissions.Permissions.allows] says yes also to every administrator, so use it and not `&` for the question whether somebody may do something. [`titles`][phobos.permissions.Permissions.titles] returns names for people.

## What the sum does not tell

The sum is not the whole truth. Discord looks at these things too:

- **Without seeing, there is nothing.** Somebody who cannot see a channel cannot do anything in it, even if the switch for sending messages is on. In the same way, somebody who may not send messages cannot attach files, embed links or ping `@everyone` there. In a voice channel, nearly everything needs `CONNECT`.
- **A timeout beats everything.** Somebody in a timeout keeps only two rights: to see channels and to read old messages. Owners and administrators are the exception.
- **A thread has no exceptions of its own.** The channel above it decides. So if `channel.is_thread` is true, give the function the channel with the ID in `channel.parent_id`. And for writing in a thread, people need `SEND_MESSAGES_IN_THREADS` and not `SEND_MESSAGES`.
- **A category does not count.** A category is a heading with channels below it. Its exceptions are copied into the channels, and while they are the same, Discord keeps them the same. As soon as somebody changes a channel, it goes its own way. For the sum, only the channel itself matters.
- **Your bot does not see everything.** For a channel that your bot cannot see, Discord hides the exceptions. Then your own sum would be wrong. Phobos tells you with `channel.is_hidden`.

## What Phobos has for it

The function above is good for understanding. For the server without its channels, Phobos has the same: [`guild.find_permissions(member)`][phobos.models.Guild.find_permissions]. It does not ask Discord, and it thinks of the timeout. For a channel, Phobos gets the finished sum from Discord, because only Discord knows the exceptions of every channel.

For a command with a slash, [the interaction](interactions.md#what-is-in-an-interaction) brings the sum with it. So these need no call:

- What the person may do in this channel: `await context.fetch_permissions()`
- The same, and refuse them if they may not: [`hooks.Needs`][phobos.hooks.Needs]
- What your bot may do in this channel: `await context.fetch_own_permissions()`
- The same, and refuse everybody while your bot may not: [`hooks.BotNeeds`][phobos.hooks.BotNeeds]

A command that somebody writes in chat has no interaction, because it is only a message. The code stays the same, and Phobos asks Discord for the sum:

```python
mine = await context.fetch_own_permissions()
if not mine.allows(P.MANAGE_MESSAGES):
    await context.respond("I may not delete messages here.")
```

These ask Discord each time:

- What anybody may do in a channel: [`rest.fetch_permissions`][phobos.restful.RESTClient.fetch_permissions]
- What anybody may do in the server, without the channels: [`rest.get_guild_member_permissions`][phobos.restful.RESTClient.get_guild_member_permissions]
- What one role may do in a channel: [`rest.get_channel_role_permissions`][phobos.restful.RESTClient.get_channel_role_permissions]

For our example, `rest.fetch_permissions(2, 21)` makes this call:

```text
GET /channels/2/permissions/member/21

{"permissions": "101376"}
```

Your bot must be able to see the channel for this, and in a voice channel it also needs `CONNECT`. If the person cannot see the channel, Discord leaves out everything that is useless to them. Then the answer has fewer rights than the plain sum.

With the answer, ask [`allows`][phobos.permissions.Permissions.allows]:

```python
allowed = await rest.fetch_permissions(channel_id, user_id)
if not allowed.allows(P.MANAGE_MESSAGES):
    print("They may not delete messages here.")
```

To let only some people use a command, write what they need above it:

```python
@app.command(needs=P.MANAGE_MESSAGES)
async def clean(context: bot.Context) -> None:
    """Delete the last messages."""
    await context.respond("Clean!")
```

Nobody else sees the command in the list. If people get to it in another way, they read `You need these permissions: Manage Messages.` [The guide to permissions and checks](../guides/permissions-and-checks.md) has the rest.

### Change an exception

[`channel.change_permissions`][phobos.models.Channel.change_permissions] lets a role see a channel, and keeps the rest of its exception:

```python
await channel.change_permissions(role, allow=P.VIEW_CHANNEL)
```

Discord itself has no such call. [`rest.edit_channel_permissions`][phobos.restful.RESTClient.edit_channel_permissions] does not add to the old exception, it replaces it. If you send only the new right, everything else that was allowed or denied for this role is gone. So Phobos reads the old one first:

```python
channel = await rest.get_channel(channel_id)
old = models.PermissionOverwrite.for_role(role_id)  # An empty one.
for one in channel.permission_overwrites:
    if one.id == role_id:
        old = one

await rest.edit_channel_permissions(
    channel_id,
    role_id,
    type=models.PermissionOverwriteType.ROLE,
    allow=old.allow | P.VIEW_CHANNEL,
    deny=old.deny & ~P.VIEW_CHANNEL,
    reason="They passed the test",
)
```

The bot needs `MANAGE_ROLES` for this, and it can only allow or deny what it may do itself.

## When the order of the roles counts

For adding up, the order of the roles means nothing. But it matters when somebody wants to change somebody else. Here the highest role of each one counts:

- Your bot can kick, ban and rename only people whose highest role is below its own. The owner of the server stands above everybody.
- It can give people only roles below its own highest one, and change only those.
- It can put only those rights into a role that it has itself.

So a bot with `BAN_MEMBERS` still cannot ban a moderator who stands above it. To change that, move the role of the bot up in the server settings.

Discord compares only the bot with the other person, and not the one who has used the command. [Security](../guides/security.md#who-is-asking) shows how to compare those two.

## What goes wrong

### `403, code 50013. Missing Permissions.`

The bot lacks a right, or the other one stands above it. Look at both: the sum for the channel, and the order of the roles.

### `403, code 50001. Missing Access.`

Most of the time, the bot cannot see the channel at all. Give it `VIEW_CHANNEL` there.

### `ValueError: An ID must be a number, but this is a text. Write int(...).`

You have given an ID as text, such as `"2"`. Phobos wants a number, so write `2` or `int(text)`. This is on purpose. A text such as `5/messages` could reach another call.

### `ValueError: invalid literal for int() with base 10: '<@4>'`

This text is a mention and not an ID. The number inside of it is the ID. In a command, use an option for people, and Discord gives you the person.

### A number from another program ends in `00`

A table or a program in JavaScript has read the ID as a number, and rounded it. Keep IDs as text there.

--8<-- "help.md"

## Next

- [Permissions and checks](../guides/permissions-and-checks.md) shows how to protect your commands.
- [REST calls and their limits](rest.md) explains what a 403 costs.
- [Inside Phobos](phobos-inside.md) shows how the parts fit together.
