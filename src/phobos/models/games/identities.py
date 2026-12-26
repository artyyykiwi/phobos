"""Accounts of people in a game, and what the game tells about them.

Discord shows these statistics on the person's profile.
"""

from collections.abc import Mapping
from typing import Any

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.basics import snowflakes


class ApplicationIdentity(base.Model, frozen=True, kw_only=True):
    """Which account in a game belongs to someone on Discord."""

    user_id: snowflakes.Snowflake | None = None
    provider_type: str = ""
    """Who keeps the account in the game, such as Steam.

    It is `NONE` when there is only a profile and no linked account.
    """

    provider_id: str | None = None
    """Tells two providers of the same type apart, if there are two."""

    provider_issued_user_id: str = ""
    """The ID of the person in the game."""


class GameProfileMedia(base.Model, frozen=True, kw_only=True):
    """A picture on the profile."""

    url: str = ""
    """Discord loads it itself, so everyone must be able to reach it."""


class PrimaryGameProfileData(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """Numbers and names that fit many games.

    A period is what the game wants it to be, such as a season.
    """

    season: str | None = None
    rank_name: str | None = None
    rank_image: GameProfileMedia | None = None
    highest_rank: str | None = None
    highest_rank_image: GameProfileMedia | None = None
    featured_played_character: str | None = None
    featured_played_character_image: GameProfileMedia | None = None
    playtime_hours: float | None = None
    total_wins: int | None = None
    current_period_wins: int | None = None
    total_games: int | None = None
    current_period_games: int | None = None
    total_kills: int | None = None
    current_period_kills: int | None = None
    total_assists: int | None = None
    current_period_assists: int | None = None
    total_deaths: int | None = None
    current_period_deaths: int | None = None


class DynamicGameProfileFieldType(enums.OpenEnum):
    """What a field of the game's own holds."""

    STRING = 1
    NUMBER = 2
    MEDIA = 3


class DynamicGameProfileField(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """Something that only this game counts or shows."""

    type: DynamicGameProfileFieldType | None = None
    name: str = ""
    """The key for the widget editor. Players never see it."""

    value: str | int | float | GameProfileMedia | None = None


class GameProfileData(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """Everything that a game tells about one player, up to 10 KB.

    An update replaces all of it, so always send the whole object. A
    text or a name in it has up to 100 characters.
    """

    primary: PrimaryGameProfileData | None = None
    dynamic: tuple[DynamicGameProfileField, ...] = ()
    """Up to 30 fields."""


class ApplicationIdentityProfile(base.Model, frozen=True, kw_only=True):
    """What a game keeps about one of its players."""

    username: str | None = None
    """The name of the person in the game."""

    metadata: Mapping[str, Any] | None = None
    """Notes of the game for itself. Discord does not read them."""

    data: GameProfileData | None = None


class ApplicationIdentities(base.Model, frozen=True, kw_only=True):
    """What Discord answers when an app looks for identities."""

    identities: tuple[ApplicationIdentity, ...] = ()
