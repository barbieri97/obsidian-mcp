"""Command-line entry point: serves over stdio."""

from __future__ import annotations

import logging
import sys

from .config import ConfigError, load_config
from .server import build_server


def main() -> None:
    # stdout belongs to the MCP protocol; everything else goes to stderr.
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    logger = logging.getLogger("obsidian_mcp")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        config = load_config()
    except ConfigError as exc:
        logger.error("%s", exc)
        raise SystemExit(2) from None
    logger.info("starting (read_only=%s, timeout=%.0fs)", config.read_only, config.timeout)
    build_server(config).run()


if __name__ == "__main__":
    main()
