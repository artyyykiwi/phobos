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
