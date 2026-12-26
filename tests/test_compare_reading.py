"""The comparison understands how Discord writes its documentation."""

import pytest

from compare_models import documentation
from compare_models import pages
from compare_models import shapes
from compare_models import wording

KIND = shapes.Kind
CAT = shapes.Reference("docs:cat.mdx#Cat Structure")
COLOR = shapes.Choice("docs:cat.mdx#Colors")


def plain(kind: shapes.Kind) -> shapes.Plain:
    return shapes.Plain(kind)


def find(target: str) -> shapes.Shape | None:
    """Follows the two links that the tests use."""
    return {"/cat#cat": CAT, "cat object": CAT, "/cat#colors": COLOR}.get(
        target
    )


@pytest.mark.parametrize(
    ("words", "shape"),
    [
        ("string", plain(KIND.TEXT)),
        ("an integer", plain(KIND.INTEGER)),
        ("snowflake \\[1\\]", plain(KIND.ID)),
        ("ISO8601 timestamp", plain(KIND.TIME)),
        ("cat object", CAT),
        ("a [cat](/cat#cat) object", CAT),
        (
            "partial [cat](/cat#cat) object",
            shapes.Reference(CAT.address, is_partial=True),
        ),
        ("array of [cat](/cat#cat) objects", shapes.Many(CAT)),
        ("array of [cat](/cat#cat) object ids", shapes.Many(plain(KIND.ID))),
        (
            "array of two integers (first, last)",
            shapes.Many(plain(KIND.INTEGER), count=2),
        ),
        (
            "Map of Snowflakes to [cat](/cat#cat) objects",
            shapes.Table(CAT, plain(KIND.ID)),
        ),
        (
            "integer or string",
            shapes.OneOf((plain(KIND.INTEGER), plain(KIND.TEXT))),
        ),
        ("mixed (matches the other field)", plain(KIND.ANYTHING)),
        ("a few cats", shapes.Unread("few cats")),
        ("array", shapes.Many(shapes.Unread("array"))),
        ("[dog](/dog#dog) object", shapes.Unread("dog object")),
    ],
)
def test_a_type_is_read(words, shape) -> None:
    assert wording.read("friend", words, "", find) == shape


@pytest.mark.parametrize(
    ("name", "words", "description", "shape"),
    [
        ("color", "integer", "the [color](/cat#colors)", COLOR),
        (
            "color",
            "string",
            "the [color](/cat#colors)",
            shapes.Choice(COLOR.address, as_text=True),
        ),
        ("cat", "integer", "legs of a [cat](/cat#cat)", plain(KIND.INTEGER)),
        ("type", "integer", "`4` for a cat", shapes.Fixed(4)),
        ("at", "integer", "Unix time (in seconds)", plain(KIND.SECONDS)),
        ("at", "integer", "Unix time in milliseconds", plain(KIND.INTEGER)),
        ("at", "string", "an ISO8601 timestamp", plain(KIND.TIME)),
        ("app_permissions", "string", "bits", plain(KIND.PERMISSIONS)),
        ("cat", "object", "a [cat](/cat#cat)", CAT),
    ],
)
def test_the_description_explains_a_type(
    name, words, description, shape
) -> None:
    assert wording.read(name, words, description, find) == shape


def test_a_question_mark_means_optional_or_null(tmp_path) -> None:
    page = tmp_path / "developers" / "topics" / "cat.mdx"
    page.parent.mkdir(parents=True)
    page.write_text("""
###### Cat Structure

| Field  | Type      | Description |
|--------|-----------|-------------|
| both?  | ?string   | a           |
| absent? \\* | string | b         |
| null   | ?string   | c           |
| none   | string    | d \\| e    |
""")

    discord = documentation.read(tmp_path)

    cat = discord.structure("docs:topics/cat.mdx#Cat Structure")
    assert cat is not None
    assert [(f.name, f.is_optional, f.is_nullable) for f in cat.fields] == [
        ("both", True, True),
        ("absent", True, False),
        ("null", False, True),
        ("none", False, False),
    ]


def test_a_table_belongs_to_the_heading_above_it() -> None:
    page = pages.read(
        "cat",
        """
## Cat

```md
## Not a heading
| Not | A table |
|-----|---------|
| x   | y       |
```

### Paws

| Paw | Toes |
|-----|------|
| 1   | 5    |

## Dog
""",
    )

    (table,) = page.tables
    assert page.headings[table.heading].path[-1] == "Paws"
    assert [t.columns for t in page.tables_at("cat")] == [("paw", "toes")]
    assert not list(page.tables_at("dog"))
