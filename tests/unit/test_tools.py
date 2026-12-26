import json
import os
import subprocess
import sys

import anyio
import pytest
from mcp import Client

import obsidian_mcp.cli as cli_module
from obsidian_mcp.config import Config
from obsidian_mcp.output import MAX_CHARS, page, text_page
from obsidian_mcp.server import build_server
from obsidian_mcp.tools.write import property_args

READ_TOOLS = {
    "search_notes", "search_notes_context", "read_note", "list_files", "list_folders",
    "get_outline", "get_backlinks", "get_links", "list_unresolved_links", "list_orphans",
    "list_tags", "get_properties", "list_tasks", "list_templates", "read_daily_note",
    "excalidraw_info", "excalidraw_inspect", "excalidraw_verify_save",
}  # fmt: skip
SAFE_WRITES = {
    "append_to_note", "prepend_to_note", "append_to_daily_note", "excalidraw_create",
    "excalidraw_open",
}  # fmt: skip
DESTRUCTIVE = {
    "create_note", "set_property", "remove_property", "set_task_status", "move_note",
    "rename_note", "trash_note", "excalidraw_edit", "excalidraw_export",
}  # fmt: skip


def tools(read_only):
    async def go():
        async with Client(build_server(Config("test", read_only=read_only))) as client:
            return {t.name: t for t in (await client.list_tools()).tools}

    return anyio.run(go)


def test_registration_and_annotations():
    found = tools(read_only=False)
    assert set(found) == READ_TOOLS | SAFE_WRITES | DESTRUCTIVE
    for name, tool in found.items():
        wire = tool.annotations.model_dump(by_alias=True)
        assert wire["readOnlyHint"] is (name in READ_TOOLS), name
        assert wire["destructiveHint"] is (name in DESTRUCTIVE), name
        assert tool.description


def test_read_only_mode(fake):
    assert set(tools(read_only=True)) == READ_TOOLS
    with pytest.raises(Exception, match="create_note"):
        result = fake.tool("create_note", read_only=True, path="a.md", content="x")
        raise RuntimeError(result.content[0].text)
    assert not fake.calls()


def test_search(fake):
    assert fake.ok("search_notes", query="x") == {"items": [], "total": 0, "next_offset": None}
    fake.answer("search", json.dumps([f"{i}.md" for i in range(5)]))
    result = fake.ok("search_notes", query="a\\nb", limit=2, offset=2)
    assert result == {"items": ["2.md", "3.md"], "total": 5, "next_offset": 4}
    assert fake.calls()[-1] == ["vault=test", "search", "query=a\\nb", "format=json"]


def test_missing_folder(fake):
    assert "not found" in fake.error("list_files", folder="nope")


def test_read_note(fake):
    fake.put("n.md", "1\n2\n3\n4")
    result = fake.ok("read_note", path="n.md", start_line=2, max_lines=2)
    assert (result["content"], result["next_line"], result["total_lines"]) == ("2\n3", 4, 4)
    fake.put("e.md", 'Error: File "x" not found.')
    assert fake.ok("read_note", path="e.md")["content"] == 'Error: File "x" not found.'
    assert "not found" in fake.error("read_note", path="missing.md")
    assert "past the end" in fake.error("read_note", path="n.md", start_line=9)


def test_tasks(fake):
    fake.answer("tasks", '[{"status":" ","text":"- [ ] a","file":"n.md","line":"3"}]')
    assert fake.ok("list_tasks", status="todo")["items"][0]["line"] == 3
    assert "todo" in fake.calls()[-1]
    fake.error("list_tasks", status="abc")
    fake.put("n.md", "- [ ] a")
    fake.ok("set_task_status", path="n.md", line=1, status="-")
    assert fake.calls()[-1][-2:] == ["line=1", "status=-"]


def test_move_and_rename(fake):
    fake.put("a.md", "x")
    fake.put("b.md", "y")
    fake.put("d/c.md", "z")
    assert "already exists" in fake.error("move_note", path="a.md", destination="b.md")
    assert "already exists" in fake.error("rename_note", path="a.md", new_name="B")
    assert "Folder" in fake.error("move_note", path="a.md", destination="new/a.md")
    assert "extension" in fake.error("move_note", path="a.md", destination="d/a.txt")
    fake.ok("move_note", path="a.md", destination="d/a.md")
    assert fake.ok("rename_note", path="d/a.md", new_name="z.md")["path"] == "d/z.md"
    assert fake.get("d/z.md") == "x"


def test_template_rules(fake):
    fake.error("create_note", path="n.md", template="T", content="x")
    fake.ok("create_note", path="n.md", template="T")
    assert fake.get("n.md") == "from template"
    assert "already exists" in fake.error("create_note", path="n.md", template="T")


@pytest.mark.parametrize(
    "value,kind,expected",
    [
        ("a\\nb", None, ("a\\nb", "text")),
        (True, None, ("true", "checkbox")),
        (3, None, ("3", "number")),
        (["a", "b, c"], None, ('["a", "b, c"]', "list")),
        ("2026-01-02", "date", ("2026-01-02", "date")),
    ],
)
def test_property_args(value, kind, expected):
    assert property_args(value, kind) == expected


@pytest.mark.parametrize("value,kind", [("maybe", "checkbox"), ("1", "number"), (1, "text")])
def test_property_type_mismatch(value, kind):
    with pytest.raises(Exception, match="value"):
        property_args(value, kind)


def test_remove_missing_property(fake):
    fake.put("n.md", "x")
    assert "no property" in fake.error("remove_property", path="n.md", name="title")


