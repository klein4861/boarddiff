import shutil
from pathlib import Path

from typer.testing import CliRunner

from boarddiff.cli import app
from boarddiff.discovery import discover_projects

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"
CASE2 = Path(__file__).parent / "fixtures" / "basic_v2" / "case2"


def _prepare(tmp_path: Path) -> None:
    shutil.copytree(BASE, tmp_path / "old")
    shutil.copytree(CASE2, tmp_path / "new")


def test_projects_lists_local_candidates(tmp_path, monkeypatch):
    _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["projects"])
    assert result.exit_code == 0
    assert "eprj3" in result.stdout
    assert "old" in result.stdout
    assert "new" in result.stdout


def test_compare_selects_by_index(tmp_path, monkeypatch):
    _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    candidates = discover_projects(tmp_path)
    old = next(item for item in candidates if item.label == "old")
    new = next(item for item in candidates if item.label == "new")
    result = runner.invoke(
        app,
        [
            "compare",
            "--old",
            str(old.index),
            "--new",
            str(new.index),
            "--skip-validate",
            "--no-color",
        ],
    )
    assert result.exit_code == 0
    assert "工程变更审查" in result.stdout
    assert "R3" in result.stdout


def test_compare_pick_prompts_for_indices(tmp_path, monkeypatch):
    _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    candidates = discover_projects(tmp_path)
    old = next(item for item in candidates if item.label == "old")
    new = next(item for item in candidates if item.label == "new")
    result = runner.invoke(
        app,
        ["compare", "--pick", "--skip-validate", "--no-color"],
        input=f"{old.index}\n{new.index}\n",
    )
    assert result.exit_code == 0
    assert "工程变更审查" in result.stdout


def test_extract_eprj3_prints_project_directory(tmp_path, monkeypatch):
    _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    candidates = discover_projects(tmp_path)
    old = next(item for item in candidates if item.label == "old")
    result = runner.invoke(app, ["extract", str(old.index)])
    assert result.exit_code == 0
    assert "工程目录" in result.stdout
    assert str(old.path) in result.stdout


def test_open_selected_project_in_lceda(tmp_path, monkeypatch):
    _prepare(tmp_path)
    monkeypatch.chdir(tmp_path)
    candidates = discover_projects(tmp_path)
    old = next(item for item in candidates if item.label == "old")
    seen = {}

    def fake_open(path, *, headless=False):
        seen["path"] = Path(path)
        seen["headless"] = headless
        return {
            "sessionId": "s1",
            "path": str(Path(path) / "old.eprj3"),
            "headless": headless,
        }

    monkeypatch.setattr("boarddiff.cli.open_project", fake_open)
    result = runner.invoke(app, ["open", str(old.index)])

    assert result.exit_code == 0
    assert seen["path"] == old.path
    assert seen["headless"] is False
    assert "已在嘉立创EDA 打开" in result.stdout


def test_open_accepts_positional_path(tmp_path, monkeypatch):
    _prepare(tmp_path)
    project = tmp_path / "old"
    seen = {}

    def fake_open(path, *, headless=False):
        seen["path"] = Path(path)
        return {
            "sessionId": "s1",
            "path": str(project / "old.eprj3"),
            "headless": headless,
        }

    monkeypatch.setattr("boarddiff.cli.open_project", fake_open)
    result = runner.invoke(app, ["open", str(project)])

    assert result.exit_code == 0
    assert seen["path"] == project
    assert "已在嘉立创EDA 打开" in result.stdout
