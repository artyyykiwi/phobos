"""What a form can ask for."""

from collections.abc import Sequence
import re
from typing import ClassVar, Final, Self, overload, override

import msgspec

from phobos import errors
from phobos import layouts
from phobos import models
from phobos import options as options_lib
from phobos.components import menus

_LABEL: Final = 45
_DESCRIPTION: Final = 100
_PLACEHOLDER: Final = 100
_TEXT: Final = 4000
_FILES: Final = 10
_FILE_TYPE: Final = re.compile(r"image|video|audio|\..{1,15}")


class Field[T](msgspec.Struct, frozen=True):
    """One question in a form.

    It does not know its own name, so many forms can use the same one.
    In a class, `ReasonForm.reason` is the field, and `self.reason` is
    what someone entered. Phobos puts that into the `__dict__` of the
    object, where Python looks first.
    """

    answer_type: ClassVar[object]
    """The type of what someone entered."""

    label: str
    """The question, up to 45 characters."""

    description: str = ""
    """More about it, up to 100 characters."""

    def __post_init__(self) -> None:
        """Refuses what Discord would refuse later.

        Raises:
            ValueError: It breaks a limit.
        """
        check_text("label", self.label, _LABEL, needed=True)
        check_text("description", self.description, _DESCRIPTION)

    @overload
    def __get__(self, instance: None, owner: type) -> Self: ...
    @overload
    def __get__(self, instance: object, owner: type) -> T: ...
    def __get__(self, instance: object, owner: type) -> Self | T:
        """Returns the field to a class.

        Raises:
            errors.NoValueError: An object has no answer yet.
        """
        if instance is None:
            return self
        raise errors.NoValueError(
            f"{owner.__name__} has no answer to {self.label!r} yet. Phobos "
            "fills it in when someone sends the form."
        )

    def build(self, name: str) -> models.Label:
        """Makes the part of the form.

        Args:
            name: Comes back with the answer.
        """
        return models.Label(
            label=self.label,
            description=self.description or None,
            component=self.draw(name),
        )

    def draw(self, name: str) -> models.Component:
        """Makes what stands below the question."""
        raise NotImplementedError

    def read(self, part: models.FormPart, found: models.Resolved) -> T:
        """Returns what someone entered.

        The app of the person checks it first, but somebody can use
        another app. So this checks it again.

        Args:
            part: What Discord sent for this field.
            found: The objects behind the IDs.

        Raises:
            errors.BadValueError: It breaks a rule. The text is for the
                person.
        """
        raise NotImplementedError

    def refuse(self, text: str) -> errors.BadValueError:
        """Builds the refusal, such as `"Why?" needs an answer.`."""
        return errors.BadValueError(f'"{self.label}" {text}')


class TextField(Field[str], frozen=True, kw_only=True):
    """Asks for text. Without an answer, it is empty."""

    answer_type = str

    long: bool = False
    """Whether there is space for several lines."""

    required: bool = True
    placeholder: str = ""
    """What people read before they write, up to 100 characters."""

    min_length: int = 0
    max_length: int = _TEXT
    """1 to 4000 characters."""

    @override
    def __post_init__(self) -> None:
        super().__post_init__()
        check_text("placeholder", self.placeholder, _PLACEHOLDER)
        if not (
            0 <= self.min_length <= self.max_length
            and 1 <= self.max_length <= _TEXT
        ):
            raise ValueError(
                f"The length is {self.min_length} to {self.max_length}, but "
                f"Discord allows up to {_TEXT}, and the first number cannot "
                "be larger."
            )

    @override
    def draw(self, name: str) -> models.Component:
        styles = models.TextInputStyle
        return models.TextInput(
            custom_id=name,
            style=styles.PARAGRAPH if self.long else styles.SHORT,
            min_length=self.min_length,
            max_length=self.max_length,
            required=self.required,
            placeholder=self.placeholder or None,
        )

    @override
    def read(self, part: models.FormPart, found: models.Resolved) -> str:
        text = part.value if isinstance(part.value, str) else ""
        if not text:
            if self.required:
                raise self.refuse("needs an answer.")
            return ""
        if not self.min_length <= len(text) <= self.max_length:
            raise self.refuse(
                f"needs {self.min_length} to {self.max_length} characters."
            )
        return text


