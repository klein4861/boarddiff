import subprocess
import tarfile
import tempfile
from pathlib import Path

from boarddiff.errors import BoarddiffError


def resolve_ref(ref: str) -> Path:
    """解析目录或 git 提交引用为本地目录路径。

    目录直接返回；git 引用通过 ``git archive`` 解压到临时目录后返回。
    """
    path = Path(ref)
    if path.is_dir():
        return path

    check = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", ref],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        raise BoarddiffError(f"无法解析 git 引用: {ref}")

    tmp = Path(tempfile.mkdtemp(prefix="boarddiff-git-"))
    archive = tmp / "snapshot.tar"
    subprocess.run(
        ["git", "archive", ref, "-o", str(archive)],
        capture_output=True,
        text=True,
        check=True,
    )
    with tarfile.open(archive) as tar:
        tar.extractall(tmp)
    archive.unlink(missing_ok=True)
    return tmp
