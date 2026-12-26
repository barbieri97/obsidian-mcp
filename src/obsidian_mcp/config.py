"""Configuration from environment variables, and location of the Obsidian launcher."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

TRUE = {"1", "true", "yes", "on"}
FALSE = {"", "0", "false", "no", "off"}


class ConfigError(Exception):
    """Invalid configuration; the server cannot start."""


@dataclass(frozen=True)
class Config:
    vault: str
    cli: str | None = None
    read_only: bool = False
    timeout: float = 30.0


def load_config(env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    vault = env.get("OBSIDIAN_VAULT", "").strip()
    if not vault:
        raise ConfigError("OBSIDIAN_VAULT is required: set it to the vault name or ID.")
    if any(ord(c) < 32 for c in vault):
        raise ConfigError("OBSIDIAN_VAULT contains control characters.")

    flag = env.get("OBSIDIAN_READ_ONLY", "").strip().lower()
    if flag not in TRUE | FALSE:
        # A typo must never silently enable writing.
        raise ConfigError("OBSIDIAN_READ_ONLY must be true or false.")

    raw_timeout = env.get("OBSIDIAN_TIMEOUT", "").strip() or "30"
    try:
        timeout = float(raw_timeout)
    except ValueError:
        timeout = 0.0
    if not 1 <= timeout <= 600:
        raise ConfigError("OBSIDIAN_TIMEOUT must be a number of seconds from 1 to 600.")

    cli = env.get("OBSIDIAN_CLI", "").strip() or None
    return Config(vault=vault, cli=cli, read_only=flag in TRUE, timeout=timeout)


def find_cli(config: Config, env: Mapping[str, str] | None = None) -> str | None:
    """Return the console launcher, or None. OBSIDIAN_CLI wins over PATH and default locations."""
    env = os.environ if env is None else env
    windows = sys.platform == "win32"
    if config.cli:
        found = shutil.which(config.cli) or (config.cli if Path(config.cli).is_file() else None)
        # Obsidian.exe is a GUI program: it does not return output to the caller.
        if found and windows and not found.lower().endswith(".com"):
            return None
        return found

    if windows:
        candidates = [shutil.which("Obsidian.com")]
        for base in ("LOCALAPPDATA", "PROGRAMFILES"):
            if env.get(base):
                candidates.append(str(Path(env[base], "Programs", "Obsidian", "Obsidian.com")))
                candidates.append(str(Path(env[base], "Obsidian", "Obsidian.com")))
    else:
        candidates = [
            shutil.which("obsidian"),
            "/usr/local/bin/obsidian",
            "/Applications/Obsidian.app/Contents/MacOS/obsidian-cli",
            str(Path.home() / ".local/bin/obsidian"),
        ]
    return next((c for c in candidates if c and Path(c).is_file()), None)
