import subprocess

import pytest

from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref


def test_resolve_dir_returns_same_path(tmp_path):
    assert resolve_ref(str(tmp_path)) == tmp_path


def test_resolve_git_commit(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "a.txt").write_text("v1", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c1"],
        cwd=repo,
        check=True,
    )
    monkeypatch.chdir(repo)
    out = resolve_ref("HEAD")
    assert (out / "a.txt").read_text(encoding="utf-8") == "v1"


def test_epro2_file_gets_extraction_hint(tmp_path):
    source = tmp_path / "demo.epro2"
    source.write_bytes(b"not a zip")
    with pytest.raises(BoarddiffError) as exc:
        resolve_ref(str(source))
    message = str(exc.value)
    assert "epro2_pcb_extract.py" in message
    assert "--list" in message
    assert "boarddiff diff" in message


def test_eprj3_file_asks_for_parent_directory(tmp_path):
    source = tmp_path / "Demo.eprj3"
    source.write_text("{}", encoding="utf-8")
    with pytest.raises(BoarddiffError) as exc:
        resolve_ref(str(source))
    message = str(exc.value)
    assert "工程目录" in message
    assert str(tmp_path) in message
