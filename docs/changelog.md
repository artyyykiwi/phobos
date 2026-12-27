# Changelog

What is new in each version. Phobos is young, so a new version can also change names. If one does, it stands here.

## 0.0.2

Nothing from 0.0.1 was removed, so your program keeps working.

**New**

- [`bot.Bot`][phobos.bot.Bot] puts all parts together. A whole bot is about ten lines, and `app.run()` starts it, uploads its commands and ends it properly.
- Objects from Discord can act: `await guild.create_role(name="Pilots")`, `await message.reply("Hi")`, `await member.ban()`.
- [Plugins](reference/plugins.md) load, unload and reload while the bot runs.
- [`settings.load`][phobos.settings.load] reads a TOML file into a class of your own.
- [`phobos.testing`](reference/testing.md) runs your commands in a test, without Discord and without a token.
- A bot shows a readable [log](reference/logs.md) in the terminal, and a small moon when it starts. The log never holds your token or what people write.
- Every event of the gateway has a class, and every REST call that a bot can make has a method.
- [`endpoint.WebhookEventEndpoint`][phobos.endpoint.WebhookEventEndpoint] hears over HTTP who adds your app and who buys something.
- [`commands.member`][phobos.commands.member] asks for a person and gives you the member of the server.
- This website.

**Tried for the first time**

- The real Discord: a bot logs in, stays connected, and comes back after a lost connection without missing anything.

## 0.0.1

The first version: the gateway, sharding, REST calls, commands, chat commands, buttons, menus, forms, timers, the cache, HTTP interactions and voice, each as a part that also works alone.
