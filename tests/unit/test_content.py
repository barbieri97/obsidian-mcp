import json

import pytest

from obsidian_mcp.content import CHUNK_BYTES, split_text

TRICKY = (
    "# T\n\n$\\nabla \\theta \\nu \\tau$ C:\\new\\temp\n\n"
    '```python\nprint("a\\n\\tb")\n\tx = 1\n```\n😀 ção "q" \\'
)
LONG = "Linha ção 😀 $\\nabla$ \\n lit\n" * 400


@pytest.mark.parametrize("text", ["", "a", LONG, "x" * 9000, "😀" * 3000, "a" * 9 + "\r\n" * 5000])
def test_split_text(text):
    parts = split_text(text)
    assert "".join(parts) == text
    assert all(len(p.encode()) <= CHUNK_BYTES for p in parts)


def test_split_keeps_crlf_together():
    assert split_text("abc\r\ndef", 4) == ["abc", "\r\n", "def"]


@pytest.mark.parametrize("text", [TRICKY, LONG, "", "  a  \n\n", "a\r\nb", "Error: not one"])
def test_create_is_faithful(fake, text):
    fake.ok("create_note", path="n.md", content=text)
    assert fake.get("n.md") == text
    assert all("raw" in c for c in fake.calls() if c[1] in ("create", "append"))


@pytest.mark.parametrize("text", [TRICKY, LONG])
def test_append_and_prepend(fake, text):
    fake.put("n.md", "---\na: 1\n---\nbody")
    fake.ok("append_to_note", path="n.md", content=text)
    assert fake.get("n.md") == f"---\na: 1\n---\nbody\n{text}"
    fake.ok("prepend_to_note", path="n.md", content=text)
    assert fake.get("n.md") == f"---\na: 1\n---\n{text}\nbody\n{text}"


def test_short_prepend_matching_frontmatter(fake):
    fake.put("n.md", "---\na: 1\n---\nbody\n")
    fake.ok("prepend_to_note", path="n.md", content="a")
    assert fake.get("n.md") == "---\na: 1\n---\na\nbody\n"


def test_refuses_backslashes_without_raw(fake):
    fake.mode("no-raw")
    assert "Nothing was written" in fake.error("create_note", path="n.md", content="$\\nabla$")
    assert not (fake.vault / "n.md").exists()
    fake.ok("create_note", path="n.md", content="plain\ntext")
    assert fake.get("n.md") == "plain\ntext"


def test_no_overwrite_by_default(fake):
    fake.put("n.md", "old")
    assert "already exists" in fake.error("create_note", path="n.md", content="new")
    assert fake.get("n.md") == "old"
    fake.ok("create_note", path="n.md", content="new", overwrite=True)
    assert fake.get("n.md") == "new"


def test_case_only_conflict(fake):
    fake.put("Note.md", "old")
    fake.error("create_note", path="note.md", content="new")
    assert [p.name for p in fake.vault.iterdir()] == ["Note.md"]


def test_long_overwrite_trashes_original(fake):
    fake.put("d/n.md", "old")
    fake.ok("create_note", path="d/n.md", content=LONG, overwrite=True)
    assert fake.get("d/n.md") == LONG
    assert (fake.root / "trash/n.md").read_text() == "old"
    assert [p.name for p in (fake.vault / "d").iterdir()] == ["n.md"]


def test_failed_long_overwrite_keeps_original(fake):
    fake.put("n.md", "old")
    fake.mode("fail-second-append")
    message = fake.error("create_note", path="n.md", content=LONG, overwrite=True)
    assert "original was not changed" in message
    assert fake.get("n.md") == "old"


def test_partial_write_is_reported(fake):
    fake.mode("fail-second-append")
    message = fake.error("create_note", path="n.md", content=LONG)
    assert "Only part of the text" in message and "part 2 of" in message


def test_long_text_under_heading_is_refused(fake):
    fake.put("n.md", "# A\n")
    assert "Nothing was" in fake.error("append_to_note", path="n.md", content=LONG, heading="A")
    assert fake.get("n.md") == "# A\n"


def test_daily_note(fake):
    assert fake.ok("read_daily_note") == {"path": "2026-01-02.md", "exists": False}
    assert not list(fake.vault.iterdir())
    fake.ok("append_to_daily_note", content=LONG)
    assert fake.get("2026-01-02.md") == "\n" + LONG
    assert fake.ok("read_daily_note")["exists"] is True
    assert "daily:read" not in [c[1] for c in fake.calls()]


@pytest.mark.parametrize(
    "option,allowed",
    [(None, True), ("system", True), ("local", True), ("none", False), ("other", False)],
)
def test_trash_setting(fake, option, allowed):
    fake.put("n.md", "x")
    if option:
        fake.put(".obsidian/app.json", json.dumps({"trashOption": option}))
    if allowed:
        fake.ok("trash_note", path="n.md")
        assert (fake.root / "trash/n.md").exists()
    else:
        assert "Refused" in fake.error("trash_note", path="n.md")
        assert fake.get("n.md") == "x"
    assert not any("permanent" in c for c in fake.calls())
