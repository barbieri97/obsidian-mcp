"""Tools for the Excalidraw plugin's native CLI.

Written against the JSON contract the running plugin reports (help, status, schema).
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Annotated, Any, Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from mcp.server import MCPServer
from pydantic import Field

from ..cli import MAX_ARG_BYTES, ObsidianCLI, arg_bytes
from ..content import NoteWriter
from ..errors import CommandNotFound, ObsidianError, OutcomeUnknown
from ..output import MAX_CHARS
from ..paths import drawing_path, file_path, folder_path, is_drawing
from .common import DESTRUCTIVE, READ, WRITE

log = logging.getLogger("obsidian_mcp")

PLUGIN = "obsidian-excalidraw-plugin"
ACTIONS = Literal["create", "read", "open", "apply", "export", "result"]
UNAVAILABLE = (
    "The Excalidraw plugin's CLI is not available in this vault. Install and enable the Excalidraw "
    "community plugin (2.29.1 or newer) and check that the vault is not in restricted mode. The "
    "other tools keep working."
)

Drawing = Annotated[
    str,
    Field(description="Exact drawing path from the vault root, e.g. Folder/Flow.excalidraw.md"),
]
View = Annotated[
    str | None, Field(description="viewId; needed only if the drawing is open in several tabs")
]
Items = list[dict[str, Any]]


class ExcalidrawError(ObsidianError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Excalidraw:
    def __init__(self, cli: ObsidianCLI) -> None:
        self.cli = cli
        self.notes = NoteWriter(cli)
        self._session: str | None = None
        self._schemas: dict[str, dict] = {}

    def call(self, command: str, *args: str) -> dict[str, Any]:
        """Run one plugin command and return its JSON envelope, raising when ok is false."""
        try:
            out = self.cli.run(f"{PLUGIN}:{command}", *args)
        except CommandNotFound:
            raise ObsidianError(UNAVAILABLE) from None
        try:
            reply = json.loads(out)
        except ValueError:
            reply = None
        if not isinstance(reply, dict) or "ok" not in reply:
            raise OutcomeUnknown("The Excalidraw plugin gave no usable answer.")
        if reply.get("session") != self._session:
            # A plugin reload or update may change the contract.
            self._session = reply.get("session")
            self._schemas.clear()
        if reply["ok"] is False:
            error = reply.get("error") or {}
            parts = [f"{error.get('code', 'ERROR')}: {error.get('message', 'request failed')}"]
            if error.get("field"):
                parts.append(f"Field: {error['field']}.")
            if error.get("recovery"):
                parts.append(error["recovery"])
            if reply.get("mutation") not in (None, "not-applied"):
                parts.append(
                    f"mutation={reply['mutation']}, persistence={reply.get('persistence')}: "
                    "inspect the drawing before another write."
                )
            raise ExcalidrawError(error.get("code", "ERROR"), " ".join(parts))
        return reply

    def default_folder(self) -> str | None:
        """Folder the plugin is set to use for new drawings; "" is the root, None is unknown.

        The plugin's CLI neither applies nor reports this preference.
        """
        settings = self.notes.settings(f"plugins/{PLUGIN}/data.json")
        folder = settings.get("folder") if settings else None
        if not isinstance(folder, str):
            return None
        try:
            return folder_path(folder) or ""
        except ObsidianError:
            return None

    def schema(self, action: str) -> dict[str, Any]:
        if action not in self._schemas:
            data = self.call("schema", f"action={action}").get("data") or {}
            self._schemas[action] = data
        return self._schemas[action]

    def _validated(self, command: str, fields: dict[str, Any]) -> dict[str, Any]:
        request = {"apiVersion": 1, "command": command}
        request.update({k: v for k, v in fields.items() if v is not None})
        schema = self.schema(command).get("jsonSchema")
        if not isinstance(schema, dict):
            raise ObsidianError("The Excalidraw plugin reported no schema for this command.")
        error = best_match(Draft202012Validator(schema).iter_errors(request))
        if error:
            where = "/".join(str(p) for p in error.absolute_path) or "request"
            raise ObsidianError(
                f"Invalid request at {where}: {error.message[:300]}. See excalidraw_info with "
                f"topic=schema, action={command}."
            )
        return request

    def request(self, command: str, **fields: Any) -> dict[str, Any]:
        request = self._validated(command, fields)
        text = json.dumps(request, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if arg_bytes(f"json={text}") > MAX_ARG_BYTES:
            raise ObsidianError("The request is too large; ask for fewer items.")
        return self.call(command, f"json={text}")

    def write(self, command: str, **fields: Any) -> dict[str, Any]:
        """Send a change with a unique request ID, recovering the receipt if output is lost."""
        request_id = f"mcp-{uuid.uuid4().hex}"
        with self.cli.write_lock:
            request = self._validated(command, {"requestId": request_id, **fields})
            try:
                text = json.dumps(
                    request, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                )
                size = arg_bytes(f"json={text}")
            except ValueError:
                raise ObsidianError("The request has invalid numbers or Unicode.") from None
            try:
                if size <= MAX_ARG_BYTES:
                    reply = self.call(command, f"json={text}")
                else:
                    reply = self._from_file(command, text, request_id)
                if reply["ok"] is not True:
                    raise OutcomeUnknown("The operation is still pending.")
            except OutcomeUnknown as exc:
                reply = self._receipt(request_id)
                if reply is None or reply["ok"] is not True:
                    raise OutcomeUnknown(
                        f"{exc} requestId={request_id}: use excalidraw_verify_save before retrying."
                    ) from None
        return {
            "requestId": request_id,
            "mutation": reply.get("mutation"),
            "persistence": reply.get("persistence"),
            "revision": reply.get("revision"),
            "warnings": reply.get("warnings", []),
            **(reply.get("data") or {}),
        }

    def _from_file(self, command: str, text: str, request_id: str) -> dict[str, Any]:
        """Send a large request through a temporary note, as the plugin only reads vault files."""
        self.notes.require_trash()
        path = f"mcp-request-{request_id[4:12]}.md"
        self.notes.create(path, text, overwrite=False)
        try:
            return self.call(command, f"input={path}")
        finally:
            try:
                self.notes.trash(path)
            except ObsidianError:
                log.warning("a temporary mcp-request-*.md file could not be moved to the trash")

    def _receipt(self, request_id: str) -> dict[str, Any] | None:
        try:
            return self.call("result", f"requestId={request_id}")
        except ObsidianError:
            return None


def register_read(mcp: MCPServer, cli: ObsidianCLI) -> Excalidraw:
    draw = Excalidraw(cli)

    @mcp.tool(annotations=READ)
    def excalidraw_info(
        topic: Literal["help", "status", "schema"] = "status",
        action: Annotated[
            ACTIONS | None, Field(description="Command to describe; required for topic=schema")
        ] = None,
    ) -> dict[str, Any]:
        """Ask the Excalidraw plugin for its status, commands, or the schema of one command.

        Read the create or apply schema before the first drawing or edit. The status and the create
        schema include defaultFolder, the folder this vault uses for new drawings ("" is the root).
        """
        if topic == "schema":
            if action is None:
                raise ObsidianError("topic=schema needs an action, e.g. create or apply.")
            data = draw.schema(action)
        else:
            data = draw.call(topic).get("data") or {}
        if topic == "status" or action == "create":
            return {"defaultFolder": draw.default_folder(), **data}
        return data

    @mcp.tool(annotations=READ)
    def excalidraw_inspect(
        path: Drawing,
        source: Annotated[
            Literal["disk", "live"],
            Field(description="disk = saved file; live = open drawing, needed before an edit"),
        ] = "disk",
        detail: Literal["summary", "elements", "images"] = "summary",
        ids: Annotated[list[str] | None, Field(description="Only these element IDs")] = None,
        limit: Annotated[int, Field(ge=1, le=200)] = 30,
        offset: Annotated[int, Field(ge=0)] = 0,
        revision: Annotated[
            str | None, Field(description="Revision of the first page; required with offset")
        ] = None,
        view: View = None,
    ) -> dict[str, Any]:
        """Read a drawing: summary, elements with their IDs, or images. Pages use nextOffset."""
        if offset and not revision:
            raise ObsidianError("offset needs the revision returned with the first page.")
        fields: dict[str, Any] = {"path": drawing_path(path), "source": source, "detail": detail}
        if detail != "summary":
            fields |= {"limit": limit, "offset": offset or None}
        fields |= {"ids": ids, "revision": revision, "view": view}
        data = draw.request("read", **fields).get("data") or {}
        if len(json.dumps(data, ensure_ascii=False)) > 2 * MAX_CHARS:
            raise ObsidianError("The page is too large; use a smaller limit or specific ids.")
        return data

    @mcp.tool(annotations=READ)
    def excalidraw_verify_save(
        path: Drawing,
        request_id: Annotated[
            str | None, Field(description="requestId returned by a create, edit or export")
        ] = None,
    ) -> dict[str, Any]:
        """Check that a drawing is saved: receipt of a write, saved file, and unsaved live changes.

        Receipts last 15 minutes. saved is null when it cannot be determined.
        """
        path = drawing_path(path)
        result: dict[str, Any] = {"path": path, "saved": None, "receipt": None}
        if request_id is not None:
            try:
                reply = draw.request("result", requestId=request_id)
                target = (reply.get("target") or {}).get("path")
                if target and target != path:
                    raise ObsidianError("This request_id belongs to another drawing.")
                keys = ("command", "status", "mutation", "persistence")
                result["receipt"] = {k: reply.get(k) for k in keys}
            except ExcalidrawError as exc:
                result["receipt"] = {"error": str(exc)}
        try:
            disk = draw.request("read", path=path, source="disk").get("data") or {}
            result["disk"] = {k: disk.get(k) for k in ("revision", "total", "types")}
        except ExcalidrawError as exc:
            if exc.code != "NOT_FOUND":
                raise
            return result | {"saved": False, "disk": None}
        try:
            live = draw.request("read", path=path, source="live").get("data") or {}
            result["live"] = {k: live.get(k) for k in ("revision", "dirty", "total")}
        except ExcalidrawError as exc:
            result["live"] = {"note": str(exc)}
        dirty = result["live"].get("dirty")
        receipt = result["receipt"]
        if dirty:
            result["saved"] = False
        elif receipt and receipt.get("command") in ("create", "apply"):
            result["saved"] = receipt["persistence"] == "saved"
        elif dirty is False or result["live"].get("note", "").startswith("NOT_READY"):
            result["saved"] = True if request_id is None else None
        return result

    return draw


def register_write(mcp: MCPServer, draw: Excalidraw) -> None:
    @mcp.tool(annotations=WRITE)
    def excalidraw_create(
        path: Drawing,
        elements: Annotated[Items, Field(description="Shapes; see the create schema")],
        icons: Annotated[Items | None, Field(description="Lucide icons; see the schema")] = None,
        template: Annotated[str | None, Field(description="Existing drawing to start from")] = None,
    ) -> dict[str, Any]:
        """Create a new drawing; never overwrites. idMap links your IDs to the real element IDs.

        Unless the user names a folder, use defaultFolder from excalidraw_info; paths in the
        plugin's examples are only illustrations.

        Example element: {"id":"a","type":"rectangle","x":0,"y":0,"width":200,"height":80,
        "label":{"text":"Start"}}. Arrows bind with "start":{"id":"a"} and "end":{"id":"b"}.
        """
        path = drawing_path(path)
        if not is_drawing(path):
            raise ObsidianError("path must end in .excalidraw.md (or .excalidraw).")
        draw.notes.require_free(path)
        if template is not None:
            template = drawing_path(template, "template")
        return draw.write("create", path=path, elements=elements, icons=icons, template=template)

    @mcp.tool(annotations=WRITE)
    def excalidraw_open(path: Drawing, view: View = None) -> dict[str, Any]:
        """Open a drawing in the Obsidian window, which editing requires.

        Changes what the user sees, and scripts configured in the drawing may run.
        """
        reply = draw.request("open", path=drawing_path(path), view=view)
        return reply.get("data") or {}

    @mcp.tool(annotations=DESTRUCTIVE)
    def excalidraw_edit(
        path: Drawing,
        expected_revision: Annotated[
            str, Field(min_length=1, description="revision from excalidraw_inspect, source=live")
        ],
        operations: Annotated[
            Items, Field(min_length=1, description="Operations; see the apply schema")
        ],
        view: View = None,
    ) -> dict[str, Any]:
        """Edit an open drawing. Refused if it changed since expected_revision was read.

        Steps: excalidraw_open, excalidraw_inspect (source=live, detail=elements), then edit.
        Example: {"op":"update","id":"<real id>","set":{"backgroundColor":"#e7f5ff"}}.
        """
        return draw.write(
            "apply",
            path=drawing_path(path),
            expectedRevision=expected_revision,
            operations=operations,
            view=view,
        )

    @mcp.tool(annotations=DESTRUCTIVE)
    def excalidraw_export(
        path: Drawing,
        output: Annotated[str, Field(description="Output path in the vault: .svg or .png")],
        overwrite: Annotated[bool, Field(description="Replace an existing output file")] = False,
        source: Literal["disk", "live"] = "disk",
        theme: Literal["light", "dark"] | None = None,
        padding: Annotated[int | None, Field(ge=0, le=200)] = None,
        scale: Annotated[float | None, Field(ge=0.1, le=4, description="PNG only")] = None,
        max_width: Annotated[int | None, Field(ge=1, le=16384)] = None,
        max_height: Annotated[int | None, Field(ge=1, le=16384)] = None,
        view: View = None,
    ) -> dict[str, Any]:
        """Export a drawing to an SVG or PNG file inside the vault."""
        output = file_path(output, "output")
        if not output.lower().endswith((".svg", ".png")):
            raise ObsidianError("output must end in .svg or .png.")
        if not overwrite:
            draw.notes.require_free(output)
        return draw.write(
            "export",
            path=drawing_path(path),
            out=output,
            overwrite=overwrite or None,
            source=source,
            theme=theme,
            padding=padding,
            scale=scale,
            maxWidth=max_width,
            maxHeight=max_height,
            view=view,
        )
