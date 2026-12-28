# Glossary

This page explains the special words that you meet here, in one or two sentences each. It also has words from other libraries, and says what they are called in Phobos. The link behind a word leads to the page that says more. The words of Python itself are here only if a bot cannot do without them.

[A](#a) · [B](#b) · [C](#c) · [D](#d) · [E](#e) · [F](#f) · [G](#g) · [H](#h) · [I](#i) · [J](#j) · [L](#l) · [M](#m) · [N](#n) · [O](#o) · [P](#p) · [R](#r) · [S](#s) · [T](#t) · [U](#u) · [V](#v) · [W](#w)

## A

### Action row

Discord's name for a [row](#row) of buttons. `components=[yes.build(), no.build()]` makes the rows by itself. See [A button](guides/components.md#a-button).

### API

What one program offers to other programs. Discord's API is everything that a bot can ask for, and the rules for it. It has versions, and Phobos speaks version 10, the newest. See [The version](how-it-works/rest.md#the-version).

### App

This word has two meanings. For Discord, an app is what you create in the [Developer Portal](#developer-portal), and your bot belongs to it. In the code on these pages, `app` is the [`bot.Bot`][phobos.bot.Bot] object of your program. See [Create the app](tutorial/first-bot.md#3-create-the-app) and [What the bot has](guides/bot.md#what-the-bot-has).

### Application command

Discord's name for a command that people find in Discord itself. There are three kinds: the [slash command](#slash-command), and the [user command](#user-command) and the [message command](#message-command) after a right click. See [Commands](guides/commands.md).

### Audit log

The list in which Discord writes down who has changed what in a server. A text that you give as `reason=` stands there too. See [A reason for the audit log](how-it-works/rest.md#a-reason-for-the-audit-log).

### Autocomplete

Discord's name for suggestions that appear while somebody types an [option](#option). Your bot makes them. See [Suggest while someone types](guides/commands.md#suggest-while-someone-types).

## B

### Bitrate

How many bits a second of sound may use. More bits sound better, and they need more internet. See [What it can play](guides/voice.md#what-it-can-play).

### Bot

A program that uses Discord with an account of its own. A person's account must not be run by a program. See [Your first bot](tutorial/first-bot.md).

### Bucket

A group of calls that share one [rate limit](#rate-limit). Discord names the bucket in its answers, and Phobos waits when it is full. See [Buckets](how-it-works/rest.md#buckets).

### Button

A part of a message that people can press. It does something in your bot, or it opens a website. See [A button](guides/components.md#a-button).

## C

### Cache

What your bot remembers about servers, channels, members and messages, so that it does not have to ask Discord again. A bot has none until you give it one. See [Cache](guides/cache.md#do-you-need-one).

### Category

A heading in the list of channels, with channels below it. For Discord, it is a channel too. See [What the sum does not tell](how-it-works/ids-and-permissions.md#what-the-sum-does-not-tell).

### Channel

A place in a server where people write or speak. A [thread](#thread-in-discord) is a channel too, and so is a [direct message](#direct-message). See [Servers, roles and members](tutorial/servers.md#find-a-role-and-a-channel).

### Check

A function that runs before a command, a button or a form, and decides whether this person may use it now. See [A check of your own](guides/permissions-and-checks.md#a-check-of-your-own).

### Client

The object that talks to Discord for you: [`restful.RESTClient`][phobos.restful.RESTClient] makes calls, and [`gateway.GatewayClient`][phobos.gateway.GatewayClient] receives events. A `bot.Bot` has both. See [Who knows the client](guides/models.md#who-knows-the-client).

### Client secret

The password of your app, for a [login with Discord](#oauth2). It is on the page OAuth2 in the [Developer Portal](#developer-portal), and it is not the [token](#token) of the bot. See [Prepare your app](guides/login.md#prepare-your-app).

### Close code

The number that says why a connection was closed. After some of them, Phobos connects again. After others, such as 4004 for a wrong token, trying again would not help. See [All close codes](how-it-works/sessions.md#all-close-codes).

### Cog

The word of discord.py for a [plugin](#plugin). See [Coming from discord.py](coming-from-discordpy.md#cogs-and-extensions).

### Collection

The kind of list that discord.js uses for a cache. In Phobos, it is a dictionary, such as `app.cache.guilds`. See [Cache](guides/cache.md#the-smallest-cache).

### Collector

What waits for clicks or messages in discord.js. For clicks, take a [button](#button), which needs nobody to wait. For messages, there is `app.wait_for(...)`. See [Wait for the next event](guides/events.md#wait-for-the-next-event).

### Component

Discord's name for the parts from which you build a [layout](#layout) or a [form](#form): buttons, menus, texts, boxes, pictures and fields. A normal message can have buttons and menus too. See [Buttons, menus and forms](guides/components.md) and [A layout](guides/layouts.md#a-layout).

### Context

The object that a command, a button or a form gets as its first parameter. It knows who asked and where, and `context.respond` answers. See [Answer](guides/commands.md#answer).

### Context menu

Discord's name for the commands after a right click: `@app.user_command(...)` and `@app.message_command(...)`. See [A right click](guides/commands.md#a-right-click).

### Converter

What turns a text into something else in other libraries. In Phobos, the type of the [option](#option) does it, such as `models.Member` or `datetime.timedelta`. See [Options](guides/commands.md#options).

### Cookie

A short text that a website gives to a browser. The browser keeps it and sends it back with each request, so the website knows who is there. See [The session](guides/login.md#the-session).

### Cooldown

The time that somebody has to wait until a command works for them again. See [Not too often](guides/permissions-and-checks.md#not-too-often).

### custom_id

A text of up to 100 characters in a button, a menu or a form. Discord keeps it there and sends it back with every click. Phobos writes the name of the button and its [state](#state) into it, and nothing in it is encrypted. See [A place for data in every button](how-it-works/interactions.md#a-place-for-data-in-every-button).

## D

### DAVE

Discord's rules for [end-to-end encryption](#end-to-end-encryption) in calls. Phobos never sends sound without it. See [What are the real names?](how-it-works/voice/locks.md#what-are-the-real-names)

### Decorator

A line with `@` above a function, such as `@app.command()`. It tells the bot what the function below is for. See [The program, line by line](tutorial/first-bot.md#the-program-line-by-line).

### Defer

What Discord and other libraries call it when a bot says "I need more time for this answer". Phobos does it by itself after two seconds. See [Thinking](#thinking).

### Developer Portal

[The website of Discord](https://discord.com/developers/applications) where you create your app, get its token and turn on [intents](#intent). See [Get the token](tutorial/first-bot.md#4-get-the-token).

### Direct message

A message between one person and the bot, outside of every server. Many people write DM. See [Write to a person](tutorial/servers.md#write-to-a-person).

### Dispatcher

The part of a bot that gives each event to the functions that want it. Every bot has one, as `app.dispatcher`. See [The way of an event](how-it-works/phobos-inside.md#the-way-of-an-event).

### Dropdown

Another word for a [menu](#menu): `@app.menu(...)`.

## E

### Embed

A card in a message, with a title, a text, a colored line at the side, and small fields. See [An embed](guides/layouts.md#an-embed).

### Embed builder

What makes an [embed](#embed) step by step in other libraries. In Phobos, it is one call: `layouts.Embed("Title", "Text")`. See [An embed](guides/layouts.md#an-embed).

### End-to-end encryption

A lock that only the people in a call can open. Discord passes the sound on, but it cannot listen. See [Two locks](how-it-works/voice/locks.md#who-can-open-the-first-lock).

### Endpoint

An address that a program can call. Discord's documentation uses the word for each of its calls. In Phobos, `endpoint` is the part that gets commands at an address of your own. See [Commands over HTTP](guides/http-endpoint.md).

### Environment variable

A value that the system gives to a program when it starts. The token comes this way, as `DISCORD_TOKEN`, so it does not stand in your code. See [The token stays secret](tutorial/settings-and-storage.md#the-token-stays-secret).

### Ephemeral

Discord's name for a message that only one person can see. See [Private answer](#private-answer).

### Event

The news that something has happened, such as a new message or a new member. Every kind of event has a class, for example [`events.MessageCreate`][phobos.events.MessageCreate]. See [Events](guides/events.md).

### Event loop

The part of Python that runs all `async` code. It does one thing at a time and changes to the next one at an `await`, so code that never waits stops the whole bot. See [Do not block the loop](guides/gateway-alone.md#do-not-block-the-loop).

### Extension

In other libraries, a file that the bot can load. In Phobos, it is the file of a [plugin](#plugin). See [Three ways to load](guides/plugins.md#three-ways-to-load).

### Extra

A word in square brackets behind the name of a package, as in `phobos-discord[voice]`. It installs more packages for one feature. See [What comes from others](how-it-works/phobos-inside.md#what-comes-from-others).

## F

### Follow-up

Discord's name for every answer after the first one. In Phobos, you call `context.respond` again. See [Answer](guides/commands.md#answer).

### Form

A window with fields, where people can write or choose something. Discord calls it a modal. See [A form](guides/components.md#a-form).

### Forum

A channel in which every post is a [thread](#thread-in-discord) of its own. See [Threads and forums](guides/webhooks.md#threads-and-forums).

### Frame

One message over the [gateway](#gateway), from Discord or from the bot. [Opus](#opus) uses the word too, for a [piece](#piece) of sound. See [Frames](how-it-works/gateway.md#frames).

## G

### Gateway

The connection that stays open as long as the bot runs. Discord sends the [events](#event) over it. See [The gateway](how-it-works/gateway.md).

### Group

Several commands with the same first word, such as `/film add` and `/film list`. See [Put commands into a group](guides/commands.md#put-commands-into-a-group).

### Guild

The name for a [server](#server) in Discord's code. That is why Phobos has [`models.Guild`][phobos.models.Guild] and `context.guild_id`. See [IDs and permissions](how-it-works/ids-and-permissions.md).

## H

### Handler

A function that runs when a certain event happens. It is often below `@app.listen()`. See [The smallest example](guides/events.md#the-smallest-example).

### Heartbeat

A short message that the bot sends to Discord again and again, to show that the line still works. Discord answers each one. See [Hello and the heartbeat](how-it-works/gateway.md#hello-and-the-heartbeat).

### Hook

Code that runs around a command: something before it, and something after it. See [Do something before and after](guides/permissions-and-checks.md#do-something-before-and-after).

### Hybrid command

The word of discord.py for a command that works as `/ping` and as `!ping`. In Phobos, every command does, as soon as the bot has a [prefix](#prefix). See [Chat commands](guides/chat-commands.md).

## I

### ID

The number of one thing in Discord, such as a person, a channel or a message. It never changes, also when the name does. See [IDs](guides/models.md#ids), and [Snowflake](#snowflake) for what is in the number.

### Identify

The first thing that a bot says on a new connection: its token and its intents. Discord allows 1,000 of them a day. See [Identify](how-it-works/gateway.md#identify-who-are-you).

### Intent

A switch that says which kind of events your bot wants. Three of them are privileged: they are about private things, and you have to turn them on in the [Developer Portal](#developer-portal) first. See [Intents](guides/intents.md).

### Interaction

What Discord sends when somebody uses a command, presses a button, chooses from a menu or sends a form. The bot has 3 seconds for a first answer. See [Interactions](how-it-works/interactions.md).

### Interaction reply

The first answer to an [interaction](#interaction), such as <code>interaction.reply</code> in discord.js. In Phobos, it is `context.respond(...)`. See [Answer](guides/commands.md#answer).

## J

### JSON

A way to write data as text. Nearly everything between a bot and Discord is JSON, and Phobos makes objects out of it. See [Frames](how-it-works/gateway.md#frames).

## L

### Latency

The time between a [heartbeat](#heartbeat) and Discord's answer to it. `app.latency` has it in seconds, and with `logs="DEBUG"`, the log shows it. See [Watch the real thing](how-it-works/gateway.md#watch-the-real-thing).

### Layout

A message that you build out of parts: texts, boxes, pictures, buttons and menus, in the order that you want. See [A layout](guides/layouts.md#a-layout).

### Linked role

A role that nobody gives by hand. Members get it when an app says the right thing about them, such as their level in a game. See [Linked roles](guides/people.md#linked-roles).

### Listener

An object that has [handlers](#handler), such as the cache. Other libraries often use this word for the handler itself. See [Choose your style](guides/events.md#choose-your-style).

### Listener adapter

The class of JDA with one method for each event. In Phobos, it is [`listeners.NamedListener`][phobos.listeners.NamedListener]. See [Choose your style](guides/events.md#choose-your-style).

### Log

The lines that a program writes while it runs, with the time and the reason of every problem. Look there first when something goes wrong. See [The log](guides/errors-and-logging.md#the-log).

### Login

The moment when somebody shows a website who they are, here with their Discord account. Other words for it are "sign in" and "authentication". See [Log in with Discord](guides/login.md).

## M

### Markdown

Signs that change how a text looks: `**bold**` becomes bold. Discord understands a part of it. See [Names, times and Markdown](guides/layouts.md#names-times-and-markdown).

### Member

A person in one server, with the roles and the name that they have there. The same person has another name and other roles in each server, but Phobos knows that it is the same person: `member == user`. See also [User](#user), and [The people of a server](guides/cache.md#the-people-of-a-server).

### Mention

A person, a role or a channel in a text, as in `@Ada`. A mention of a person or a role can [ping](#ping). See [Whom a message pings](guides/layouts.md#whom-a-message-pings).

### Menu

A list in a message from which people choose. Discord calls it a select menu. See [A menu](guides/components.md#a-menu).

### Message command

A command that people find after a right click on a message, under **Apps**. See [A right click](guides/commands.md#a-right-click).

### Message Content

The [intent](#intent) that lets a bot read what people write in a server. Without it, the text of most messages is empty. See [Read the text of messages](guides/intents.md#read-the-text-of-messages).

### MLS

A public standard for groups that share a secret key, also when people come and go. [DAVE](#dave) uses it. See [How does a whole group agree?](how-it-works/voice/locks.md#how-does-a-whole-group-agree)

### Modal

Discord's name for a [form](#form).

### Model

A class for a thing in Discord, such as [`models.Role`][phobos.models.Role] or [`models.Message`][phobos.models.Message]. Its objects do not change, but they can act, as in `await role.delete()`. See [Models](guides/models.md).

## N

### Nonce

A value that is used only once. In a new message, it lets Discord see that a second try is the same message, so nobody reads it twice. See [Why a message is not sent twice](how-it-works/rest.md#why-a-message-is-not-sent-twice).

## O

### OAuth2

The rules for a login with the account of another website. Discord asks the person, and gives your program a [token](#token) that is good only for what they have allowed. See [How the login works](how-it-works/login.md).

### Opcode

The number in a [frame](#frame) that says what kind of message it is. 0 is an event, and 1 is a heartbeat. See [All opcodes](how-it-works/gateway.md#all-opcodes).

### Option

What people fill in behind a slash command, such as a number or a member. In your function, it is a parameter. See [Options](guides/commands.md#options).

### Opus

The format of the sound in every call on Discord. It makes sound small enough for the internet. See [How does a sound get small?](how-it-works/voice/sound.md#how-does-a-sound-get-small)

### Origin

What an object from Discord remembers: the client that brought it, and its server. Because of that, `await role.delete()` needs nothing more from you. See [How a model knows its client](how-it-works/phobos-inside.md#how-a-model-knows-its-client).

### Overwrite

Discord's name for an exception of one channel. It gives or takes a [permission](#permission) there, for one role or one member. See [Who may do what](how-it-works/ids-and-permissions.md#who-may-do-what).

## P

### Packet

What travels over the internet in a call: one [piece](#piece) of sound, with a number in front and locks around it. Some packets get lost, and that is normal. See [What happens when a packet gets lost?](how-it-works/voice/packets.md#what-happens-when-a-packet-gets-lost)

### Part

One piece of Phobos with one job, such as `gateway`, `restful` or `voice`. Each one also works alone. See [The parts](how-it-works/phobos-inside.md#the-parts).

### Partial

In discord.js, an object of which only a part is known. You have to turn them on there to hear about old messages. In Phobos, these [events](#event) always come. See [What is in an event](guides/events.md#what-is-in-an-event).

### Permission

The right to do one thing in a server, such as writing messages or banning people. Roles bring them, and channels can have exceptions. See [Permissions are switches](how-it-works/ids-and-permissions.md#permissions-are-switches).

### Piece

20 milliseconds of sound. A bot sends one of them after the other, 50 in a second. See [How does a sound get small?](how-it-works/voice/sound.md#how-does-a-sound-get-small)

### Ping

The sound and the red number that somebody gets because of a [mention](#mention). Phobos lets a message ping only people, until you allow more. See [Whom a message pings](guides/layouts.md#whom-a-message-pings).

### PKCE

A second secret in a login with [OAuth2](#oauth2). It proves that the program that ends the login is the one that started it. People say "pixy". See [A stolen code](how-it-works/login.md#a-stolen-code).

### Plugin

One file or class with one feature of your bot. You can load it, unload it and change it while the bot runs. Other libraries call it a cog or an extension. See [Plugins](guides/plugins.md).

### Poll

A question in a message, with answers that people can vote for. See [A poll](guides/layouts.md#a-poll).

### Prefix

The sign in front of a command in chat, such as the `!` of `!ping`. See [Chat commands](guides/chat-commands.md#choose-a-prefix).

### Presence

The colored dot and the text below a name: online or away, and what somebody plays. See [Show what the bot is doing](guides/bot.md#show-what-the-bot-is-doing).

### Private answer

An answer that only the person who asked can see. You get it with `private=True`. Discord calls it ephemeral. See [Private answers](how-it-works/interactions.md#private-answers).

### Public key

A key of your app that everybody may know. A web server uses it to see that a request really comes from Discord. See [How to know that it is really Discord](how-it-works/interactions.md#how-to-know-that-it-is-really-discord).

### Purge

To delete many messages at once: `await channel.purge(50)`. Discord calls it bulk delete. See [Delete many messages](guides/moderation.md#delete-many-messages).

## R

### Rate limit

How many calls a bot may make in a certain time. Phobos knows the limits from Discord's answers and waits by itself. See [Why there are limits](how-it-works/rest.md#why-there-are-limits).

### Redirect URI

The address on your website to which Discord sends people after a login. Discord knows the list of allowed ones from the [Developer Portal](#developer-portal). See [Prepare your app](guides/login.md#prepare-your-app).

### Refresh token

It gets a new [token](#token) for a person when the old one ends after a week. It works only once. See [The life of a token](how-it-works/login.md#the-life-of-a-token).

### Registry

The part of a bot that knows all its commands, or all its buttons, menus and forms, and finds the right one. In a bot, they are `app.commands` and `app.components`. See [The parts](how-it-works/phobos-inside.md#the-parts).

### REST

The way in which a bot asks Discord to do something: one question, one answer, as with a website. See [A question and an answer](how-it-works/rest.md#a-question-and-an-answer).

### RestAction

A call to Discord in JDA, which <code>queue()</code> or <code>complete()</code> starts. In Phobos, `await` does both. See [Coming from JDA](coming-from-jda.md#rest-actions).

### Resume

Going on with the old [session](#session) after the line was broken. Discord then sends the events that the bot has missed. See [Resume](how-it-works/sessions.md#resume-going-on-after-a-break).

### Role

A name for a group of members in one server. It gives them [permissions](#permission), and often a color. See [Who may do what](how-it-works/ids-and-permissions.md#who-may-do-what), and [Make them](tutorial/servers.md#make-them).

### Row

A line in a message with up to five buttons, or with one menu. See [A layout](guides/layouts.md#a-layout).

## S

### Scope

This word has two meanings. In Phobos, it is the object that a [plugin](#plugin) gets when it starts. It writes down everything that the plugin opens, so that nothing is left when the plugin goes. See [What a plugin leaves behind](how-it-works/phobos-inside.md#what-a-plugin-leaves-behind). For Discord, scopes say what an app gets when somebody adds it: `bot` brings the bot into the server, and `applications.commands` brings the commands. When somebody logs in to a website, scopes say what the website may do for them. See [Bring the bot into your server](tutorial/first-bot.md#5-bring-the-bot-into-your-server) and [Ask for it](guides/people.md#ask-for-it).

### Select menu

Discord's name for a [menu](#menu).

### Server

A place in Discord with channels, roles and members. In the code it is called a [guild](#guild). The word also means a computer that is always on, as in [Keep it running](tutorial/running-it.md).

### Session

What Discord remembers about your bot while it is connected, and for a few minutes after the line breaks. See [A connection is not a session](how-it-works/sessions.md#a-connection-is-not-a-session). On a website, the session is what keeps somebody logged in. See [The session](guides/login.md#the-session).

### Shard

One of several gateway connections of a large bot. Each one gets the events of some of the servers. See [Sharding](guides/sharding.md).

### Shared value

An object that your commands and handlers can ask for by its type, such as a database. You give it to the bot once, with `app.share`. See [Shared values](guides/shared-values.md).

### Slash command

A command that people find when they write `/`. See [The smallest command](guides/commands.md#the-smallest-command).

### Slash command builder

What describes a command in discord.js. In Phobos, the function itself does it, with `@app.command()` above it. See [The smallest command](guides/commands.md#the-smallest-command).

### Slow mode

How long people have to wait between two messages in a channel. `await channel.edit(rate_limit_per_user=10)` sets it to 10 seconds, and 0 turns it off. See [Models](guides/models.md).

### Snowflake

Discord's kind of [ID](#id). The time when the thing was made is a part of the number. In Phobos it is [`models.Snowflake`][phobos.models.Snowflake]. See [An ID is a time and a counter](how-it-works/ids-and-permissions.md#an-id-is-a-time-and-a-counter).

### SSRC

The number of one speaker in a call. It stands in each [packet](#packet), so that everybody knows whose voice it is. See [Whose voice is this?](how-it-works/voice/listening.md#whose-voice-is-this)

### Stage channel

A voice channel in which a few people speak and all others listen. Phobos cannot play sound there. See [What it cannot do](guides/voice.md#what-it-cannot-do).

### State

The data that a button, a menu or a form carries, such as the ID of a film. It stands in the [custom_id](#custom_id), so it still works after a restart. See [A button that remembers](guides/components.md#a-button-that-remembers). In a login, the state is a random text that shows that the same browser comes back. See [Somebody else's login](how-it-works/login.md#somebody-elses-login).

### Subcommand

One command of a [group](#group), such as `list` in `/film list`. See [Put commands into a group](guides/commands.md#put-commands-into-a-group).

### Sync

What discord.py calls the upload of the commands. Phobos does it by itself after each start. See [When Discord gets your commands](guides/commands.md#when-discord-gets-your-commands).

## T

### Task

A piece of `async` work that runs beside others. Phobos starts one for each handler, so a slow handler does not stop the next event. See [One task for each handler](how-it-works/phobos-inside.md#one-task-for-each-handler).

### Thinking

What Discord shows when a command needs more than a moment. The bot then has 15 minutes for its answer. See [Thinking](how-it-works/interactions.md#thinking).

### Thread in Discord

A small channel inside of another one, for one topic. See [Threads and forums](guides/webhooks.md#threads-and-forums).

### Thread in Python

A second line of work in the same program. Slow code without `await` belongs there, so that the bot can go on. See [What do I do with slow code?](faq.md#what-do-i-do-with-slow-code)

### Ticket

On the pages about voice, the two things that let a bot into one call: the name of a session, and a password. See [Why does the ticket come in two halves?](how-it-works/voice/joining.md#why-does-the-ticket-come-in-two-halves)

### Timeout

A member with a timeout can read, but not write or speak. `await member.timeout(...)` gives one, for up to 28 days. See [Warn, timeout, kick and ban](guides/moderation.md#warn-timeout-kick-and-ban).

### Timer

A function that Phobos calls again and again, or every day at the same time. See [Timers](guides/timers.md).

### Token

The password of your bot. Whoever has it can do everything that the bot can do. An interaction and a webhook have small tokens of their own, which are good for only one thing. A person who logs in to your website gives it a token too, for [what they have allowed](guides/people.md). See [The token](guides/security.md#the-token) and [The token and its 15 minutes](how-it-works/interactions.md#the-token-and-its-15-minutes).

### Traceback

The lines that Python prints after an error. The last line says what went wrong, and the lines above it say where. See [You get a lot for free](guides/errors-and-logging.md#you-get-a-lot-for-free).

### Type checker

A program that reads your code and finds mistakes before you start it, such as a word with a letter too few. See [Types](guides/typing.md#see-what-it-finds).

## U

### UDP

A quick way to send small packets, without a promise that they arrive. The sound of a call uses it. See [How many connections does a call need?](how-it-works/voice/joining.md#how-many-connections-does-a-call-need)

### User

A person or a bot on Discord, independent of any server. See also [Member](#member).

### User command

A command that people find after a right click on a person, under **Apps**. See [A right click](guides/commands.md#a-right-click).

## V

### View

The word of discord.py and Miru for a class that holds the buttons of a message. In Phobos, each [button](#button) has a function of its own, and its [state](#state) keeps the data. See [A button that remembers](guides/components.md#a-button-that-remembers).

### Voice gateway

The connection to the [voice server](#voice-server) that carries messages and keys, but no sound. See [How many connections does a call need?](how-it-works/voice/joining.md#how-many-connections-does-a-call-need)

### Voice Privacy Code

A number that is the same for everybody in a call. If yours and the one of the bot are different, you two do not share the same secret, and somebody may listen in between. See [Is somebody listening in?](guides/voice.md#is-somebody-listening-in)

### Voice server

The computer of Discord that passes on the sound of a call. See [How many connections does a call need?](how-it-works/voice/joining.md#how-many-connections-does-a-call-need)

## W

### Webhook

An address that belongs to one channel. Whoever knows it can post there, without a bot. See [Webhooks](guides/webhooks.md).

### Webhook event

An event that Discord sends to a web server and not over the gateway. There are only a few of them, and they have nothing to do with a [webhook](#webhook). See [Events over HTTP](guides/http-endpoint.md#events-over-http).

### WebSocket

A connection that stays open, and on which both sides can send something at any time. The [gateway](#gateway) is one. See [Why a line that stays open](how-it-works/gateway.md#why-a-line-that-stays-open).
