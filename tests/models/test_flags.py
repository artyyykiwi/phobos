"""Intents and permissions have Discord's numbers."""

from phobos import intents
from phobos import permissions


def test_intents() -> None:
    wanted = intents.Intents.GUILD_MESSAGES | intents.Intents.MESSAGE_CONTENT

    assert wanted == 33280
    assert intents.Intents.DIRECT_MESSAGE_POLLS == 1 << 25
    assert len(intents.Intents) == 21


def test_privileged_intents_are_known() -> None:
    names = {intent.name for intent in intents.PRIVILEGED}

    assert names == {"GUILD_MEMBERS", "GUILD_PRESENCES", "MESSAGE_CONTENT"}


def test_every_other_intent_is_unprivileged() -> None:
    assert not intents.UNPRIVILEGED & intents.PRIVILEGED
    assert {*intents.UNPRIVILEGED} | {*intents.PRIVILEGED} == {
        *intents.Intents
    }
    # Discord refuses a number that it does not know.
    assert intents.UNPRIVILEGED == sum(intents.UNPRIVILEGED)


def test_permissions() -> None:
    assert len(permissions.Permissions) == 52
    assert permissions.Permissions.ADMINISTRATOR == 8
    assert permissions.Permissions.BYPASS_SLOWMODE == 1 << 52


def test_a_new_permission_is_kept() -> None:
    value = permissions.Permissions(1 << 60 | 8)

    assert permissions.Permissions.ADMINISTRATOR in value
    assert int(value) == 1 << 60 | 8


def test_an_administrator_may_do_everything() -> None:
    needed = permissions.Permissions.BAN_MEMBERS
    admin = permissions.Permissions.ADMINISTRATOR

    assert admin.allows(needed)
    assert (needed | permissions.Permissions.SPEAK).allows(needed)
    assert not permissions.Permissions.SPEAK.allows(needed)
    assert not needed.allows(needed | permissions.Permissions.SPEAK)


def test_names_for_people() -> None:
    both = permissions.Permissions.BAN_MEMBERS | permissions.Permissions.SPEAK

    assert both.titles() == ["Ban Members", "Speak"]


def test_the_names_are_those_in_the_app_of_discord() -> None:
    every = permissions.Permissions
    known = every.MANAGE_GUILD | every.MODERATE_MEMBERS | every.STREAM

    # A person looks for these words in the settings of the server.
    assert set(known.titles()) == {"Manage Server", "Timeout Members", "Video"}
    assert every.USE_VAD.titles() == ["Use Voice Activity"]
    titles = [flag.titles() for flag in every]
    assert all(len(one) == 1 and one[0] for one in titles)
    # Two switches with one name would send people to the wrong one.
    assert len({one[0] for one in titles}) == len(titles)
    assert not any("Guild" in one[0] or "_" in one[0] for one in titles)


def test_a_permission_that_is_newer_has_no_name() -> None:
    assert permissions.Permissions(1 << 60).titles() == []
