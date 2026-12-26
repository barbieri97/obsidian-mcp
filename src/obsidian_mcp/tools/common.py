"""Shared parameter types and annotations."""

from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import Field

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)

Path = Annotated[
    str, Field(description="Exact path from the vault root, with extension, e.g. Folder/Note.md")
]
Folder = Annotated[
    str | None, Field(description="Folder path from the vault root; omit for the whole vault")
]
Limit = Annotated[int, Field(ge=1, le=500, description="Maximum items to return")]
Offset = Annotated[int, Field(ge=0, description="Items to skip; use next_offset to continue")]
Content = Annotated[
    str, Field(description="Markdown text, written exactly as given (real line breaks)")
]
Heading = Annotated[
    str | None, Field(min_length=1, description="Existing heading whose section receives the text")
]
