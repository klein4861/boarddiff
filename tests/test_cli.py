from typer.testing import CliRunner
from boarddiff.cli import app

runner = CliRunner()

def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.stdout

def test_help_lists_diff():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "diff" in result.stdout


def test_no_args_in_non_tty_prints_help():
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "diff" in result.stdout
    assert "repl" in result.stdout
