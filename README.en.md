# obsidian-mcp

[Português](README.md)

Local MCP server that gives an assistant access to **one** Obsidian vault, using the [official Obsidian CLI](https://obsidian.md/help/cli) and the native CLI of the [Excalidraw](https://github.com/zsviczian/obsidian-excalidraw-plugin) plugin. Independent project, not affiliated with Obsidian or Excalidraw.

## Requirements

- Obsidian 1.12.7 or newer, running, with the CLI enabled in **Settings → General → Command line interface**. To write text with `\` (LaTeX, code), the CLI must have the `raw` option; it was verified on Obsidian 1.16.2.
- [uv](https://docs.astral.sh/uv/). It installs Python 3.11+ if needed.
- Optional: Excalidraw plugin 2.29.1 or newer. Without it, all other tools keep working.

## Installation

There is nothing to install separately: `uvx` downloads and runs the server.

### Claude Desktop

In **Settings → Developer → Edit Config**, add this to `claude_desktop_config.json` and restart the app:

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/barbieri97/obsidian-mcp", "obsidian-mcp"],
      "env": {
        "OBSIDIAN_VAULT": "My Vault",
        "OBSIDIAN_READ_ONLY": "true"
      }
    }
  }
}
```

If `uvx` is not found, use its full path (`which uvx` or `where uvx`).

### Claude Code

```sh
claude mcp add obsidian -e OBSIDIAN_VAULT="My Vault" -e OBSIDIAN_READ_ONLY=true -- uvx --from git+https://github.com/barbieri97/obsidian-mcp obsidian-mcp
```

The examples start in read-only mode. Remove `OBSIDIAN_READ_ONLY` when you want to allow writing.

## Configuration

| Variable | Use |
|---|---|
| `OBSIDIAN_VAULT` | **Required.** Exact name or ID of the vault. |
| `OBSIDIAN_CLI` | Path to the CLI, if it is not found. On Windows it must be `Obsidian.com`, not `Obsidian.exe`. |
| `OBSIDIAN_READ_ONLY` | `true` removes every tool that changes something. Default: `false`. |
| `OBSIDIAN_TIMEOUT` | Seconds per call, from 1 to 600. Default: `30`. |

## Tools

**Read:** `search_notes`, `search_notes_context`, `read_note`, `list_files`, `list_folders`, `get_outline`, `get_backlinks`, `get_links`, `list_unresolved_links`, `list_orphans`, `list_tags`, `get_properties`, `list_tasks`, `list_templates`, `read_daily_note`.

**Write:** `create_note`, `append_to_note`, `prepend_to_note`, `set_property`, `remove_property`, `set_task_status`, `append_to_daily_note`, `move_note`, `rename_note`.

**Delete:** `trash_note`, to the trash only.

**Excalidraw, read:** `excalidraw_info` (help, status and schema), `excalidraw_inspect`, `excalidraw_verify_save`.

**Excalidraw, write:** `excalidraw_create`, `excalidraw_open`, `excalidraw_edit`, `excalidraw_export` (SVG and PNG).

There is no generic command, `eval`, developer command, script execution, or plugin and theme management.

## Risks

- **The assistant reads and changes real notes.** Keep backups and try it on a separate vault first.
- **What is read goes to the model you use.** Do not point the server at a vault whose data must stay on your machine.
- **Prompt injection:** a note may contain text written to manipulate the assistant. Review actions before approving them, and prefer read-only mode for third-party content.
- **Opening a drawing may run scripts** configured in it. That is why `excalidraw_open` does not exist in read-only mode.
- Any call may launch Obsidian or open the vault, even in read-only mode.

## Limitations

- The CLI accepts 4,095 bytes per argument (measured on Windows, applied everywhere). Longer text is written in parts and read back. This is not atomic: if it fails midway, the error says what was written. With `heading`, the text must fit in one call. The maximum per call is 400,000 bytes.
- Replacing a note with long text writes a temporary note, moves the original to the trash and renames the new one. The creation date changes.
- If this Obsidian version has no `raw`, text with `\` is refused instead of corrupted.
- The CLI only creates `.md` notes, and cannot create or remove folders on their own. `move_note` needs an existing destination folder.
- `trash_note` reads `.obsidian/app.json` and refuses if the vault is set to delete permanently. Configuration folders with another name are not recognized.
- `template` cannot be combined with `content`.
- Large Excalidraw requests go through a temporary note, `mcp-request-*.md`, which is then moved to the trash.
- The Excalidraw CLI does not apply the default drawing folder. The server reads it from the plugin's settings and tells the assistant, which chooses the path; you can ask for another folder.
- Editing a drawing requires it to be open. The edit is refused if the drawing changed since it was last read.
- The real CLI was tested on Windows only. macOS and Linux were tested only with a simulated CLI.

## Development

```sh
uv sync
uv run ruff check
uv run pytest -n auto
```

Integration tests **write to the vault you name** and are disabled by default. Use a vault made for testing:

```sh
OBSIDIAN_MCP_INTEGRATION=1 OBSIDIAN_VAULT="test-vault" uv run pytest tests/integration
```

## Credits and license

[MIT](LICENSE). [obsidian-excalidraw-cli](https://github.com/zsviczian/obsidian-excalidraw-cli) by Zsolt Viczián (AGPL-3.0) was consulted as documentation of the Excalidraw CLI. No code from it or from the plugin was copied.
