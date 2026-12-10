import re
from pathlib import Path

from typer.testing import CliRunner

from boarddiff.cli import app

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"


def test_help_lists_verbose_and_no_color():
    result = runner.invoke(app, ["diff", "--help"])
    assert result.exit_code == 0
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
    assert "--verbose" in plain
    assert "--no-color" in plain


def test_diff_terminal_is_plain_without_ansi():
    result = runner.invoke(
        app,
        ["diff", str(BASE), str(BASE), "--skip-validate", "--no-color"],
    )
    assert result.exit_code == 0
    assert "工程变更审查" in result.stdout
    assert "\x1b[" not in result.stdout


def test_output_file_has_no_ansi(tmp_path):
    output = tmp_path / "report.txt"
    result = runner.invoke(
        app,
        [
            "diff",
            str(BASE),
            str(BASE),
            "--skip-validate",
            "--output",
            str(output),
        ],
    )
    assert result.exit_code == 0
    text = output.read_text(encoding="utf-8")
    assert "\x1b[" not in text
    assert "工程变更审查" in text


def test_no_color_env_is_respected(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    result = runner.invoke(
        app,
        ["diff", str(BASE), str(BASE), "--skip-validate"],
    )
    assert result.exit_code == 0
    assert "\x1b[" not in result.stdout


def test_epro2_input_shows_actionable_hint_without_traceback(tmp_path):
    source = tmp_path / "demo.epro2"
    source.write_bytes(b"not a zip")
    result = runner.invoke(
        app,
        ["diff", str(source), str(source), "--skip-validate"],
    )
    assert result.exit_code == 1
    assert "epro2_pcb_extract.py" in result.output
    assert "--list" in result.output
    assert "Traceback" not in result.output
