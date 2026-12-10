import shutil
from pathlib import Path

from typer.testing import CliRunner

from boarddiff.cli import app

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"


def test_diff_command_on_same_dir():
    result = runner.invoke(app, ["diff", str(BASE), str(BASE), "--format", "markdown", "--skip-validate"])
    assert result.exit_code == 0
    assert "工程变更报告" in result.stdout


def test_diff_command_reports_r4_duplicate_designator(tmp_path):
    new_dir = tmp_path / "new"
    shutil.copytree(BASE, new_dir)
    sch_file = new_dir / "sch" / "SCH_1.esch2"
    sch_file.write_text(
        sch_file.read_text(encoding="utf-8").replace('"value":"R1"', '"value":"C1"'),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "diff",
            str(BASE),
            str(new_dir),
            "--format",
            "markdown",
            "--skip-validate",
        ],
    )

    assert result.exit_code == 0
    assert "风险提示" in result.stdout
    assert "[R4]" in result.stdout
    assert "位号重复" in result.stdout
