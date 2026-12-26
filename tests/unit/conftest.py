import json
import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client

from obsidian_mcp.cli import ObsidianCLI
from obsidian_mcp.config import Config
from obsidian_mcp.server import build_server

FAKE = Path(__file__).parents[1] / "fake_cli.py"


class Fake:
    """A scratch vault behind the fake CLI."""

    def __init__(self, root: Path, monkeypatch) -> None:
        self.root = root
        self.vault = root / "vault"
        self.vault.mkdir()
        self._env = monkeypatch
        monkeypatch.setenv("FAKE_ROOT", str(root))
        monkeypatch.delenv("FAKE_MODE", raising=False)
        self.config = Config(vault="test")

    def mode(self, name: str) -> None:
        self._env.setenv("FAKE_MODE", name)

    def cli(self, **changes) -> ObsidianCLI:
        config = Config(**{**vars(self.config), **changes})
        return ObsidianCLI(config, [sys.executable, "-I", str(FAKE)])

    def calls(self) -> list[list[str]]:
        log = self.root / "calls.jsonl"
        return [json.loads(x) for x in log.read_text("utf-8").splitlines()] if log.exists() else []

    def put(self, path: str, text: str) -> None:
        target = self.vault / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    def get(self, path: str) -> str:
        return (self.vault / path).read_bytes().decode("utf-8")

    def answer(self, command: str, text: str) -> None:
        (self.root / f"{command}.txt").write_text(text, "utf-8")

    def tool(self, tool: str, /, read_only: bool = False, **arguments):
        """Call one tool through a real in-memory MCP client."""

        async def go():
            server = build_server(Config("test", read_only=read_only), self.cli())
            async with Client(server, raise_exceptions=True) as client:
                return await client.call_tool(tool, arguments)

        return anyio.run(go)

    def ok(self, tool: str, /, **arguments):
        result = self.tool(tool, **arguments)
        assert not result.is_error, result.content[0].text
        return json.loads(result.content[0].text)

    def error(self, tool: str, /, **arguments) -> str:
        result = self.tool(tool, **arguments)
        assert result.is_error, result.content
        return result.content[0].text


@pytest.fixture
def fake(tmp_path, monkeypatch):
    return Fake(tmp_path, monkeypatch)
