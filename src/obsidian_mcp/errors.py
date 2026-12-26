"""Errors whose messages are safe and useful for the model."""

from mcp.server.mcpserver.exceptions import ToolError


class ObsidianError(ToolError):
    """The CLI, or this server, refused the request. Nothing was changed unless stated."""


class CommandNotFound(ObsidianError):
    """The running Obsidian does not offer this command."""


class OutcomeUnknown(ObsidianError):
    """The CLI gave no usable answer; a write may or may not have happened."""
