import sys

import pytest

from obsidian_mcp.config import Config, ConfigError, find_cli, load_config
from obsidian_mcp.errors import ObsidianError
from obsidian_mcp.paths import file_name, file_path, folder_path, note_path


def test_defaults():
    assert load_config({"OBSIDIAN_VAULT": " My Vault "}) == Config("My Vault", None, False, 30.0)


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"OBSIDIAN_VAULT": " "},
        {"OBSIDIAN_VAULT": "v", "OBSIDIAN_READ_ONLY": "ture"},
        {"OBSIDIAN_VAULT": "v", "OBSIDIAN_TIMEOUT": "0"},
        {"OBSIDIAN_VAULT": "v", "OBSIDIAN_TIMEOUT": "nan"},
        {"OBSIDIAN_VAULT": "v", "OBSIDIAN_TIMEOUT": "soon"},
    ],
)
def test_invalid_config(env):
    with pytest.raises(ConfigError):
        load_config(env)


@pytest.mark.parametrize("value", ["1", "TRUE", "yes", "On"])
def test_read_only(value):
    assert load_config({"OBSIDIAN_VAULT": "v", "OBSIDIAN_READ_ONLY": value}).read_only


def test_explicit_cli(tmp_path):
    launcher = tmp_path / "Obsidian.com"
    launcher.touch()
    launcher.chmod(0o755)
    assert find_cli(Config("v", str(launcher)), {}) == str(launcher)
    assert find_cli(Config("v", str(tmp_path / "missing.com")), {}) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows launcher rule")
def test_windows_refuses_gui_executable(tmp_path):
    launcher = tmp_path / "Obsidian.exe"
    launcher.touch()
    assert find_cli(Config("v", str(launcher)), {}) is None


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/x.md",
        "\\\\server\\x.md",
        "C:\\x.md",
        "C:x.md",
        "~/x.md",
        "../x.md",
        "a/../../x.md",
        "a\\..\\x.md",
        "a//x.md",
        "./x.md",
        ".obsidian/app.json",
        "a/.trash/x.md",
        "a\nb.md",
        "a\x00.md",
        "a /x.md",
        "a./x.md",
        "folder/",
        "noext",
    ],
)
def test_rejected_paths(path):
    with pytest.raises(ObsidianError):
        file_path(path)


def test_accepted_paths():
    assert file_path("Notas\\Ação 1.md") == "Notas/Ação 1.md"
    assert file_path("v1.2/a..b.md") == "v1.2/a..b.md"
    assert folder_path("/") is None
    assert folder_path("A/B/") == "A/B"


@pytest.mark.parametrize("path", ["a.json", "a.canvas", "d.excalidraw.md"])
def test_note_path_only_plain_markdown(path):
    with pytest.raises(ObsidianError):
        note_path(path)


@pytest.mark.parametrize("name", ["a/b", "..", ".hidden", "a\\b"])
def test_rejected_names(name):
    with pytest.raises(ObsidianError):
        file_name(name)
