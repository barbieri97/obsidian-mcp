"""Optional tests against a real, dedicated Obsidian test vault. They write to it.

Run only with OBSIDIAN_MCP_INTEGRATION=1 and OBSIDIAN_VAULT=<test vault>. Everything is created
inside one new folder with a random name, and only those files are moved to the trash afterwards.
The server is started as a separate process over stdio, as a real host would do.
"""

import json
import os
import sys
import uuid
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

from obsidian_mcp.cli import ObsidianCLI
from obsidian_mcp.config import load_config

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("OBSIDIAN_MCP_INTEGRATION") != "1" or not os.environ.get("OBSIDIAN_VAULT"),
        reason="set OBSIDIAN_MCP_INTEGRATION=1 and OBSIDIAN_VAULT to a dedicated test vault",
    ),
]

TEX = (
    "# Fórmulas\n\n$\\nabla \\theta \\nu \\tau \\text{x}$ C:\\new\\temp 😀\n\n"
    '```python\nprint("a\\n\\tb")\n\tx = 1\n```\n'
)
LONG = "Linha ção 😀 $\\nabla$ \\n lit\n" * 300


class Session:
    def __init__(self, client, folder):
        self.client = client
        self.folder = folder

    async def ok(self, tool, /, **arguments):
        result = await self.client.call_tool(tool, arguments)
        assert not result.is_error, f"{tool}: {result.content[0].text}"
        return json.loads(result.content[0].text)

    async def error(self, tool, /, **arguments):
        result = await self.client.call_tool(tool, arguments)
        assert result.is_error, f"{tool} should have failed"
        return result.content[0].text


def remove_empty_folders(folder):
    """The CLI cannot remove folders. rmdir only succeeds on empty ones."""
    root = Path(ObsidianCLI(load_config()).run("vault", "info=path").strip()) / folder
    if root.is_dir():
        for path in sorted(root.rglob("*"), reverse=True):
            path.rmdir()
        root.rmdir()


def run(scenario):
    names = ("OBSIDIAN_VAULT", "OBSIDIAN_CLI", "OBSIDIAN_TIMEOUT")
    env = {k: v for k, v in os.environ.items() if k in names}
    command = os.environ.get("OBSIDIAN_MCP_TEST_COMMAND")
    argv = json.loads(command) if command else [sys.executable, "-m", "obsidian_mcp"]

    async def go():
        server = StdioServerParameters(command=argv[0], args=argv[1:], env={**os.environ, **env})
        async with Client(server) as client:
            session = Session(client, f"mcp-it-{uuid.uuid4().hex[:8]}")
            try:
                await scenario(session)
            finally:
                try:
                    files = await session.ok("list_files", folder=session.folder, limit=500)
                except AssertionError:
                    files = {"items": []}
                for path in files["items"]:
                    await session.ok("trash_note", path=path)
                remove_empty_folders(session.folder)

    anyio.run(go)


def test_notes():
    async def scenario(s):
        note = f"{s.folder}/a.md"
        await s.ok("create_note", path=note, content=TEX)
        assert (await s.ok("read_note", path=note))["content"] == TEX.rstrip("\n")
        assert "already exists" in await s.error("create_note", path=note, content="x")
        assert "already exists" in await s.error("create_note", path=f"{s.folder}/A.md")
        await s.ok("append_to_note", path=note, content="fim \\nu")
        await s.ok("prepend_to_note", path=note, content="início \\theta")
        await s.ok("append_to_note", path=note, content="na seção", heading="Fórmulas")
        text = (await s.ok("read_note", path=note))["content"]
        assert text.startswith("início \\theta\n# Fórmulas")
        assert "fim \\nu" in text and text.endswith("na seção")
        await s.error("append_to_note", path=note, content="x", heading="Inexistente")
        await s.error("append_to_note", path=f"{s.folder}/none.md", content="x")

    run(scenario)


def test_long_notes():
    async def scenario(s):
        note = f"{s.folder}/long.md"
        await s.ok("create_note", path=note, content="old")
        await s.ok("create_note", path=note, content=LONG, overwrite=True)
        await s.ok("append_to_note", path=note, content=LONG)
        await s.ok("prepend_to_note", path=note, content=LONG)
        page = await s.ok("read_note", path=note, max_lines=2000)
        assert page["content"].split("\n") == (LONG + "\n" + LONG + "\n" + LONG).split("\n")[:-1]
        files = await s.ok("list_files", folder=s.folder)
        assert files["items"] == [note]

    run(scenario)


