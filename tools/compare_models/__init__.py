"""Compares the classes of Phobos with what Discord says.

People write `phobos.models` by hand. This script is why that is safe:
it reads Discord's documentation and its API description, and reports
every missing field, wrong type and forgotten object.

    uv run python tools/compare_models --docs FOLDER --api FOLDER

Both folders are clones, of `discord-api-docs` and `discord-api-spec`.
`tools/discord_objects.toml` says which class stands for which object,
and explains its own form at the top. Nothing here is part of the
package that people install.
"""
