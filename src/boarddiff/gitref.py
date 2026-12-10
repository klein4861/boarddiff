import subprocess
import tarfile
import tempfile
from pathlib import Path

from boarddiff.errors import BoarddiffError


def _epro2_hint(path: Path) -> str:
    return (
        f"检测到嘉立创 EDA 打包工程：{path.name}\n"
        "boarddiff 不能直接对比 .epro2，请先提取其中的 PCB 为 .eprj3 目录。\n\n"
        "1) 列出 PCB：\n"
        f'   python scripts/epro2_pcb_extract.py "{path}" --list\n'
        "2) 导出两块 PCB：\n"
        f'   python scripts/epro2_pcb_extract.py "{path}" --uuid <uuidA> --name pcbA --out tmp_compare\n'
        f'   python scripts/epro2_pcb_extract.py "{path}" --uuid <uuidB> --name pcbB --out tmp_compare\n'
        "3) 对比：\n"
        "   boarddiff diff tmp_compare/pcbA tmp_compare/pcbB --skip-validate"
    )


def _eprj3_file_hint(path: Path) -> str:
    return (
        f"输入是 .eprj3 文件，不是工程目录：{path}\n"
        f"请传入它所在的目录：{path.parent}"
    )


def resolve_ref(ref: str) -> Path:
    """解析目录或 git 提交引用为本地目录路径。

    目录直接返回；git 引用通过 ``git archive`` 解压到临时目录后返回。
    """
    path = Path(ref)
    if path.is_dir():
        return path
    if path.is_file():
        suffix = path.suffix.lower()
        if suffix == ".epro2":
            raise BoarddiffError(_epro2_hint(path))
        if suffix == ".eprj3":
            raise BoarddiffError(_eprj3_file_hint(path))
        raise BoarddiffError(
            f"输入是文件，不是工程目录：{path}\n"
            "请传入包含 .eprj3 的工程目录，或使用 git 引用（如 HEAD~1）。"
        )

    check = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", ref],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        suffix = path.suffix.lower()
        if suffix == ".epro2":
            raise BoarddiffError(_epro2_hint(path))
        if suffix == ".eprj3":
            raise BoarddiffError(_eprj3_file_hint(path))
        raise BoarddiffError(
            f"无法解析工程目录或 git 引用：{ref}\n"
            "请传入包含 .eprj3 的工程目录，或 git 引用（如 HEAD~1）。"
        )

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
