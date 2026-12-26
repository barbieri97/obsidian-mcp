"""Stand-in for the Obsidian CLI, reproducing behavior observed with Obsidian 1.16.2.

Runs as a real subprocess. FAKE_ROOT is a scratch folder; FAKE_MODE selects a failure.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ["FAKE_ROOT"])
VAULT = ROOT / "vault"
MODE = os.environ.get("FAKE_MODE", "")
FLAGS = {"raw", "inline", "overwrite", "counts", "verbose", "case", "todo", "done", "permanent"}


def say(text):
    data = text if text.endswith("\n") or not text else text + "\n"
    sys.stdout.buffer.write(data.encode("utf-8"))
    raise SystemExit(0)


def excalidraw(command, params):
    def reply(ok=True, **extra):
        base = {"apiVersion": 1, "session": "s1", "command": command, "ok": ok}
        say(json.dumps({**base, "mutation": "not-applied", "persistence": "none", **extra}))

    def fail(code):
        reply(False, error={"code": code, "message": "failed", "recovery": "Read again."})

    if "input" in params:
        text = (VAULT / params["input"]).read_text("utf-8")
    else:
        text = params.get("json", "{}")
    request = json.loads(text)
    (ROOT / "request.json").write_text(text, "utf-8")
    drawing = VAULT / request.get("path", "none")
    if command == "schema":
        action = params["action"]
        fields = {
            "create": ["requestId", "path", "elements"],
            "apply": ["requestId", "path", "expectedRevision", "operations"],
            "export": ["requestId", "path", "out"],
            "read": ["path"],
            "open": ["path"],
            "result": ["requestId"],
        }[action]
        schema = {"type": "object", "required": fields, "properties": {"command": {}}}
        if action == "create":
            kinds = {"enum": ["rectangle", "text", "arrow"]}
            item = {"required": ["type"], "properties": {"type": kinds}}
            schema["properties"]["elements"] = {"type": "array", "items": item}
        reply(data={"command": action, "jsonSchema": schema})
    if command == "result":
        receipt = ROOT / "receipt.json"
        if not receipt.exists():
            fail("OUTCOME_UNKNOWN")
        say(receipt.read_text("utf-8"))
    if command == "read":
        if not drawing.exists():
            fail("NOT_FOUND")
        if request["source"] == "live":
            fail("NOT_READY")
        reply(data={"revision": "disk:1", "total": 1, "types": {"rectangle": 1}})
    if command == "create":
        drawing.write_text("drawing", "utf-8")
        done = {
            "apiVersion": 1,
            "session": "s1",
            "command": "create",
            "ok": True,
            "mutation": "applied",
            "persistence": "saved",
            "target": {"path": request["path"]},
            "data": {"idMap": {"a": "real1"}},
        }
        if MODE == "lost-receipt":
            (ROOT / "receipt.json").write_text(json.dumps(done), "utf-8")
            say("")
        if MODE == "lost":
            say("")
        say(json.dumps(done))
    if command == "apply":
        if request["expectedRevision"] != "good":
            fail("STALE_REVISION")
        reply(mutation="applied", persistence="unsaved", revision="r2", data={})
    if command in ("export", "open", "help", "status"):
        reply(data={"ready": True})


def main():
    args = sys.argv[1:]
    with (ROOT / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\n")
    if MODE == "timeout":
        time.sleep(30)
    if MODE == "exit":
        raise SystemExit(3)
    if any(len(a.encode("utf-8")) > 4095 for a in args):
        raise SystemExit(0)
    if args[0] != "vault=test":
        say("Vault not found.")
    command = args[1]
    params = dict(a.split("=", 1) for a in args[2:] if "=" in a and a not in FLAGS)
    flags = {a for a in args[2:] if a in FLAGS}
    if MODE == "loading":
        count = len((ROOT / "calls.jsonl").read_text("utf-8").splitlines())
        if count < 3:
            say(f'Error: Command "{command}" not found.')
    if command.startswith("obsidian-excalidraw-plugin:"):
        if MODE == "no-plugin":
            say(f'Error: Command "{command}" not found. It may require a plugin to be enabled.')
        excalidraw(command.split(":")[1], params)

    if command == "help":
        raw = "" if MODE == "no-raw" else "    raw                 - Keep backslashes\n"
        say(f"  {args[2]}   Something\n    content=<text>  - Content\n{raw}")
    if command == "vault":
        say(str(VAULT))
    if command == "daily:path":
        say("2026-01-02.md")

    text = params.get("content", "")
    if "raw" not in flags or MODE == "no-raw":
        text = text.replace("\\n", "\n").replace("\\t", "\t")
    if command == "daily:append":
        params["path"] = "2026-01-02.md"
        (VAULT / params["path"]).touch()
    path = params.get("path", "")
    target = VAULT / path

    if command == "create":
        if not path.endswith(".md"):
            path += ".md"
        verb = "Created"
        if (VAULT / path).exists():
            if "overwrite" in flags:
                verb = "Overwrote"
            else:
                path = path[:-3] + " 1.md"
        if "template" in params:
            text = "from template"
        (VAULT / path).parent.mkdir(parents=True, exist_ok=True)
        (VAULT / path).write_bytes(text.encode("utf-8"))
        say(f"{verb}: {path}")
    if command in ("files", "folders"):
        base = VAULT / params.get("folder", "")
        found = sorted(p for p in base.rglob("*") if p.is_file() == (command == "files"))
        names = [p.relative_to(VAULT).as_posix() for p in found]
        say("\n".join(n for n in names if not n.startswith(".")))
    if command == "folder":
        say(f"path\t{path}" if target.is_dir() else f'Error: Folder "{path}" not found.')
    if command in ("search", "search:context", "tasks", "tags", "backlinks", "outline"):
        answer = ROOT / f"{command.replace(':', '-')}.txt"
        say(answer.read_text("utf-8") if answer.exists() else "No matches found.")

    if not target.is_file():
        say(f'Error: File "{path}" not found.')
    old = target.read_bytes().decode("utf-8")
    if command == "file":
        say(f"path\t{path}\nsize\t{target.stat().st_size}\nmodified\t1")
    if command == "read":
        say(old)
    if command in ("append", "daily:append"):
        if MODE == "fail-second-append" and "inline" in flags:
            say("Error: disk full")
        glue = "" if "inline" in flags else "\n"
        target.write_bytes((old + glue + text).encode("utf-8"))
        say(f"Appended to: {path}")
    if command == "prepend":
        glue = "" if "inline" in flags else "\n"
        head, body = "", old
        if old.startswith("---\n"):
            cut = old.index("\n---\n", 3) + 5
            head, body = old[:cut], old[cut:]
        target.write_bytes((head + text + glue + body).encode("utf-8"))
        say(f"Prepended to: {path}")
    if command == "delete":
        assert "permanent" not in flags
        (ROOT / "trash").mkdir(exist_ok=True)
        target.rename(ROOT / "trash" / target.name)
        say(f"Moved to trash: {path}")
    if command == "move":
        target.rename(VAULT / params["to"])
        say(f"Moved: {path} -> {params['to']}")
    if command == "rename":
        target.rename(target.with_name(params["name"]))
        say(f"Renamed: {path}")
    if command == "properties":
        say('{"title": "x"}' if "title" in old else "No frontmatter found.")
    if command.startswith("property:"):
        say(f"Set {params['name']}: ok" if command.endswith("set") else "Removed: x")
    if command == "task":
        say(f"Updated: {sorted(flags)} {params.get('status', '')}")
    say(f'Error: Command "{command}" not found.')


main()
