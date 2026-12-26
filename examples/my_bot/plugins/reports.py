"""Lets people report each other: `/report`, or `!report` in chat."""

from collections.abc import Sequence
import datetime
import logging
from typing import override

from phobos import bot
from phobos import commands
from phobos import components
from phobos import events
from phobos import interactions
from phobos import layouts
from phobos import listeners
from phobos import models
from phobos import plugins
from phobos import tasks

_log = logging.getLogger(__name__)


class Case(models.Model, frozen=True, kw_only=True):
    """Whom a button or a form is about. Discord keeps it for us."""

    member_id: models.Snowflake


class Report(commands.Command):
    """The command."""

    name = "report"
    description = "Report a member to the moderators"
    aliases = ("rep",)
    ephemeral = True
    checks = (commands.guild_only, commands.Cooldown(2, seconds=60))

    member = commands.user("Who to report")
    note = commands.string("A short note", default="", max_length=200)

    @override
    async def run(self, context: interactions.Context) -> None:
        case = Case(member_id=self.member)
        await context.respond(
            f"Reporting <@{self.member}>. {self.note}",
            components=[layouts.row(Explain.build(case))],
        )


class Explain(components.Button[Case]):
    """Asks for more. It still works after the bot has restarted."""

    name = "explain"
    label = "Explain why"
    state_type = Case

    @override
    async def click(self, context: interactions.Context, state: Case) -> None:
        await context.open_form(Reason.build(state))


class Reason(components.Form[Case]):
    """Takes the reason, and counts the report."""

    name = "reason"
    title = "Why do you report them?"
    state_type = Case

    text = components.TextField("What happened?", long=True)

    def __init__(self, reports: "Reports") -> None:
        """Takes the plugin, because it counts."""
        super().__init__()
        self.reports = reports

    @override
    async def submit(self, context: interactions.Context, state: Case) -> None:
        self.reports.open_reports += 1
        await context.update(f"<@{state.member_id}> was reported: {self.text}")


class Reports(plugins.Plugin):
    """Everything about reports."""

    name = "reports"

    def __init__(self) -> None:
        """Starts without reports."""
        super().__init__()
        self.open_reports = 0
        self.messages_seen = 0

    @override
    def provide_commands(self) -> Sequence[commands.AnyCommand]:
        return [Report()]

    @override
    def provide_components(self) -> Sequence[components.Component]:
        return [Explain(), Reason(self)]

    @listeners.listen()
    async def count(self, event: events.MessageCreate) -> None:
        """Counts the messages of people."""
        if not event.author.bot:
            self.messages_seen += 1

    @tasks.every(datetime.timedelta(hours=1))
    async def remind(self) -> None:
        """Writes into the log how much there is to do."""
        _log.info(
            "%d open reports after %d messages",
            self.open_reports,
            self.messages_seen,
        )


def create(app: bot.Bot) -> Reports:
    """Builds the plugin. The bot calls this when it loads the file."""
    del app  # A plugin with a database could take it from here.
    return Reports()