def test_set_property(fake):
    fake.put("n.md", "x")
    fake.ok("set_property", path="n.md", name="done", value=True)
    assert fake.calls()[-1][-3:] == ["name=done", "value=true", "type=checkbox"]


def test_page_bounds():
    big = ["x" * (MAX_CHARS // 2)] * 4
    first = page(big, 10, 0)
    assert len(first["items"]) == 1 and first["next_offset"] == 1
    assert page(["x" * (MAX_CHARS + 1), "b"], 10, 0)["next_offset"] == 1
    assert page([1], 10, 5)["next_offset"] is None
    assert text_page("x" * (MAX_CHARS + 9), 1, 10)["line_truncated"]


RECT = {"id": "a", "type": "rectangle", "x": 0, "y": 0}


def test_excalidraw_unavailable(fake, monkeypatch):
    monkeypatch.setattr(cli_module, "READY_WAIT", 0)
    fake.mode("no-plugin")
    assert "community plugin" in fake.error("excalidraw_info")
    fake.put("n.md", "x")
    assert fake.ok("read_note", path="n.md")["content"] == "x"


@pytest.mark.parametrize(
    "settings,expected",
    [
        ('{"folder": "Meus Desenhos/2026/"}', "Meus Desenhos/2026"),
        ('{"folder": ""}', ""),
        ('{"folder": "/"}', ""),
        ('{"folder": "../out"}', None),
        ('{"folder": 3}', None),
        ("{broken", None),
        (None, None),
    ],
)
def test_excalidraw_default_folder(fake, settings, expected):
    if settings is not None:
        fake.put(".obsidian/plugins/obsidian-excalidraw-plugin/data.json", settings)
    status = fake.ok("excalidraw_info")
    assert status["defaultFolder"] == expected and status["ready"] is True


def test_excalidraw_default_folder_in_create_schema(fake):
    fake.put(".obsidian/plugins/obsidian-excalidraw-plugin/data.json", '{"folder": "Art"}')
    schema = fake.ok("excalidraw_info", topic="schema", action="create")
    assert schema["defaultFolder"] == "Art" and "jsonSchema" in schema
    assert "defaultFolder" not in fake.ok("excalidraw_info", topic="schema", action="apply")


def test_excalidraw_create(fake):
    result = fake.ok("excalidraw_create", path="d.excalidraw.md", elements=[RECT])
    assert result["persistence"] == "saved" and result["idMap"] == {"a": "real1"}
    request = json.loads((fake.root / "request.json").read_text("utf-8"))
    assert request["requestId"] == result["requestId"]
    assert "already exists" in fake.error("excalidraw_create", path="d.excalidraw.md", elements=[])
    check = fake.ok("excalidraw_verify_save", path="d.excalidraw.md")
    assert check["saved"] is True


def test_excalidraw_schema_validation(fake):
    message = fake.error("excalidraw_create", path="d.excalidraw.md", elements=[{"type": "blob"}])
    assert "elements/0/type" in message
    assert not (fake.vault / "d.excalidraw.md").exists()


def test_excalidraw_large_request_uses_temporary_note(fake):
    elements = [{**RECT, "id": f"e{i}", "text": "$\\nabla$ 😀"} for i in range(200)]
    fake.ok("excalidraw_create", path="d.excalidraw.md", elements=elements)
    assert json.loads((fake.root / "request.json").read_text("utf-8"))["elements"] == elements
    assert [p.name for p in fake.vault.iterdir()] == ["d.excalidraw.md"]


def test_excalidraw_edit_protection(fake):
    fake.put("d.excalidraw.md", "x")
    args = {"path": "d.excalidraw.md", "operations": [{"op": "group", "ids": ["a"]}]}
    assert "STALE_REVISION" in fake.error("excalidraw_edit", expected_revision="old", **args)
    result = fake.ok("excalidraw_edit", expected_revision="good", **args)
    assert result["persistence"] == "unsaved"


def test_excalidraw_lost_output(fake):
    fake.mode("lost-receipt")
    result = fake.ok("excalidraw_create", path="d.excalidraw.md", elements=[RECT])
    assert result["persistence"] == "saved"
    (fake.root / "receipt.json").unlink()
    fake.mode("lost")
    message = fake.error("excalidraw_create", path="e.excalidraw.md", elements=[RECT])
    assert "requestId=mcp-" in message
    creates = [c for c in fake.calls() if c[1].endswith(":create")]
    assert len(creates) == 2


def test_excalidraw_export(fake):
    fake.put("d.excalidraw.md", "x")
    fake.put("d.png", "x")
    args = {"path": "d.excalidraw.md", "output": "d.png"}
    assert "already exists" in fake.error("excalidraw_export", **args)
    fake.ok("excalidraw_export", overwrite=True, **args)
    fake.error("excalidraw_export", path="d.excalidraw.md", output="d.pdf")


def start(**env):
    keep = {k: v for k, v in os.environ.items() if not k.startswith("OBSIDIAN_")}
    return subprocess.run(
        [sys.executable, "-m", "obsidian_mcp"],
        input=b"",
        capture_output=True,
        timeout=30,
        env={**keep, **env},
    )


def test_startup_without_vault():
    done = start()
    assert done.returncode == 2
    assert done.stdout == b"" and b"OBSIDIAN_VAULT" in done.stderr


def test_startup_keeps_stdout_clean():
    done = start(OBSIDIAN_VAULT="private-vault")
    assert done.returncode == 0
    assert done.stdout == b""
    assert b"starting" in done.stderr and b"private-vault" not in done.stderr
