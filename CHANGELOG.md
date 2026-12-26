# Changelog

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `excalidraw_info` reports `defaultFolder`, the folder set in the plugin for new drawings.

### Fixed

- Drawings were created in `Drawings` because the tool description used it as an example.

## [0.1.0]

### Added

- MCP server over stdio for one Obsidian vault, through the official Obsidian CLI.
- 15 read tools, 9 write tools and 1 tool that moves files to the trash.
- 7 tools for the Excalidraw plugin's native CLI, validated against the schema it reports.
- Read-only mode, which does not register any tool that changes something.
- Faithful writing of backslashes (LaTeX, code) and of text above the CLI's argument limit.
