from pathlib import Path

from typer.testing import CliRunner

from boarddiff.cli import app

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"


def test_diff_command_on_same_dir():
    result = runner.invoke(app, ["diff", str(BASE), str(BASE), "--format", "markdown"])
    assert result.exit_code == 0
    assert "工程变更报告" in result.stdout
