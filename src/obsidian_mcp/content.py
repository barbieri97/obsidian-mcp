"""Faithful writing of note text through the CLI.

Text is sent with real line breaks plus the CLI's "raw" flag, so backslashes (LaTeX, code) are
kept as typed. Long text is sent in parts and read back, because an argument is limited to
4095 bytes.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from .cli import MAX_ARG_BYTES, ObsidianCLI
from .errors import ObsidianError, OutcomeUnknown
from .paths import extension, parent

CHUNK_BYTES = MAX_ARG_BYTES - len("content=")
MAX_CONTENT_BYTES = 400_000


def split_text(text: str, limit: int = CHUNK_BYTES) -> list[str]:
    """Split by UTF-8 size, preferring line ends, without breaking characters or CRLF pairs."""
    data = text.encode("utf-8")
    parts: list[str] = []
    start = 0
    while len(data) - start > limit:
        end = start + limit
        newline = data.rfind(b"\n", start, end)
        if newline > start:
            end = newline + 1
        else:
            while data[end] & 0xC0 == 0x80:
                end -= 1
            if data[end - 1 : end + 1] == b"\r\n":
                end -= 1
        parts.append(data[start:end].decode("utf-8"))
        start = end
    parts.append(data[start:].decode("utf-8"))
    return parts


def _inserted(before: str, text: str, after: str) -> bool:
    """Whether after is before plus text and one line break, wherever the insertion was."""
    index = after.find(text)
    while index >= 0:
        if after[:index] + after[index + len(text) + 1 :] == before:
            return True
        index = after.find(text, index + 1)
    return False


class NoteWriter:
    def __init__(self, cli: ObsidianCLI) -> None:
        self.cli = cli

    # --- inspection -----------------------------------------------------------------------

    def size(self, path: str) -> int | None:
        """File size in bytes, or None if it does not exist."""
        try:
            text = self.cli.run("file", f"path={path}")
        except OutcomeUnknown:
            raise
        except ObsidianError as exc:
            if "not found" in str(exc):
                return None
            raise
        match = re.search(r"^size\t(\d+)\s*$", text, re.MULTILINE)
        if not match:
            raise ObsidianError("The Obsidian CLI returned an unexpected format.")
        return int(match[1])

    def require_file(self, path: str) -> int:
        size = self.size(path)
        if size is None:
            raise ObsidianError(f'File "{path}" not found.')
        return size

    def require_folder(self, folder: str | None) -> None:
        if folder:
            self.cli.run("folder", f"path={folder}")

    def require_free(self, path: str) -> None:
        """Refuse an occupied path, also when only letter case differs."""
        folder = parent(path)
        listing = self.cli.run("files", *([f"folder={folder}"] if folder else []))
        for existing in listing.splitlines():
            if existing.casefold() == path.casefold():
                raise ObsidianError(f'"{existing}" already exists; nothing was changed.')

    def read(self, path: str) -> str:
        """Exact text of a note."""
        text = self.cli.run("read", f"path={path}", ambiguous_error=True)
        suspicious = text.startswith("Error:") or not text
        if not suspicious and not text.endswith("\n"):
            raise ObsidianError("The Obsidian CLI returned incomplete output.")
        # The CLI adds a final line break when the note has none, and reports errors as text.
        size = self.require_file(path)
        if len(text.encode("utf-8")) == size + 1:
            text = text[:-1]
        elif suspicious and len(text.encode("utf-8")) != size:
            raise ObsidianError("The note could not be read; try again.")
        return text

    # --- writing --------------------------------------------------------------------------

    def _flags(self, command: str, text: str) -> list[str]:
        if self.cli.supports_raw(command):
            return ["raw"]
        if "\\" in text:
            raise ObsidianError(
                "This Obsidian version has no 'raw' option, so backslashes (LaTeX, code) would be "
                "corrupted. Nothing was written. Update Obsidian."
            )
        return []

    def check_text(self, text: str) -> None:
        try:
            size = len(text.encode("utf-8"))
        except UnicodeEncodeError:
            raise ObsidianError("The text contains invalid Unicode (lone surrogates).") from None
        if "\x00" in text:
            raise ObsidianError("NUL characters are not allowed.")
        if size > MAX_CONTENT_BYTES:
            raise ObsidianError(f"The text has {size} bytes; the limit is {MAX_CONTENT_BYTES}.")

    def _verify(self, path: str, expected: str, action: str) -> None:
        if self.read(path) != expected:
            raise OutcomeUnknown(
                f'{action} "{path}", but the text read back differs from what was sent (another '
                "program may have edited it). Read the note before writing again."
            )

    def _created_path(self, answer: str, path: str) -> None:
        match = re.search(r"^(?:Created|Overwrote): (.+)$", answer, re.MULTILINE)
        if not match:
            raise OutcomeUnknown("Unexpected answer from the CLI; read the note before retrying.")
        if match[1].strip() != path:
            raise OutcomeUnknown(
                f'The path was taken meanwhile, so Obsidian created "{match[1].strip()}" instead.'
            )

    def _create(self, path: str, text: str, *flags: str) -> None:
        """Create a note, in parts when needed, and check the result."""
        parts = split_text(text)
        raw = self._flags("create", text)
        extra = self._flags("append", text) if len(parts) > 1 else []
        self._created_path(
            self.cli.write("create", f"path={path}", f"content={parts[0]}", *raw, *flags), path
        )
        self._send_rest(path, parts[1:], extra, len(parts))
        self._verify(path, text, "Wrote")

    def _send_rest(self, path: str, parts: list[str], raw: list[str], total: int) -> None:
        """Send the remaining parts at the end of the note."""
        for number, part in enumerate(parts, start=total - len(parts) + 1):
            try:
                self.cli.write("append", f"path={path}", f"content={part}", "inline", *raw)
            except ObsidianError as exc:
                raise OutcomeUnknown(
                    f'Only part of the text was written to "{path}": part {number} of {total} '
                    f"failed or is uncertain. Read the note before continuing. Cause: {exc}"
                ) from None

    def create(self, path: str, text: str, overwrite: bool) -> str:
        self.check_text(text)
        with self.cli.write_lock:
            exists = self.size(path) is not None
            if not exists:
                self.require_free(path)
                self._create(path, text)
                return "created"
            if not overwrite:
                raise ObsidianError(
                    f'"{path}" already exists; nothing was changed. Pass overwrite=true to replace.'
                )
            if len(split_text(text)) == 1:
                self._create(path, text, "overwrite")
                return "overwritten"
            self._replace_long(path, text)
            return "overwritten"

    def _replace_long(self, path: str, text: str) -> None:
        """Write a temporary note first, so a failure never leaves the original half replaced."""
        self.require_trash()
        name = path.rpartition("/")[2]
        temporary = path.removesuffix(extension(path)) + f" (tmp {uuid.uuid4().hex[:8]}).md"
        try:
            self._create(temporary, text)
        except ObsidianError as exc:
            raise OutcomeUnknown(
                f'The original was not changed. A partial copy may be in "{temporary}". '
                f"Cause: {exc}"
            ) from None
        self.trash(path)
        try:
            self.cli.write("rename", f"path={temporary}", f"name={name}")
        except ObsidianError as exc:
            raise OutcomeUnknown(
                f'The original is in the trash and the new text is in "{temporary}"; renaming it '
                f"failed. Cause: {exc}"
            ) from None
        self._verify(path, text, "Replaced")

    def create_from_template(self, path: str, template: str) -> None:
        with self.cli.write_lock:
            self.require_free(path)
            self._created_path(
                self.cli.write("create", f"path={path}", f"template={template}"), path
            )

    def append(self, path: str, text: str, heading: str | None) -> None:
        self._insert("append", path, text, heading)

    def prepend(self, path: str, text: str, heading: str | None) -> None:
        self._insert("prepend", path, text, heading)

    def _insert(self, command: str, path: str, text: str, heading: str | None) -> None:
        self.check_text(text)
        if not text:
            raise ObsidianError("content is empty.")
        parts = split_text(text)
        if heading and len(parts) > 1:
            # Under a heading the CLI places text relative to blank lines and subheadings, so
            # several parts could end up out of place.
            raise ObsidianError(
                f"With heading, content is limited to {CHUNK_BYTES} bytes per call. Nothing was "
                "written. Split it into smaller calls."
            )
        with self.cli.write_lock:
            before = self.read(path)
            raw = self._flags(command, text)
            target = [f"path={path}"]
            if heading:
                answer = self.cli.write(
                    command, *target, f"heading={heading}", f"content={text}", *raw
                )
                self._confirm(answer, path)
                if text not in self.read(path):
                    raise OutcomeUnknown("The inserted text was not found on reading back.")
                return
            if command == "append":
                answer = self.cli.write(command, *target, f"content={parts[0]}", *raw)
                self._confirm(answer, path)
                self._send_rest(path, parts[1:], raw, len(parts))
                self._verify(path, f"{before}\n{text}", "Appended to")
                return
            # Prepending goes backwards: the last part first, each next one before it.
            answer = self.cli.write(command, *target, f"content={parts[-1]}", *raw)
            self._confirm(answer, path)
            for number, part in enumerate(reversed(parts[:-1]), start=2):
                try:
                    self.cli.write(command, *target, f"content={part}", "inline", *raw)
                except ObsidianError as exc:
                    raise OutcomeUnknown(
                        f'Only the end of the text was written to "{path}": step {number} of '
                        f"{len(parts)} failed or is uncertain. Read the note before continuing. "
                        f"Cause: {exc}"
                    ) from None
            if not _inserted(before, text, self.read(path)):
                raise OutcomeUnknown(
                    f'Prepended to "{path}", but the text read back is not as expected. Read the '
                    "note before writing again."
                )

    @staticmethod
    def _confirm(answer: str, path: str) -> None:
        if path not in answer:
            raise OutcomeUnknown("Unexpected answer from the CLI; read the note before retrying.")

    def append_daily(self, text: str) -> str:
        self.check_text(text)
        if not text:
            raise ObsidianError("content is empty.")
        parts = split_text(text)
        with self.cli.write_lock:
            raw = self._flags("daily:append", text)
            path = self.cli.run("daily:path").strip()
            answer = self.cli.write("daily:append", f"content={parts[0]}", *raw)
            self._confirm(answer, path)
            if len(parts) > 1:
                self._send_rest(path, parts[1:], self._flags("append", text), len(parts))
            if not self.read(path).endswith(text):
                raise OutcomeUnknown(f'The text was not found at the end of "{path}"; read it.')
        return path

    # --- vault settings -------------------------------------------------------------------

    def settings(self, name: str) -> dict | None:
        """A settings file under .obsidian: {} if absent, None if unreadable.

        The CLI offers no way to read these preferences, so the file is read directly.
        """
        root = Path(self.cli.run("vault", "info=path").strip())
        try:
            data = json.loads((root / ".obsidian" / name).read_text("utf-8"))
        except FileNotFoundError:
            return {} if root.is_dir() else None
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    # --- trash ----------------------------------------------------------------------------

    def require_trash(self) -> None:
        """Refuse when the vault is set to delete files permanently."""
        settings = self.settings("app.json")
        option = None if settings is None else settings.get("trashOption", "system")
        if option not in ("system", "local"):
            raise ObsidianError(
                "Refused: this vault deletes files permanently, or its setting could not be read. "
                "In Obsidian, set Files and links > Deleted files to a trash option."
            )

    def trash(self, path: str) -> None:
        with self.cli.write_lock:
            self.require_file(path)
            self.require_trash()
            answer = self.cli.write("delete", f"path={path}")
            if not answer.startswith("Moved to trash"):
                raise OutcomeUnknown("Obsidian did not confirm moving the file to the trash.")
