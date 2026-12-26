"""Parsing and pagination of CLI output."""

from __future__ import annotations

import json
from typing import Any

from .cli import is_empty_notice
from .errors import ObsidianError

MAX_CHARS = 40_000


def parse_json(text: str, empty: Any) -> Any:
    if is_empty_notice(text):
        return empty
    try:
        return json.loads(text)
    except ValueError:
        raise ObsidianError("The Obsidian CLI returned an unexpected format.") from None


def parse_lines(text: str) -> list[str]:
    if is_empty_notice(text):
        return []
    return [line for line in text.splitlines() if line.strip()]


def with_int(rows: list[dict], *keys: str) -> list[dict]:
    """The CLI sends numbers such as counts and line numbers as strings."""
    for row in rows:
        for key in keys:
            if isinstance(row.get(key), str) and row[key].isdigit():
                row[key] = int(row[key])
    return rows


def page(items: list[Any], limit: int, offset: int) -> dict[str, Any]:
    """One page of results, also bounded by total size."""
    chosen: list[Any] = []
    used = 0
    for item in items[offset : offset + limit]:
        size = len(json.dumps(item, ensure_ascii=False))
        if size > MAX_CHARS and not chosen:
            chosen.append({"omitted": "item too large to show"})
            break
        if used + size > MAX_CHARS:
            break
        chosen.append(item)
        used += size
    end = offset + len(chosen)
    more = end < len(items) and bool(chosen)
    return {"items": chosen, "total": len(items), "next_offset": end if more else None}


def text_page(text: str, start_line: int, max_lines: int) -> dict[str, Any]:
    """Whole lines from start_line, bounded by max_lines and total size."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    total = len(lines)
    if start_line > max(total, 1):
        raise ObsidianError(f"start_line is past the end: the note has {total} lines.")
    chosen: list[str] = []
    used = 0
    cut = False
    for line in lines[start_line - 1 : start_line - 1 + max_lines]:
        if used + len(line) + 1 > MAX_CHARS:
            if not chosen:
                chosen.append(line[:MAX_CHARS])
                cut = True
            break
        chosen.append(line)
        used += len(line) + 1
    end = start_line - 1 + len(chosen)
    return {
        "content": "\n".join(chosen),
        "start_line": start_line,
        "total_lines": total,
        "next_line": end + 1 if end < total else None,
        "line_truncated": cut,
    }
