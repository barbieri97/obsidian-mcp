"""Validation of vault-relative paths."""

from __future__ import annotations

import re
import sys

from .errors import ObsidianError

# On Windows these are invalid in names, and ":" would address an alternate data stream.
_FORBIDDEN = re.compile(
    r'[\x00-\x1f\x7f<>:"|?*]' if sys.platform == "win32" else r"[\x00-\x1f\x7f]"
)


def vault_path(value: str, what: str = "path") -> str:
    """Return a normalized vault-relative path, or refuse it."""
    path = value.strip().replace("\\", "/")
    if not path:
        raise ObsidianError(f"{what} is empty; give a path relative to the vault root.")
    if path.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", path):
        raise ObsidianError(f"{what} must be relative to the vault root, not absolute.")
    if _FORBIDDEN.search(path):
        raise ObsidianError(f"{what} contains a character not allowed in file names.")
    segments = path.removesuffix("/").split("/")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise ObsidianError(f"{what} must not contain '.', '..' or empty segments.")
        if segment.startswith("."):
            raise ObsidianError(f"{what} points to a hidden item (such as .obsidian); refused.")
        if segment != segment.strip() or segment.endswith("."):
            raise ObsidianError(f"{what} has a segment with outer spaces or a trailing dot.")
    return "/".join(segments)


def file_path(value: str, what: str = "path") -> str:
    path = vault_path(value, what)
    if value.strip().endswith(("/", "\\")):
        raise ObsidianError(f"{what} must be a file, not a folder.")
    if not extension(path):
        raise ObsidianError(f"{what} must include the file extension, for example Notes/Idea.md.")
    return path


def note_path(value: str, what: str = "path") -> str:
    path = file_path(value, what)
    if extension(path).lower() != ".md":
        raise ObsidianError(f"{what} must end in .md; the CLI only writes Markdown notes.")
    if is_drawing(path):
        raise ObsidianError(f"{what} is an Excalidraw drawing; use the excalidraw_* tools.")
    return path


def drawing_path(value: str, what: str = "path") -> str:
    path = file_path(value, what)
    if not path.lower().endswith((".md", ".excalidraw")):
        raise ObsidianError(f"{what} must be a drawing, usually ending in .excalidraw.md.")
    return path


def is_drawing(path: str) -> bool:
    return path.lower().endswith((".excalidraw.md", ".excalidraw"))


def folder_path(value: str | None, what: str = "folder") -> str | None:
    if value is None or value.strip() in ("", "/"):
        return None
    return vault_path(value, what)


def file_name(value: str, what: str = "new_name") -> str:
    if "/" in value or "\\" in value:
        raise ObsidianError(f"{what} must be a name only; use move_note to change folders.")
    return vault_path(value, what)


def parent(path: str) -> str | None:
    return path.rpartition("/")[0] or None


def extension(path: str) -> str:
    name = path.rpartition("/")[2]
    dot = name.rfind(".")
    return name[dot:] if dot > 0 else ""
