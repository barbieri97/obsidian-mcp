import logging
import subprocess

import pytest

import obsidian_mcp.cli as cli_module
from obsidian_mcp.cli import MAX_ARG_BYTES, clean_error, is_empty_notice
from obsidian_mcp.errors import CommandNotFound, ObsidianError, OutcomeUnknown


def test_invocation(fake, monkeypatch):
    seen = {}
    real = subprocess.run

    def spy(argv, **kwargs):
        seen.update(kwargs, argv=argv)
        return real(argv, **kwargs)

    monkeypatch.setattr(cli_module.subprocess, "run", spy)
    fake.put("a.md", "x")
    fake.cli().run("read", "path=a.md")
    assert fake.calls() == [["vault=test", "read", "path=a.md"]]
    assert isinstance(seen["argv"], list)
    assert not seen.get("shell")
    assert seen["stdin"] == subprocess.DEVNULL
    assert seen["timeout"] == 30.0


def test_shell_characters_are_literal(fake):
    value = 'path=%PATH% $HOME `x` "q" & | > ^ \\ ção 😀 \\"'
    with pytest.raises(ObsidianError):
        fake.cli().run("read", value)
    assert fake.calls()[0][2] == value


def test_error_with_exit_code_zero(fake):
    with pytest.raises(ObsidianError, match='File "x.md" not found'):
        fake.cli().run("read", "path=x.md")


def test_unknown_vault(fake):
    with pytest.raises(ObsidianError, match="Vault not found"):
        fake.cli(vault="other").run("files")


def test_nonzero_exit(fake):
    fake.mode("exit")
    with pytest.raises(OutcomeUnknown, match="code 3"):
        fake.cli().run("files")


def test_timeout(fake):
    fake.mode("timeout")
    with pytest.raises(OutcomeUnknown, match="read the target"):
        fake.cli(timeout=1).run("files")
    assert len(fake.calls()) == 1


def test_missing_launcher(fake):
    cli = fake.cli()
    cli._command = [str(fake.root / "missing")]
    with pytest.raises(ObsidianError, match="Could not start"):
        cli.run("files")


def test_waits_for_loading_vault(fake):
    fake.mode("loading")
    fake.put("a.md", "x")
    assert fake.cli().run("files").strip() == "a.md"
    assert len(fake.calls()) == 3


def test_unknown_command(fake, monkeypatch):
    monkeypatch.setattr(cli_module, "READY_WAIT", 0)
    fake.put("a.md", "x")
    with pytest.raises(CommandNotFound):
        fake.cli().run("nope", "path=a.md")


def test_argument_limit_is_in_bytes(fake):
    room = MAX_ARG_BYTES - len("path=")
    with pytest.raises(ObsidianError, match="not found"):
        fake.cli().run("read", "path=" + "a" * room)
    before = len(fake.calls())
    with pytest.raises(ObsidianError, match="4095"):
        fake.cli().run("read", "path=" + "é" * (room // 2 + 1))
    assert len(fake.calls()) == before


@pytest.mark.parametrize("bad", ["a\x00b", "a\ud800b"])
def test_unsendable_text(fake, bad):
    with pytest.raises(ObsidianError):
        fake.cli().run("read", f"path={bad}")
    assert not fake.calls()


def test_silent_write_is_not_success(fake):
    with pytest.raises(OutcomeUnknown, match="no confirmation"):
        fake.cli().write("files")


def test_errors_hide_local_paths():
    assert "ada" not in clean_error(
        "Error: EPERM: failed 'C:\\Users\\ada\\v\\a.md' -> '/home/ada/b'"
    )
    assert "folder does not exist" in clean_error("Error: ENOENT: rename 'C:\\Users\\ada\\a.md'")


def test_empty_notice():
    assert is_empty_notice("No matches found.\n")
    assert not is_empty_notice("No matches found.md\nOther.md")


def test_logs_have_no_arguments_or_content(fake, caplog):
    fake.put("secret-name.md", "secret-text")
    logger = logging.getLogger("obsidian_mcp")
    logger.addHandler(caplog.handler)
    caplog.set_level(logging.DEBUG)
    try:
        fake.cli().run("read", "path=secret-name.md")
    finally:
        logger.removeHandler(caplog.handler)
    assert "read exit=0" in caplog.text
    assert "secret" not in caplog.text
