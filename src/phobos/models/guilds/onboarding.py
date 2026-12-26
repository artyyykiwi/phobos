"""What a server shows to new members."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.expressions import emojis


class WelcomeScreenChannel(base.Model, frozen=True, kw_only=True):
    """A channel that the welcome screen recommends."""

    channel_id: snowflakes.Snowflake | None = None
    description: str = ""
    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    """The emoji itself, if it is a normal one."""

    @property
    def emoji(self) -> emojis.PartialEmoji | None:
        """The emoji to show. None if nobody chose one."""
        if self.emoji_id is None and self.emoji_name is None:
            return None
        return emojis.PartialEmoji(id=self.emoji_id, name=self.emoji_name)


class WelcomeScreen(base.Model, frozen=True, kw_only=True):
    """What people see first when they join a community."""

    description: str | None = None
    welcome_channels: tuple[WelcomeScreenChannel, ...] = ()
    """At most five."""


class OnboardingMode(enums.OpenEnum):
    """What counts when Discord checks whether onboarding is ready.

    It needs at least seven channels. In five of them, everyone must be
    able to write.
    """

    ONBOARDING_DEFAULT = 0
    """Only the channels that everyone gets."""

    ONBOARDING_ADVANCED = 1
    """Also the channels behind the questions."""


class OnboardingPromptType(enums.OpenEnum):
    """How a question looks."""

    MULTIPLE_CHOICE = 0
    DROPDOWN = 1


class OnboardingPromptOption(unique.Unique, frozen=True, kw_only=True):
    """One answer to a question, and what people get for it."""

    title: str = ""
    description: str | None = None
    channel_ids: tuple[snowflakes.Snowflake, ...] = ()
    """The channels that people see after they choose this."""

    role_ids: tuple[snowflakes.Snowflake, ...] = ()
    """The roles that people get when they choose this."""

    emoji: emojis.PartialEmoji | None = None
    """Discord sends this, but does not accept it. To change an option,
    fill the three fields below.
    """

    emoji_id: snowflakes.Snowflake | None = None
    emoji_name: str | None = None
    emoji_animated: bool | None = None


class OnboardingPrompt(unique.Unique, frozen=True, kw_only=True):
    """A question for new members, such as what they like."""

    type: OnboardingPromptType = OnboardingPromptType.MULTIPLE_CHOICE
    title: str = ""
    options: tuple[OnboardingPromptOption, ...] = ()
    single_select: bool = False
    """Whether people can choose only one option."""

    required: bool = False
    in_onboarding: bool = False
    """Whether new members are asked. If not, the question is only under
    "Channels & Roles".
    """


class GuildOnboarding(base.Model, frozen=True, kw_only=True):
    """The questions that people answer when they join a server."""

    guild_id: snowflakes.Snowflake | None = None
    prompts: tuple[OnboardingPrompt, ...] = ()
    default_channel_ids: tuple[snowflakes.Snowflake, ...] = ()
    """The channels that everyone gets."""

    enabled: bool = False
    mode: OnboardingMode | None = None


class NewMemberActionType(enums.OpenEnum):
    """What someone must do in a channel to complete a task."""

    VIEW = 0
    """Look at it."""

    TALK = 1
    """Write something."""


class HomeWelcomeMessage(base.Model, frozen=True, kw_only=True):
    """The greeting in a Server Guide."""

    author_ids: tuple[snowflakes.Snowflake, ...] = ()
    message: str = ""


class NewMemberAction(base.Model, frozen=True, kw_only=True):
    """A task for new members in a Server Guide."""

    channel_id: snowflakes.Snowflake | None = None
    action_type: NewMemberActionType | None = None
    title: str = ""
    description: str = ""
    emoji: emojis.PartialEmoji | None = None
    icon: str | None = None
    """A picture in place of the emoji. Discord does not say where it
    keeps the file.
    """


class HomeResourceChannel(base.Model, frozen=True, kw_only=True):
    """A channel with something to read in a Server Guide."""

    channel_id: snowflakes.Snowflake | None = None
    title: str = ""
    description: str = ""
    emoji: emojis.PartialEmoji | None = None
    icon: str | None = None
    """A picture in place of the emoji. Discord does not say where it
    keeps the file.
    """


class GuildHomeSettings(base.Model, frozen=True, kw_only=True):
    """The Server Guide: a page that helps new members to start."""

    guild_id: snowflakes.Snowflake | None = None
    enabled: bool = False
    welcome_message: HomeWelcomeMessage | None = None
    new_member_actions: tuple[NewMemberAction, ...] = ()
    resource_channels: tuple[HomeResourceChannel, ...] = ()
