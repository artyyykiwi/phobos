"""The parts that only a form has. Discord calls a form a modal.

What people enter comes back as `FormPart`.
"""

import msgspec

from phobos.models.basics import base
from phobos.models.basics import enums
from phobos.models.components import components


class Label(components.KnownComponent, frozen=True, kw_only=True, tag=18):
    """A question in a form, with one field for the answer."""

    label: str = msgspec.field(default_factory=str)
    """The question, up to 45 characters."""

    description: str | None = None
    """More about it, up to 100 characters.

    Some apps show it above the field, and others below.
    """

    component: components.Component
    """The field, such as a `TextInput` or a `StringSelect`."""


class TextInputStyle(enums.OpenEnum):
    """How large a text field is."""

    SHORT = 1
    """One line."""

    PARAGRAPH = 2
    """Several lines."""


class TextInput(components.KnownComponent, frozen=True, kw_only=True, tag=4):
    """A field to write text."""

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with the text. 1 to 100 characters."""

    style: TextInputStyle = msgspec.field(
        default_factory=lambda: TextInputStyle.SHORT
    )
    label: str | None = None
    """Old. Put the field into a `Label`, which has its own text."""

    min_length: int | None = None
    """0 to 4000 characters."""

    max_length: int | None = None
    """1 to 4000 characters."""

    required: bool = True
    value: str | None = None
    """Text that is there from the start, up to 4000 characters."""

    placeholder: str | None = None
    """What people read before they write, up to 100 characters."""


class FileUpload(components.KnownComponent, frozen=True, kw_only=True, tag=19):
    """A field to upload files.

    Discord looks for harmful pictures only in messages. So
    `Attachment.is_sensitive` is always False for these files.
    """

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with the files. 1 to 100 characters."""

    min_values: int = 1
    """How many files people must upload, up to 10.

    0 only works together with `required=False`.
    """

    max_values: int = 1
    """How many files they can upload, up to 10."""

    required: bool = True
    file_types: tuple[str, ...] = ()
    """Up to ten of `image`, `video`, `audio` or endings such as `.pdf`.

    Empty means all. Discord looks only at the name of a file, so it can
    still be something else.
    """


class RadioGroupOption(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One of the answers in a `RadioGroup`."""

    value: str = msgspec.field(default_factory=str)
    """What the bot gets, up to 100 characters."""

    label: str = msgspec.field(default_factory=str)
    """What people see, up to 100 characters."""

    description: str | None = None
    """Smaller text below the label, up to 100 characters."""

    default: bool = False
    """Whether it is picked from the start."""


class RadioGroup(components.KnownComponent, frozen=True, kw_only=True, tag=21):
    """A list of answers. People pick one."""

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with the answer. 1 to 100 characters."""

    options: tuple[RadioGroupOption, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """2 to 10."""

    required: bool = True


class CheckboxGroupOption(
    base.Model, frozen=True, kw_only=True, omit_defaults=True
):
    """One of the answers in a `CheckboxGroup`."""

    value: str = msgspec.field(default_factory=str)
    """What the bot gets, up to 100 characters."""

    label: str = msgspec.field(default_factory=str)
    """What people see, up to 100 characters."""

    description: str | None = None
    """Smaller text below the label, up to 100 characters."""

    default: bool = False
    """Whether it is checked from the start."""


class CheckboxGroup(
    components.KnownComponent, frozen=True, kw_only=True, tag=22
):
    """A list of answers. People can pick several."""

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with the answers. 1 to 100 characters."""

    options: tuple[CheckboxGroupOption, ...] = msgspec.field(
        default_factory=lambda: ()
    )
    """1 to 10."""

    min_values: int = 1
    """How many people must pick, up to 10.

    0 only works together with `required=False`.
    """

    max_values: int | None = None
    """How many they can pick, up to 10. None means all of them."""

    required: bool = True


class Checkbox(components.KnownComponent, frozen=True, kw_only=True, tag=23):
    """A single box to check, for yes or no.

    Nobody can be made to check it. For that, use a `CheckboxGroup` with
    one answer.
    """

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with yes or no. 1 to 100 characters."""

    default: bool = False
    """Whether it is checked from the start."""


class ColorPicker(
    components.KnownComponent, frozen=True, kw_only=True, tag=28
):
    """A field to pick a color."""

    custom_id: str = msgspec.field(default_factory=str)
    """Comes back with the color. 1 to 100 characters."""

    required: bool = True
    default: int | None = None
    """The color that is there from the start, such as `0x57F287`."""
