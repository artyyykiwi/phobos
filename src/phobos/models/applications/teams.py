"""People who build an app together."""

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import images
from phobos.models.basics import snowflakes
from phobos.models.basics import unique
from phobos.models.users import users


class TeamMembershipState(enums.OpenEnum):
    """Whether someone is really in the team."""

    INVITED = 1
    """Not yet. They did not say yes."""

    ACCEPTED = 2


class TeamMemberRole(enums.OpenTextEnum):
    """What someone may do with the apps of the team.

    The owner has no role of their own. Look at `Team.owner_user_id`.
    """

    ADMIN = "admin"
    """Everything, except deleting the team or its apps."""

    DEVELOPER = "developer"
    """See the secrets of the apps, and change some settings."""

    READ_ONLY = "read_only"
    """Look at the team and its apps, and add their private bots to a
    server. Discord names the secrets only for `DEVELOPER`.
    """


class TeamMember(base.Model, frozen=True, kw_only=True):
    """Someone in a team, or invited to it."""

    team_id: snowflakes.Snowflake | None = None
    user: users.User | None = None
    membership_state: TeamMembershipState | None = None
    role: TeamMemberRole | None = None
    """Does not say who is the owner. See `Team.owner_user_id`."""

    permissions: tuple[str, ...] = ()
    """Discord fills this with `*`. `role` says what someone may do."""


class Team(unique.Unique, frozen=True, kw_only=True):
    """A group that owns apps."""

    name: str = ""
    icon: str | None = None
    """The name of the picture. `icon_url` is the whole address."""

    owner_user_id: snowflakes.Snowflake | None = None
    members: tuple[TeamMember, ...] = ()
    """Also people who did not accept the invitation yet."""

    @property
    def icon_url(self) -> str | None:
        """The picture of the team."""
        if self.icon is None:
            return None
        return images.find_image(f"team-icons/{int(self.id)}", self.icon)