def test_properties_tasks_and_queries():
    async def scenario(s):
        note = f"{s.folder}/p.md"
        tag = s.folder
        body = f"# H1\n## H2\n#{tag}\n- [ ] um\n- [x] dois\n[[{tag}-missing]] [[q]]\n"
        await s.ok("create_note", path=note, content=body)
        await s.ok("create_note", path=f"{s.folder}/q.md", content="alvo")
        values = {"t": "a\\nb: #c", "n": 3.5, "b": True, "l": ["a", "b, c"]}
        for name, value in values.items():
            await s.ok("set_property", path=note, name=name, value=value)
        await s.ok("set_property", path=note, name="d", value="2026-01-02", type="date")
        await s.ok("remove_property", path=note, name="n")
        values.pop("n")
        found = (await s.ok("get_properties", path=note))["properties"]
        assert found == {**values, "d": "2026-01-02"}
        await s.error("remove_property", path=note, name="n")

        await anyio.sleep(1)  # let Obsidian index the note
        outline = (await s.ok("get_outline", path=note))["items"]
        assert [h["heading"] for h in outline] == ["H1", "H2"]
        tasks = (await s.ok("list_tasks", path=note))["items"]
        assert [t["status"] for t in tasks] == [" ", "x"]
        await s.ok("set_task_status", path=note, line=tasks[0]["line"], status="done")
        await s.ok("set_task_status", path=note, line=tasks[1]["line"], status="-")
        await anyio.sleep(1)
        tasks = (await s.ok("list_tasks", path=note))["items"]
        assert [t["status"] for t in tasks] == ["x", "-"]
        await s.error("set_task_status", path=note, line=1, status="done")

        links = (await s.ok("get_links", path=note))["items"]
        assert {"target": f"{tag}-missing", "resolved": False} in links
        back = (await s.ok("get_backlinks", path=f"{s.folder}/q.md"))["items"]
        assert back == [{"file": note, "count": 1}]
        unresolved = (await s.ok("list_unresolved_links", limit=500))["items"]
        assert f"{tag}-missing" in [u["link"] for u in unresolved]
        assert note in (await s.ok("list_orphans", limit=500))["items"]
        assert {"tag": f"#{tag}", "count": 1} in (await s.ok("list_tags", path=note))["items"]
        assert (await s.ok("search_notes", query=f"tag:#{tag}"))["items"] == [note]
        context = (await s.ok("search_notes_context", query="alvo", folder=s.folder))["items"]
        assert context[0]["matches"][0]["text"] == "alvo"
        assert (await s.ok("search_notes", query="zzqqxx", folder=s.folder))["items"] == []
        assert (await s.ok("list_folders", folder=s.folder))["items"] == [s.folder]
        await s.ok("get_properties")

    run(scenario)


def test_move_rename_trash():
    async def scenario(s):
        await s.ok("create_note", path=f"{s.folder}/a.md", content="a")
        await s.ok("create_note", path=f"{s.folder}/sub/b.md", content="b")
        move = {"path": f"{s.folder}/a.md"}
        assert "exists" in await s.error("move_note", destination=f"{s.folder}/sub/b.md", **move)
        await s.error("move_note", destination=f"{s.folder}/new/a.md", **move)
        await s.ok("move_note", destination=f"{s.folder}/sub/c.md", **move)
        await s.error("rename_note", path=f"{s.folder}/sub/c.md", new_name="b")
        await s.ok("rename_note", path=f"{s.folder}/sub/c.md", new_name="d")
        assert (await s.ok("read_note", path=f"{s.folder}/sub/d.md"))["content"] == "a"
        await s.ok("trash_note", path=f"{s.folder}/sub/d.md")
        await s.error("read_note", path=f"{s.folder}/sub/d.md")

    run(scenario)


def test_daily_note_read_does_not_create():
    async def scenario(s):
        before = (await s.ok("list_files", limit=500))["items"]
        await s.ok("read_daily_note")
        assert (await s.ok("list_files", limit=500))["items"] == before

    run(scenario)


def test_templates():
    async def scenario(s):
        result = await s.client.call_tool("list_templates", {})
        names = [] if result.is_error else json.loads(result.content[0].text)["items"]
        if not names:
            pytest.skip("the test vault has no templates")
        await s.ok("create_note", path=f"{s.folder}/t.md", template=names[0])
        await s.ok("read_note", path=f"{s.folder}/t.md")

    run(scenario)


def test_excalidraw():
    async def scenario(s):
        if (await s.client.call_tool("excalidraw_info", {})).is_error:
            pytest.skip("the Excalidraw plugin is not available")
        schema = await s.ok("excalidraw_info", topic="schema", action="create")
        assert "jsonSchema" in schema and "defaultFolder" in schema
        path = f"{s.folder}/d.excalidraw.md"
        box = {"type": "rectangle", "width": 200, "height": 80, "y": 0}
        elements = [
            {**box, "id": "a", "x": 0, "label": {"text": "Início \\nabla"}},
            {**box, "id": "b", "x": 320, "label": {"text": "Fim"}},
            {
                "id": "c",
                "type": "arrow",
                "x": 200,
                "y": 40,
                "start": {"id": "a"},
                "end": {"id": "b"},
            },
        ]
        made = await s.ok("excalidraw_create", path=path, elements=elements)
        assert made["persistence"] == "saved"
        await s.error("excalidraw_create", path=path, elements=elements)
        assert "elements/0" in await s.error(
            "excalidraw_create", path=f"{s.folder}/x.excalidraw.md", elements=[{"type": "blob"}]
        )
        await s.ok("excalidraw_open", path=path)
        live = await s.ok("excalidraw_inspect", path=path, source="live", detail="elements")
        assert "Início \\nabla" in [e.get("text") for e in live["elements"]]
        change = [{"op": "update", "id": made["idMap"]["a"], "set": {"backgroundColor": "#a5d8ff"}}]
        assert "STALE_REVISION" in await s.error(
            "excalidraw_edit", path=path, expected_revision="old", operations=change
        )
        edit = await s.ok(
            "excalidraw_edit", path=path, expected_revision=live["revision"], operations=change
        )
        check = await s.ok("excalidraw_verify_save", path=path, request_id=edit["requestId"])
        assert check["saved"] is True
        for kind in ("svg", "png"):
            out = f"{s.folder}/d.{kind}"
            assert (await s.ok("excalidraw_export", path=path, output=out))["bytes"] > 100
            assert "exists" in await s.error("excalidraw_export", path=path, output=out)

        many = [
            {**box, "id": f"e{i}", "x": i * 220, "label": {"text": f"ção {i}"}} for i in range(80)
        ]
        big = await s.ok("excalidraw_create", path=f"{s.folder}/big.excalidraw.md", elements=many)
        assert len(big["idMap"]) == 80
        files = (await s.ok("list_files", limit=500))["items"]
        assert not [f for f in files if f.startswith("mcp-request-")]

    run(scenario)