class ChoiceField(Field[str], frozen=True, kw_only=True):
    """Lets people pick one text. Without an answer, it is empty."""

    answer_type = str

    choices: options_lib.Choices[str]
    """1 to 25, such as `{"Red": "r"}`. The answer is the `"r"`."""

    required: bool = True

    @override
    def __post_init__(self) -> None:
        super().__post_init__()
        try:
            layouts.check(layouts.layout(layouts.row(self.draw("sample"))))
        except errors.InvalidMessageError as error:
            raise ValueError("; ".join(error.problems)) from None

    @override
    def draw(self, name: str) -> models.Component:
        return models.StringSelect(
            custom_id=name,
            options=menus.list_options(self.choices),
            min_values=int(self.required),
            required=self.required,
        )

    @override
    def read(self, part: models.FormPart, found: models.Resolved) -> str:
        if not part.values and not self.required:
            return ""
        known = {option.value for option in menus.list_options(self.choices)}
        if len(part.values) != 1 or part.values[0] not in known:
            raise self.refuse("needs one of its answers.")
        return part.values[0]


class CheckField(Field[bool], frozen=True, kw_only=True):
    """A box to check, for yes or no. Nobody can be made to check it."""

    answer_type = bool

    checked: bool = False
    """Whether it is checked from the start."""

    @override
    def draw(self, name: str) -> models.Component:
        return models.Checkbox(custom_id=name, default=self.checked)

    @override
    def read(self, part: models.FormPart, found: models.Resolved) -> bool:
        return part.value is True


class FileField(Field[Sequence[models.Attachment]], frozen=True, kw_only=True):
    """Asks for files. The bot gets their addresses, not their bytes."""

    answer_type = Sequence[models.Attachment]

    required: bool = True
    max_files: int = 1
    """1 to 10."""

    file_types: Sequence[str] = ()
    """Up to ten of `image`, `video`, `audio` or endings such as `.pdf`.

    Empty means all. Discord looks only at the name of a file, so it can
    still be something else.
    """

    @override
    def __post_init__(self) -> None:
        super().__post_init__()
        if not 1 <= self.max_files <= _FILES:
            raise ValueError(
                f"max_files is {self.max_files}. Discord allows 1 to {_FILES}."
            )
        if isinstance(self.file_types, str) or len(self.file_types) > _FILES:
            raise ValueError(f"file_types must be a list of up to {_FILES}.")
        for kind in self.file_types:
            if not _FILE_TYPE.fullmatch(kind):
                raise ValueError(
                    f"{kind!r} is no type of file. Write image, video, audio "
                    "or an ending of up to 16 characters with its dot, such "
                    "as .pdf."
                )
        # For Discord, `.PDF` and `.pdf` are the same.
        if len(set(map(str.lower, self.file_types))) < len(self.file_types):
            raise ValueError("file_types has the same one twice.")

    @override
    def draw(self, name: str) -> models.Component:
        return models.FileUpload(
            custom_id=name,
            min_values=int(self.required),
            max_values=self.max_files,
            required=self.required,
            file_types=tuple(self.file_types),
        )

    @override
    def read(
        self, part: models.FormPart, found: models.Resolved
    ) -> Sequence[models.Attachment]:
        files = menus.find_picked(part.values, found.attachments)
        if len(files) < len(part.values):
            raise self.refuse("lost a file. Please try again.")
        if self.required and not files:
            raise self.refuse("needs a file.")
        if len(files) > self.max_files:
            raise self.refuse(f"takes up to {self.max_files} files.")
        return files


def check_text(
    what: str, text: str, limit: int, *, needed: bool = False
) -> None:
    """Refuses a text that is too long or missing.

    Raises:
        ValueError: The text says how long it is.
    """
    if needed and not text:
        raise ValueError(f"The {what} is empty. Discord needs one.")
    if len(text) > limit:
        raise ValueError(
            f"The {what} has {len(text)} characters, but Discord allows "
            f"{limit}. Make it shorter."
        )
