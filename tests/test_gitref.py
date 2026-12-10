import subprocess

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
