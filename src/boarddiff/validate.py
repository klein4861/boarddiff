import json
import shutil
import subprocess
from pathlib import Path

from boarddiff.errors import BoarddiffError
from boarddiff.lceda import find_lceda_pro
from boarddiff.provenance import read_provenance

_SUPPORTED_SUFFIXES = {".esch2", ".epcb2"}
_SEVERITY_ZH = {"error": "错误", "warning": "警告", "info": "信息"}


def validate_project(path: Path, lceda_pro: str = "lceda-pro") -> list[str]:
    """调用 lceda-pro ``format validate`` 校验工程，返回问题描述列表。"""
    root = Path(path)
    if root.is_file() and root.suffix.lower() == ".eprj3":
        raise BoarddiffError(
            "format.validate 不支持顶层 .eprj3 文件，请传入工程目录，或直接校验 .esch2/.epcb2 文件"
        )

    exe = find_lceda_pro() if lceda_pro == "lceda-pro" else shutil.which(lceda_pro)
    if exe is None:
        raise BoarddiffError(
            "未找到 lceda-pro / easyeda-pro，请安装嘉立创EDA专业版"
        )

    provenance = read_provenance(root)
    legacy_source = provenance.get("source_format") in {"epro2", "eprj2"}

    files = _collect_files(root)
    problems: list[str] = []
    for file in files:
        problems.extend(_validate_file(file, exe, legacy_source=legacy_source))
    return problems


def _collect_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root] if root.suffix.lower() in _SUPPORTED_SUFFIXES else []

    files: list[Path] = []
    for sub, pattern in (("sch", "*.esch2"), ("pcb", "*.epcb2")):
        subdir = root / sub
        if subdir.exists():
            files.extend(sorted(subdir.glob(pattern)))
    return files


def _validate_file(file: Path, exe: str, *, legacy_source: bool = False) -> list[str]:
    command = [exe, "format", "validate", str(file)]
    if legacy_source:
        command.extend(["--lenient", "true"])
    proc = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"退出码 {proc.returncode}"
        return [f"{file}: 校验失败: {detail}"]

    if data.get("ok") is False:
        message = (data.get("error") or {}).get("message") or f"退出码 {proc.returncode}"
        return [f"{file}: 校验失败: {message}"]

    value = data.get("value") or {}
    if value.get("ok", True):
        return []

    raw_problems = value.get("problems", [])
    ignored_codes = {"REF_DANGLING", "LINE_GROUP_DANGLING"} if legacy_source else set()
    return [
        _format_problem(file, item)
        for item in raw_problems
        if item.get("severity") == "error"
        and item.get("code") not in ignored_codes
    ]


def _format_problem(file: Path, item: dict) -> str:
    severity = _SEVERITY_ZH.get(item.get("severity"), item.get("severity", "unknown"))
    code = item.get("code", "")
    message = item.get("message", "")
    hint = item.get("hint", "")
    line = item.get("fileLine")

    location = str(file)
    if line is not None:
        location = f"{location}:{line}"

    text = f"{location}: {severity} {code}: {message}"
    if hint:
        text = f"{text}（{hint}）"
    return text
