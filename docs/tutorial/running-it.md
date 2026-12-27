# Keep it running

Your bot is online only while your program runs. If you close the laptop, the bot is gone. On this page it moves to a small server, starts by itself, and comes back after a crash.

You need the folder of your bot from the end of [Test your bot](testing.md). If you have left out that page, the one from [Settings and storage](settings-and-storage.md) is fine too. The code does not change. You add one file for the server, and all commands are here.

The word "server" is confusing on this page. Here it means a computer that is always on, and not your server in Discord.

## A computer that is always on

A Discord bot needs little. The smallest Linux server that you can rent is enough for this one, and so is a Raspberry Pi at home. This page uses Debian or Ubuntu, and other systems are similar.

The bot calls Discord, and never the other way round. So you do not need a domain or an open port. [The gateway](../how-it-works/gateway.md#why-a-line-that-stays-open) shows why.

Log in with the name and the address that you got. In these examples the user is called `ada`:

```bash
ssh ada@your-server
```

Use a normal user for the bot, not `root`. If somebody finds a hole in your bot, they then do not have the whole computer.

## 1. Bring the bot there

The best way is [Git](https://git-scm.com/), because later you can fetch a new version with one line. If your bot is in a repository, for example on GitHub, get it:

```bash
git clone https://github.com/your-name/my-bot.git
cd my-bot
```

These files belong into the repository: `bot.py`, `bot.toml`, `storage.py`, the folders `features` and `tests`, `pyproject.toml`, and `uv.lock`. The last one says exactly which versions you use. Never put `.env`, `films.db` and `.venv` there. If the repository is private, GitHub calls the key for your server a [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys).

Without Git, copy the same files with `scp`. Run this on your own computer, in the folder of the bot:

```bash
ssh ada@your-server mkdir -p my-bot
scp -r bot.py bot.toml storage.py features \
  pyproject.toml uv.lock ada@your-server:my-bot/
```

The bot on the server starts with an empty list. If you want to take your films with you, stop the bot and copy `films.db` in the same way.

## 2. Install the same versions

Install uv on the server, as on [your own computer](first-bot.md#1-install-uv), and open a new terminal. Then go into the folder and run this:

```bash
uv sync --locked --no-dev
```

uv makes the folder `.venv` with Python and with exactly the packages from `uv.lock`. `--no-dev` leaves out pytest, because the bot does not need it.

## 3. Give it the token

On the server, the token lies in a file `.env` in the folder of the bot. Make it with an editor such as `nano .env`, and write the same line as on your computer, `DISCORD_TOKEN=` and the token, without quotes. Then take the file away from all other users:

```bash
chmod 600 .env
```

Try it once by hand:

```bash
uv run --no-dev --env-file .env bot.py
```

If the bot goes online, stop it with Ctrl+C. Is it still running on your own computer? Stop it there too. If two programs have the same token, both answer messages, and both try to answer each command.

## 4. Let systemd start it

systemd is the part of Linux that starts programs and looks after them. It needs a file that describes yours. Make it with `sudo nano /etc/systemd/system/film-bot.service`, and put in your own user and folder in the four marked lines:

```ini title="film-bot.service" hl_lines="9 10 11 12"
[Unit]
Description=The bot for the film night
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=600
StartLimitBurst=5

[Service]
User=ada
WorkingDirectory=/home/ada/my-bot
EnvironmentFile=/home/ada/my-bot/.env
ExecStart=/home/ada/my-bot/.venv/bin/python bot.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

- `EnvironmentFile` reads the token from your file. So the token is not in this one, which every user of the server can read.
- `ExecStart` starts the bot with the Python in `.venv`.
- `Restart=on-failure` starts it again when it ends with an error, and `RestartSec=10` waits ten seconds before that. If you stop it yourself, it stays off.
- `StartLimitIntervalSec=600` and `StartLimitBurst=5` give up after five starts in ten minutes. If the token is wrong, a thousand more tries do not help.
- `WantedBy=multi-user.target` starts the bot together with the computer.

Now turn it on:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now film-bot
systemctl status film-bot
```

It should say `active (running)`. You can log out now. The bot stays.

When the internet is gone for a moment, systemd has nothing to do. Phobos connects again by itself, and [often no event is lost](../how-it-works/sessions.md).

## Read the log

systemd keeps everything that the bot writes:

```bash
journalctl -u film-bot -o cat -n 50
journalctl -u film-bot -o cat -f
```

The first line shows the last 50 lines, the second one stays open and shows new ones as they come. `-o cat` leaves out the date of systemd, because the log of Phobos has its own. There is no moon and no color here, because this is no terminal.

If something is strange, look closer. In `bot.py`, write `logs="DEBUG"` as one more line into the brackets of `bot.Bot(...)`, and the log tells every step.

The log never holds the token or what people write, so you can show it to somebody who helps you.

Do you want the log in a file of your own as well? [Errors and logging](../guides/errors-and-logging.md#into-a-file) shows the few lines for that.

## A new version

Change and test the bot on your own computer, and push it with Git. Then, on the server (without Git, copy the files again in the place of `git pull`):

```bash
cd ~/my-bot
git pull
uv sync --locked --no-dev
sudo systemctl restart film-bot
```

The bot is away for a few seconds. When systemd stops it, it does the same as with Ctrl+C: it finishes what it is doing, and says goodbye to Discord. Buttons in old messages still work after that, because [they carry their data](buttons-and-forms.md#which-film-is-it). Films, votes and comments are in the database.

New commands are in Discord as soon as the bot has started. If you do not see one, load Discord again, because the app keeps a copy of the list.

## Save the films

`films.db` exists only once. Make a copy from time to time, and keep it on another computer:

```bash
.venv/bin/python -m sqlite3 films.db "VACUUM INTO 'backup.db'"
```

This works while the bot is running. If you only copy the file, you may catch it in the middle of a change. SQLite does not write over an old copy, so delete or rename `backup.db` first.

## Or with Docker

Docker packs a program with everything it needs into an image. If you already use it, take it in the place of steps 2 to 4. If not, systemd is less to learn.

In the folder of the bot, make a file with the name `Dockerfile`:

```docker
FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim

WORKDIR /app
ENV UV_NO_DEV=1

COPY . .
RUN uv sync --locked

CMD ["/app/.venv/bin/python", "bot.py"]
```

Beside it, make a file `.dockerignore`. What stands in it does not get into the image. For the token, this is important, because everybody who has the image can read what is inside:

```text
.env
.git
.venv
data
films.db
```

An image forgets everything when you replace it, so the films must lie outside. In `bot.toml`, give the database a folder of its own:

```toml
database = "data/films.db"
```

Then build the image and start it:

```bash
mkdir -p data
docker build --tag film-bot .
docker run --detach --name film-bot --restart on-failure:5 \
  --env-file .env --volume "$PWD/data:/app/data" film-bot
docker logs --follow film-bot
```

`--env-file` gives the token to the program, and `--volume` puts your folder `data` into it. For a new version, build again, and then run `docker rm --force film-bot` and the `docker run` line.

## What goes wrong

### `Discord closed the gateway with 4004. The token is wrong.`

Look into `.env` on the server. The line must be `DISCORD_TOKEN=` and the token, without spaces and quotes. After a change, run `sudo systemctl restart film-bot`.

### `status=203/EXEC`

systemd cannot start the program in `ExecStart`. Is the path right, and did `uv sync` make `.venv` there?

### `status=217/USER`

There is no user with the name from the line `User=`.

### `status=200/CHDIR`

The folder in `WorkingDirectory` does not exist, or the user may not go into it.

### `Start request repeated too quickly.`

The bot has failed five times, and systemd has given up. The reason stands above that in the log. When you have repaired it, run `sudo systemctl reset-failed film-bot` and then `sudo systemctl start film-bot`.

### `sqlite3.OperationalError: unable to open database file`

The folder for the database does not exist, or the bot may not write into it. With Docker, look at the `--volume` part.

### The bot answers everything twice

It runs in two places, for example on the server and on your own computer. Stop one of them. If you cannot find the other one, press **Reset Token** in the Developer Portal, and give the new token only to the right one.

--8<-- "help.md"

## You have done it

Your bot has commands, buttons, forms, a role, a database, settings, tests, and a place to live. This was the tutorial. From here, take what you need:

- [Guides](../guides/bot.md): one page for each subject, with everything that the tutorial left out
- [How Discord works](../how-it-works/index.md): what happens behind your code
- [Voice from zero](../how-it-works/voice/start.md): how sound gets into a voice channel
- [Reference](../reference/index.md): every class and function
