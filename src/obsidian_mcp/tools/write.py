"""Obsidian tools that change the vault. Not registered in read-only mode."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr

from ..cli import ObsidianCLI
from ..content import NoteWriter
from ..errors import ObsidianError, OutcomeUnknown
from ..output import parse_json
from ..paths import extension, file_name, file_path, note_path, parent, vault_path
from .common import DESTRUCTIVE, WRITE, Content, Heading, Path

PropertyName = Annotated[str, Field(min_length=1, description="Property name")]
PropertyValue = StrictBool | StrictInt | StrictFloat | StrictStr | list[StrictStr]


def property_args(value: Any, kind: str | None) -> tuple[str, str]:
    """CLI value and type for a typed value. The CLI turns invalid checkboxes into false."""
    if isinstance(value, bool):
        implied, text = "checkbox", "true" if value else "false"
    elif isinstance(value, int | float):
        implied, text = "number", json.dumps(value)
    elif isinstance(value, list):
        implied, text = "list", json.dumps(value, ensure_ascii=False)
    else:
        implied, text = kind or "text", value
    if isinstance(value, str) and implied not in ("text", "date", "datetime"):
        raise ObsidianError("A string value needs type text, date or datetime.")
    if kind and kind != implied:
        raise ObsidianError(f"The value given is a {implied}, not a {kind}.")
    if text in ("NaN", "Infinity", "-Infinity"):
        raise ObsidianError("The number must be finite.")
    return text, implied


def register(mcp: MCPServer, cli: ObsidianCLI) -> None:
    notes = NoteWriter(cli)

    @mcp.tool(annotations=DESTRUCTIVE)
    def create_note(
        path: Path,
        content: Content = "",
        template: Annotated[
            str | None,
            Field(min_length=1, description="Template name from list_templates; excludes content"),
        ] = None,
        overwrite: Annotated[
            bool, Field(description="Replace the note if it already exists")
        ] = False,
    ) -> dict[str, Any]:
        """Create a Markdown note. Refuses to replace an existing one unless overwrite is true."""
        path = note_path(path)
        if template is None:
            return {"path": path, "result": notes.create(path, content, overwrite)}
        if content or overwrite:
            raise ObsidianError(
                "template cannot be combined with content or overwrite. Create the note, then use "
                "append_to_note."
            )
        notes.create_from_template(path, template)
        return {"path": path, "result": "created"}

    @mcp.tool(annotations=WRITE)
    def append_to_note(path: Path, content: Content, heading: Heading = None) -> dict[str, Any]:
        """Add text on a new line at the end of a note, or at the end of a heading's section."""
        path = note_path(path)
        notes.append(path, content, heading)
        return {"path": path, "result": "appended"}

    @mcp.tool(annotations=WRITE)
    def prepend_to_note(path: Path, content: Content, heading: Heading = None) -> dict[str, Any]:
        """Add text at the start of a note, after its properties, or at the start of a section."""
        path = note_path(path)
        notes.prepend(path, content, heading)
        return {"path": path, "result": "prepended"}

    @mcp.tool(annotations=DESTRUCTIVE)
    def set_property(
        path: Path,
        name: PropertyName,
        value: PropertyValue,
        type: Annotated[
            Literal["text", "list", "number", "checkbox", "date", "datetime"] | None,
            Field(description="Only needed for date (YYYY-MM-DD) and datetime strings"),
        ] = None,
    ) -> dict[str, Any]:
        """Set one property of a note, replacing its current value."""
        path = file_path(path)
        text, kind = property_args(value, type)
        with cli.write_lock:
            answer = cli.write(
                "property:set", f"path={path}", f"name={name}", f"value={text}", f"type={kind}"
            )
        if not answer.startswith("Set "):
            raise OutcomeUnknown("Unexpected answer from the CLI; check get_properties.")
        return {"path": path, "name": name, "value": value, "type": kind}

    @mcp.tool(annotations=DESTRUCTIVE)
    def remove_property(path: Path, name: PropertyName) -> dict[str, Any]:
        """Remove one property from a note."""
        path = file_path(path)
        with cli.write_lock:
            current = parse_json(cli.run("properties", f"path={path}", "format=json"), {})
            if name not in current:
                raise ObsidianError(f'The note has no property "{name}".')
            cli.write("property:remove", f"path={path}", f"name={name}")
        return {"path": path, "removed": name}

    @mcp.tool(annotations=DESTRUCTIVE)
    def set_task_status(
        path: Path,
        line: Annotated[int, Field(ge=1, description="Line number from list_tasks")],
        status: Annotated[str, Field(description="done, todo, or one custom status character")],
    ) -> dict[str, Any]:
        """Change the checkbox status of the task on a given line."""
        path = file_path(path)
        if status not in ("done", "todo") and len(status) != 1:
            raise ObsidianError("status must be done, todo, or a single character.")
        flag = status if status in ("done", "todo") else f"status={status}"
        with cli.write_lock:
            answer = cli.write("task", f"path={path}", f"line={line}", flag)
        return {"path": path, "line": line, "result": answer}

    @mcp.tool(annotations=WRITE)
    def append_to_daily_note(content: Content) -> dict[str, Any]:
        """Add text to the end of today's daily note, creating the note if needed."""
        return {"path": notes.append_daily(content), "result": "appended"}

    @mcp.tool(annotations=DESTRUCTIVE)
    def move_note(
        path: Path,
        destination: Annotated[
            str, Field(description="New full path with the same extension, e.g. Archive/Note.md")
        ],
    ) -> dict[str, Any]:
        """Move a file to an existing folder, optionally renaming it. Never overwrites.

        Obsidian updates links to it if that option is on in the vault settings.
        """
        path = file_path(path)
        destination = file_path(destination, "destination")
        if extension(path) != extension(destination):
            raise ObsidianError("destination must keep the file extension.")
        with cli.write_lock:
            notes.require_file(path)
            notes.require_folder(parent(destination))
            if path.casefold() != destination.casefold():
                notes.require_free(destination)
            cli.write("move", f"path={path}", f"to={destination}")
            if notes.size(destination) is None:
                raise OutcomeUnknown("The file was not found at the destination; list the folder.")
        return {"path": destination, "moved_from": path}

    @mcp.tool(annotations=DESTRUCTIVE)
    def rename_note(
        path: Path,
        new_name: Annotated[str, Field(description="New file name, extension optional")],
    ) -> dict[str, Any]:
        """Rename a file in its folder. Never overwrites.

        Obsidian updates links to it if that option is on in the vault settings.
        """
        path = file_path(path)
        suffix = ".excalidraw.md" if path.endswith(".excalidraw.md") else extension(path)
        name = file_name(new_name).removesuffix(suffix) + suffix
        folder = parent(path)
        target = vault_path(f"{folder}/{name}" if folder else name, "new_name")
        with cli.write_lock:
            notes.require_file(path)
            if path.casefold() != target.casefold():
                notes.require_free(target)
            cli.write("rename", f"path={path}", f"name={name}")
            if notes.size(target) is None:
                raise OutcomeUnknown("The renamed file was not found; list the folder.")
        return {"path": target, "renamed_from": path}

    @mcp.tool(annotations=DESTRUCTIVE)
    def trash_note(path: Path) -> dict[str, Any]:
        """Move a file to the trash. Permanent deletion is not available."""
        path = file_path(path)
        notes.trash(path)
        return {"path": path, "result": "moved to trash"}
