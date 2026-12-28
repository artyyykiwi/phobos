"""Rules that every model follows, whoever writes it."""

from collections.abc import Iterator
import enum
import importlib
import inspect
import pkgutil
import typing

import msgspec
import pytest

from phobos import models
from phobos import permissions
from phobos.models.basics import unique

# What a class cannot work without, besides its own ID.
NEEDED = {
    "AccessToken.access_token",
    "ActivityInstance.instance_id",
    "ApplicationCommand.name",
    "ApplicationRoleConnectionMetadata.description",
    "ApplicationRoleConnectionMetadata.key",
    "ApplicationRoleConnectionMetadata.name",
    "ApplicationRoleConnectionMetadata.type",
    "Ban.user",
    "CommandChoice.name",
    "CommandChoice.value",
    "CommandInput.name",
    "CommandInput.type",
    "CommandOption.description",
    "CommandOption.name",
    "CommandOption.type",
    "File.file",
    "GatewayInformation.url",
    "Label.component",
    "MediaGalleryItem.media",
    "Message.author",
    "Message.channel_id",
    "MessagePin.message",
    "NewForumTag.name",
    "PollAnswer.answer_id",
    "Presence.user",
    "RolePosition.position",
    "SearchMessage.author",
    "SearchMessage.channel_id",
    "SelectDefaultValue.type",
    "SoundboardSound.sound_id",
    "Thumbnail.media",
    "VoiceState.user_id",
}

STRUCTS = [
    kind
    for name in models.__all__
    if isinstance(kind := getattr(models, name), type)
    and issubclass(kind, msgspec.Struct)
    and kind is not models.Model
]
ENUMS = [
    kind
    for name in models.__all__
    if isinstance(kind := getattr(models, name), type)
    and issubclass(kind, enum.Enum)
    and kind not in (models.OpenEnum, models.OpenTextEnum)
]
FIELDS = [
    pytest.param(kind, field, id=f"{kind.__name__}.{field.name}")
    for kind in STRUCTS
    for field in msgspec.structs.fields(kind)
]


def kinds_in(annotation: object) -> Iterator[object]:
    """Yields every class in a type such as `tuple[User, ...] | None`."""
    if parts := typing.get_args(annotation):
        for part in parts:
            yield from kinds_in(part)
    else:
        yield annotation


def test_every_public_name_of_every_file_is_exported() -> None:
    # How things work inside, for the files of this part.
    kept_inside = {
        "Identified",
        "Mentionable",
        "Origin",
        "Server",
        "ServerID",
        "check_number",
        "check_place",
        "collect",
        "delete",
        "find_border",
        "find_guild_id",
        "find_id",
        "find_ids",
        "find_image",
        "find_invite",
        "find_message",
        "find_optional_id",
        "find_origin",
        "find_server",
        "find_target",
        "find_user_id",
        "fits",
        "later",
        "move",
        "read_from",
        "show",
        "write",
    }
    found = set[str]()
    for file in pkgutil.walk_packages(models.__path__, "phobos.models."):
        module = importlib.import_module(file.name)
        found |= {
            name
            for name, value in vars(module).items()
            if inspect.isclass(value)
            or inspect.isfunction(value)
            or isinstance(value, typing.TypeAliasType)
            if value.__module__ == module.__name__ and name[0] != "_"
        }

    # `Member.ban` is public. The class that it is written in is not.
    kept_inside |= {name for name in found if name.endswith("Actions")}
    kept_inside |= {name for name in found if name.endswith("Calls")}
    kept_inside.remove("ModelCalls")

    assert found - kept_inside == set(models.__all__)


@pytest.mark.parametrize("kind", STRUCTS)
def test_a_model_is_frozen_and_explains_itself(
    kind: type[msgspec.Struct],
) -> None:
    assert kind.__struct_config__.frozen
    assert "__doc__" in vars(kind)
    assert vars(kind)["__doc__"]


@pytest.mark.parametrize(("kind", "field"), FIELDS)
def test_a_missing_field_never_stops_a_model(
    kind: type[msgspec.Struct], field: msgspec.structs.FieldInfo
) -> None:
    if field.required:
        name = f"{kind.__name__}.{field.name}"
        assert field.name == "id" or name in NEEDED


@pytest.mark.parametrize(("kind", "field"), FIELDS)
def test_a_password_is_never_plain_text(
    kind: type[msgspec.Struct], field: msgspec.structs.FieldInfo
) -> None:
    if any(word in field.name for word in ("token", "secret")):
        hidden = {models.Secret, models.ActivitySecrets}
        assert hidden & set(kinds_in(field.type))


@pytest.mark.parametrize(("kind", "field"), FIELDS)
def test_a_list_cannot_be_changed(
    kind: type[msgspec.Struct], field: msgspec.structs.FieldInfo
) -> None:
    assert not {list, set} & set(kinds_in(field.type))
    assert typing.get_origin(field.type) not in (list, set)


@pytest.mark.parametrize("kind", ENUMS)
def test_an_enum_accepts_what_is_newer_than_phobos(
    kind: type[enum.Enum],
) -> None:
    if issubclass(kind, enum.Flag):
        newer: object = 1 << 60
    elif issubclass(kind, str):
        newer = "newer_than_phobos"
    else:
        newer = 9_999

    member = models.convert(newer, kind)

    assert member.value == newer
    assert models.encode(member) == msgspec.json.encode(newer)


@pytest.mark.parametrize(
    "kind", [kind for kind in ENUMS if not issubclass(kind, enum.Flag)]
)
def test_new_values_never_share_a_name_with_old_ones(
    kind: type[enum.Enum],
) -> None:
    assert not [name for name in kind.__members__ if "UNKNOWN_" in name]


def test_permissions_are_flags_too() -> None:
    newer = models.convert(str(1 << 60), permissions.Permissions)

    assert newer.value == 1 << 60


# These have the ID of somebody or something else.
BORROWED = {
    models.ApplicationCommandPermissions,
    models.GuildApplicationCommandPermissions,
    models.GuildWidget,
    models.LobbyMember,
    models.OpenIDUserInformation,
    models.PermissionOverwrite,
    models.SelectDefaultValue,
    models.VoiceChannelInfo,
}


@pytest.mark.parametrize("kind", STRUCTS)
def test_what_has_an_id_of_its_own_is_compared_by_it(
    kind: type[msgspec.Struct],
) -> None:
    own = any(
        field.name == "id" and field.type is models.Snowflake
        for field in msgspec.structs.fields(kind)
    )

    assert issubclass(kind, unique.Identified) == (
        own and kind not in BORROWED
    )


@pytest.mark.parametrize("kind", STRUCTS)
def test_what_has_an_id_knows_when_it_was_made(
    kind: type[msgspec.Struct],
) -> None:
    has_field = "created_at" in kind.__struct_fields__

    # Discord sends a time of its own for some of them.
    if issubclass(kind, unique.Identified) and not has_field:
        assert issubclass(kind, models.Unique)
        assert isinstance(vars(models.Unique)["created_at"], property)
