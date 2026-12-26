"""What a piece of a program on a page has, without saying so.

A page often shows only a few lines. The tests add an import of the
names here that those lines use. So a page can write `app`, `rest` or
`context`, and nobody has to explain where it comes from.
"""

import datetime

from phobos import bot
from phobos import interactions
from phobos import models
from phobos import testing

token = "fake-token"
guild_id = 1
channel_id = 2
message_id = 3
user_id = 4
role_id = 5

app = bot.Bot(token)
rest = app.rest
context: interactions.Context = testing.FakeContext()

event = testing.message("hello")
message: models.Message = event
user = models.User(id=models.Snowflake(user_id), username="ada")
member = models.Member(user=user)
role = models.Role(id=models.Snowflake(role_id), name="Pilots")
channel = models.Channel(
    id=models.Snowflake(channel_id), type=models.ChannelType.GUILD_TEXT
)
guild = models.Guild(id=models.Snowflake(guild_id), name="Mars")
now = datetime.datetime(2027, 1, 1, tzinfo=datetime.UTC)
