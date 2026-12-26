"""The only place that executes the Obsidian CLI.

Facts observed with Obsidian 1.16.2 on Windows, which shape this module:
- failures exit with code 0 and print "Error: ..." (or "Vault not found.") to stdout;
- an argument above 4095 UTF-8 bytes makes the launcher print nothing and exit with code 0;
- unknown parameters are ignored silently;
- right after a vault opens, valid commands answer 'Command "x" not found' for a moment.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import threading
import time
from collections.abc import Sequence

from .config import Config, find_cli
from .errors import CommandNotFound, ObsidianError, OutcomeUnknown

log = logging.getLogger("obsidian_mcp")

MAX_ARG_BYTES = 4095
READY_WAIT = 6.0

_ABSOLUTE = re.compile(r"""'(?:[A-Za-z]:[\\/]|/)[^'\n]*'""")
_EMPTY = re.compile(r"^No [^\n]+ found\.$")


def arg_bytes(arg: str) -> int:
    return len(arg.encode("utf-8"))


class ObsidianCLI:
    def __init__(self, config: Config, command: Sequence[str] | None = None) -> None:
        self.config = config
        self._command = list(command) if command else None
        self._raw_support: dict[str, bool] = {}
        self._ready: set[str] = set()
        self.write_lock = threading.RLock()

    def _launcher(self) -> list[str]:
        if self._command is None:
            found = find_cli(self.config)
            if not found:
                raise ObsidianError(
                    "Obsidian CLI not found. Enable it in Obsidian (Settings > General > Command "
                    "line interface) or set OBSIDIAN_CLI to its path (Obsidian.com on Windows)."
                )
            self._command = [found]
        return self._command

    def _execute(self, args: Sequence[str]) -> str:
        """Run one CLI command and return its stdout, untouched."""
        argv = [f"vault={self.config.vault}", *args]
        for arg in argv:
            if "\x00" in arg:
                raise ObsidianError("NUL characters are not allowed.")
            try:
                size = arg_bytes(arg)
            except UnicodeEncodeError:
                raise ObsidianError(
                    "The text contains invalid Unicode (lone surrogates)."
                ) from None
            if size > MAX_ARG_BYTES:
                raise ObsidianError(
                    f"An argument has {size} bytes; the Obsidian CLI accepts {MAX_ARG_BYTES}."
                )
        started = time.monotonic()
        try:
            done = subprocess.run(
                [*self._launcher(), *argv],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=self.config.timeout,
                check=False,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
        except subprocess.TimeoutExpired:
            log.warning("%s timed out after %.0fs", args[0], self.config.timeout)
            raise OutcomeUnknown(
                f"Obsidian did not answer within {self.config.timeout:.0f}s. If this was a write, "
                "it may have happened: read the target before trying again."
            ) from None
        except OSError as exc:
            log.error("cannot start the CLI: %s", type(exc).__name__)
            raise ObsidianError(
                f"Could not start the Obsidian CLI ({type(exc).__name__}). Check OBSIDIAN_CLI."
            ) from None
        out = done.stdout.decode("utf-8", "replace")
        # Names of commands and sizes only: never arguments or output.
        log.info(
            "%s exit=%d bytes=%d ms=%.0f",
            args[0],
            done.returncode,
            len(done.stdout),
            (time.monotonic() - started) * 1000,
        )
        if done.returncode != 0:
            raise OutcomeUnknown(
                f"The Obsidian CLI exited with code {done.returncode}. Check that Obsidian is "
                "running. If this was a write, read the target before trying again."
            )
        return out

    def run(self, *args: str, ambiguous_error: bool = False) -> str:
        """Run a command, wait for a vault that is still loading, and raise on reported errors.

        With ambiguous_error, output starting with "Error:" is returned: it may be note text.
        """
        namespace = args[0].partition(":")[0] if args[0].startswith("obsidian-") else "core"
        deadline = time.monotonic() + READY_WAIT
        while True:
            out = self._execute(args)
            text = out.strip()
            if text == "Vault not found.":
                raise ObsidianError(
                    "Vault not found. Check OBSIDIAN_VAULT (exact name or ID) in the server "
                    "configuration."
                )
            missing = text.startswith(f'Error: Command "{args[0]}" not found')
            if not missing:
                self._ready.add(namespace)
                break
            # The command never ran, so repeating it is safe even for writes.
            if namespace in self._ready or time.monotonic() >= deadline:
                self._ready.discard(namespace)
                raise CommandNotFound(f"This Obsidian does not offer the command {args[0]}.")
            time.sleep(0.5)
        if text.startswith("Error:") and not ambiguous_error:
            raise ObsidianError(clean_error(text))
        return out

    def write(self, *args: str) -> str:
        """Run a command that changes the vault. Silence is not success."""
        out = self.run(*args)
        if not out.strip():
            raise OutcomeUnknown(
                "The Obsidian CLI printed no confirmation, so the result is unknown. Read the "
                "target before trying again."
            )
        return out.strip()

    def supports_raw(self, command: str) -> bool:
        """Whether this version can keep backslashes as typed (unknown flags are ignored)."""
        if command not in self._raw_support:
            text = self.run("help", command)
            self._raw_support[command] = bool(re.search(r"^\s+raw\s+- ", text, re.MULTILINE))
        return self._raw_support[command]


def clean_error(text: str) -> str:
    if "ENOENT" in text:
        return "The file or destination folder does not exist."
    return _ABSOLUTE.sub("<path>", text.removeprefix("Error:").strip())


def is_empty_notice(text: str) -> bool:
    """Empty results are a sentence such as "No matches found.", even with format=json."""
    text = text.strip()
    return not text or bool(_EMPTY.match(text))
