# Security

## Report a problem

Please do not open an issue for a security problem, because everybody can read it.

Open the [Security page](https://github.com/artyyykiwi/phobos/security) and press **Report a vulnerability**. Only you and the people of the project can read what you write there. If you do not see the button, go to the [Discord server](https://discord.gg/cQVMqGJdb), write only that you have found a security problem, and ask who can take the details in private.

These are security problems, for example:

- a token stands in a log or in an error
- a message pings `@everyone`, and nobody has allowed it
- a person can use a command without the permission that it needs
- `phobos.endpoint` takes a request that is not from Discord
- a forged login gets through `phobos.oauth`
- sound goes into a call without encryption

A good report has the smallest program that shows the problem, and the versions of Phobos and Python. Never send a real token.

If your own token has leaked, reset it first, in [Discord's developer portal](https://discord.com/developers/applications).

## Which versions get repairs

Only the newest one. A repair comes as a new version, and the [changelog](https://phobos.artykiwi.dev/changelog/) says how soon you should update.
