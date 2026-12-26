"""Read-only Obsidian tools."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from pydantic import Field

from ..cli import ObsidianCLI
from ..content import NoteWriter
from ..errors import ObsidianError
from ..output import page, parse_json, parse_lines, text_page, with_int
from ..paths import file_path, folder_path
from .common import READ, Folder, Limit, Offset, Path

Query = Annotated[str, Field(min_length=1, description="Text in Obsidian search syntax")]
StartLine = Annotated[int, Field(ge=1, description="First line, counted from 1")]
MaxLines = Annotated[int, Field(ge=1, le=2000, description="Maximum lines to return")]


def register(mcp: MCPServer, cli: ObsidianCLI) -> None:
    notes = NoteWriter(cli)

    def search(command: str, query: str, folder: str | None, case: bool) -> list[Any]:
        args = [command, f"query={query}", "format=json"]
        if folder := folder_path(folder):
            notes.require_folder(folder)
            args.append(f"path={folder}")
        if case:
            args.append("case")
        return parse_json(cli.run(*args), [])

    def read_text(path: str, start_line: int, max_lines: int) -> dict[str, Any]:
        text = notes.read(path)
        if "\x00" in text or "\ufffd" in text[:2000]:
            raise ObsidianError("This is not a text file.")
        return {"path": path, **text_page(text, start_line, max_lines)}

    @mcp.tool(annotations=READ)
    def search_notes(
        query: Query,
        folder: Folder = None,
        case_sensitive: bool = False,
        limit: Limit = 50,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """Search the vault and return the paths of matching files."""
        return page(search("search", query, folder, case_sensitive), limit, offset)

    @mcp.tool(annotations=READ)
    def search_notes_context(
        query: Query,
        folder: Folder = None,
        case_sensitive: bool = False,
        limit: Limit = 20,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """Search the vault and return matching files with the matching lines and line numbers."""
        return page(search("search:context", query, folder, case_sensitive), limit, offset)

    @mcp.tool(annotations=READ)
    def read_note(path: Path, start_line: StartLine = 1, max_lines: MaxLines = 500) -> dict:
        """Read a text file from the vault. Long notes come in parts: continue at next_line."""
        return read_text(file_path(path), start_line, max_lines)

    @mcp.tool(annotations=READ)
    def list_files(
        folder: Folder = None,
        extension: Annotated[str | None, Field(description="Filter, e.g. md or pdf")] = None,
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """List files in the vault or in one folder, including subfolders."""
        args = ["files"]
        if folder := folder_path(folder):
            notes.require_folder(folder)
            args.append(f"folder={folder}")
        if extension:
            args.append(f"ext={extension.lstrip('.')}")
        return page(parse_lines(cli.run(*args)), limit, offset)

    @mcp.tool(annotations=READ)
    def list_folders(folder: Folder = None, limit: Limit = 100, offset: Offset = 0) -> dict:
        """List folders in the vault or under one folder."""
        args = ["folders"]
        if folder := folder_path(folder):
            notes.require_folder(folder)
            args.append(f"folder={folder}")
        return page(parse_lines(cli.run(*args)), limit, offset)

    @mcp.tool(annotations=READ)
    def get_outline(path: Path, limit: Limit = 200, offset: Offset = 0) -> dict[str, Any]:
        """List the headings of a note with level and line number."""
        out = cli.run("outline", f"path={file_path(path)}", "format=json")
        return page(parse_json(out, []), limit, offset)

    @mcp.tool(annotations=READ)
    def get_backlinks(path: Path, limit: Limit = 100, offset: Offset = 0) -> dict[str, Any]:
        """List the files that link to a file, with link counts."""
        out = cli.run("backlinks", f"path={file_path(path)}", "counts", "format=json")
        return page(with_int(parse_json(out, []), "count"), limit, offset)

    @mcp.tool(annotations=READ)
    def get_links(path: Path, limit: Limit = 100, offset: Offset = 0) -> dict[str, Any]:
        """List the links going out of a note; resolved=false means the target does not exist."""
        mark = " (unresolved)"
        rows = [
            {"target": line.removesuffix(mark), "resolved": not line.endswith(mark)}
            for line in parse_lines(cli.run("links", f"path={file_path(path)}"))
        ]
        return page(rows, limit, offset)

    @mcp.tool(annotations=READ)
    def list_unresolved_links(limit: Limit = 100, offset: Offset = 0) -> dict[str, Any]:
        """List links in the vault whose target does not exist, with the notes that contain them."""
        out = cli.run("unresolved", "counts", "verbose", "format=json")
        return page(with_int(parse_json(out, []), "count"), limit, offset)

    @mcp.tool(annotations=READ)
    def list_orphans(limit: Limit = 100, offset: Offset = 0) -> dict[str, Any]:
        """List notes that no other note links to."""
        return page(parse_lines(cli.run("orphans")), limit, offset)

    @mcp.tool(annotations=READ)
    def list_tags(
        path: Annotated[
            str | None, Field(description="Only tags of this note; omit for the vault")
        ] = None,
        sort: Literal["name", "count"] = "name",
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """List tags with counts, for the vault or for one note."""
        args = ["tags", "counts", "format=json"]
        if path is not None:
            args.append(f"path={file_path(path)}")
        if sort == "count":
            args.append("sort=count")
        return page(with_int(parse_json(cli.run(*args), []), "count"), limit, offset)

    @mcp.tool(annotations=READ)
    def get_properties(
        path: Annotated[
            str | None, Field(description="Note to read; omit to list the vault's properties")
        ] = None,
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """Read the properties (frontmatter) of a note, or list all property names in the vault."""
        if path is None:
            out = cli.run("properties", "counts", "format=json")
            return page(parse_json(out, []), limit, offset)
        path = file_path(path)
        out = cli.run("properties", f"path={path}", "format=json")
        return {"path": path, "properties": parse_json(out, {})}

    @mcp.tool(annotations=READ)
    def list_tasks(
        path: Annotated[
            str | None, Field(description="Only tasks of this note; omit for the vault")
        ] = None,
        status: Annotated[
            str | None, Field(description="todo, done, or one custom status character")
        ] = None,
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> dict[str, Any]:
        """List checkbox tasks with file, line number and status character."""
        args = ["tasks", "verbose", "format=json"]
        if path is not None:
            args.append(f"path={file_path(path)}")
        if status in ("todo", "done"):
            args.append(status)
        elif status is not None:
            if len(status) != 1:
                raise ObsidianError("status must be todo, done, or a single character.")
            args.append(f"status={status}")
        return page(with_int(parse_json(cli.run(*args), []), "line"), limit, offset)

    @mcp.tool(annotations=READ)
    def list_templates(limit: Limit = 100, offset: Offset = 0) -> dict[str, Any]:
        """List the templates that create_note can use."""
        return page(parse_lines(cli.run("templates")), limit, offset)

    @mcp.tool(annotations=READ)
    def read_daily_note(start_line: StartLine = 1, max_lines: MaxLines = 500) -> dict[str, Any]:
        """Read today's daily note. exists=false means it was not created yet."""
        # daily:read is avoided on purpose: it creates the note when it is missing.
        path = cli.run("daily:path").strip()
        if notes.size(path) is None:
            return {"path": path, "exists": False}
        return {"exists": True, **read_text(path, start_line, max_lines)}
