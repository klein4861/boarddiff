"""Bridge boarddiff projects to the JLCEDA Pro desktop application."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from boarddiff.errors import BoarddiffError

_SUPPORTED_SUFFIXES = {".eprj", ".eprj2", ".eprj3", ".elib", ".epro", ".epro2"}
_DEFAULT_WINDOWS_PATHS = (
    Path(r"D:\lceda-pro\lceda-pro.exe"),
    Path(r"C:\Program Files\LCEDA Pro\lceda-pro.exe"),
    Path(r"C:\Program Files (x86)\LCEDA Pro\lceda-pro.exe"),
    Path(r"C:\Program Files\EasyEDA Pro\easyeda-pro.exe"),
    Path(r"C:\Program Files (x86)\EasyEDA Pro\easyeda-pro.exe"),
)


def find_lceda_pro() -> Path | None:
    """Locate the JLCEDA Pro CLI without requiring it to be on PATH."""
    configured = os.environ.get("LCEDA_PRO", "").strip()
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_file() else None

    for name in (
        "lceda-pro",
        "lceda-pro.exe",
        "easyeda-pro",
        "easyeda-pro.exe",
    ):
        found = shutil.which(name)
        if found:
            return Path(found)

    for path in _DEFAULT_WINDOWS_PATHS:
        if path.is_file():
            return path
    return None


def project_file(path: Path | str) -> Path:
    """Resolve a project directory/file to the path accepted by lceda-pro."""
    target = Path(path).expanduser()
    if target.is_dir():
        manifests = sorted(target.glob("*.eprj3"))
        if not manifests:
            raise BoarddiffError(
                f"工程目录中没有 .eprj3 清单文件：{target}"
            )
        return manifests[0]
    if not target.is_file():
        raise BoarddiffError(f"工程不存在：{target}")
    if target.suffix.lower() not in _SUPPORTED_SUFFIXES:
        raise BoarddiffError(f"嘉立创EDA 不支持该文件类型：{target}")
    return target


def open_project(path: Path | str, *, headless: bool = False) -> dict:
    """Open a project in JLCEDA Pro and return its session information."""
    exe = find_lceda_pro()
    if exe is None:
        raise BoarddiffError(
            "未找到 lceda-pro / easyeda-pro。请安装嘉立创EDA专业版，"
            "或设置环境变量 LCEDA_PRO 指向客户端可执行文件。"
        )

    target = project_file(path)
    command = [
        str(exe),
        "open",
        "--path",
        str(target),
        "--headless",
        "true" if headless else "false",
    ]
    proc = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    payload = _parse_payload(proc.stdout)
    if payload is None:
        _activate(exe)
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        payload = _parse_payload(proc.stdout)
    if payload is None:
        detail = (
            proc.stderr.strip()
            or proc.stdout.strip()
            or f"退出码 {proc.returncode}"
        )
        raise BoarddiffError(f"嘉立创EDA 返回了无法解析的结果：{detail}")
    if payload.get("ok") is False:
        error = payload.get("error") or {}
        message = error.get("message") or "打开工程失败"
        code = error.get("code")
        prefix = f"{code}: " if code else ""
        raise BoarddiffError(
            f"嘉立创EDA 打开失败：{prefix}{message}。"
            "若服务未启动，请先运行 lceda-pro activate。"
        )
    value = payload.get("value")
    if not isinstance(value, dict):
        raise BoarddiffError("嘉立创EDA 未返回会话信息")
    return value


def _activate(exe: Path) -> None:
    try:
        subprocess.run(
            [str(exe), "activate"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return
    time.sleep(2)


def invoke(
    session_id: str,
    code: str,
    *,
    timeout_ms: int = 60000,
) -> object:
    """Run a small snippet in a JLCEDA Pro session and return its value."""
    exe = find_lceda_pro()
    if exe is None:
        raise BoarddiffError(
            "未找到 lceda-pro / easyeda-pro，无法调用嘉立创EDA。"
        )
    proc = subprocess.run(
        [
            str(exe),
            "invoke",
            "--session",
            session_id,
            "--code",
            code,
            "--timeout",
            str(timeout_ms),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    payload = _parse_payload(proc.stdout)
    if payload is None:
        detail = (
            proc.stderr.strip()
            or proc.stdout.strip()
            or f"退出码 {proc.returncode}"
        )
        raise BoarddiffError(f"嘉立创EDA 返回了无法解析的结果：{detail}")
    if payload.get("ok") is False:
        error = payload.get("error") or {}
        message = error.get("message") or "调用失败"
        code_name = error.get("code")
        prefix = f"{code_name}: " if code_name else ""
        raise BoarddiffError(f"嘉立创EDA 调用失败：{prefix}{message}")
    return payload.get("value")


def export_project_epro2(
    session_id: str,
    destination: Path | str,
    *,
    name: str = "",
    project_uuid: str = "",
) -> Path:
    """Use JLCEDA Pro itself to export the open project as an .epro2 package."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    stem = name or target.stem
    if project_uuid:
        getter = (
            "eda.sys_FileManager.getProjectFileByProjectUuid("
            f"{json.dumps(project_uuid)}, {json.dumps(stem)}, "
            'undefined, "epro2")'
        )
    else:
        getter = (
            "eda.sys_FileManager.getProjectFile("
            f"{json.dumps(stem)}, undefined, \"epro2\")"
        )
    js = (
        f"const f = await {getter};"
        'if (!f) throw new Error("工程导出失败：未取得工程文件");'
        "const ok = await eda.sys_FileSystem.saveFileToFileSystem("
        f"{json.dumps(str(target))}, f);"
        "return {ok, name: f.name, size: f.size};"
    )
    value = None
    last_error: BoarddiffError | None = None
    for delay in (0.0, 0.6, 1.2):
        if delay:
            time.sleep(delay)
        try:
            value = invoke(session_id, js)
            break
        except BoarddiffError as exc:
            last_error = exc
    if value is None and last_error is not None:
        raise last_error
    if not isinstance(value, dict) or not value.get("ok"):
        raise BoarddiffError(f"嘉立创EDA 工程导出失败：{target}")
    if not target.is_file():
        raise BoarddiffError(f"嘉立创EDA 未生成工程文件：{target}")
    return target


def close_session(session_id: str) -> None:
    """Close a CLI-opened session without touching user-opened windows."""
    exe = find_lceda_pro()
    if exe is None:
        return
    subprocess.run(
        [str(exe), "session", "close", session_id],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _parse_payload(text: str) -> dict | None:
    text = text.strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
        return payload if isinstance(payload, dict) else None
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return None


def open_hint(result: dict) -> str:
    """Build a short, actionable message after a successful open."""
    session = result.get("sessionId") or "未知"
    path = result.get("path") or ""
    mode = "后台" if result.get("headless") else "可见窗口"
    suffix = Path(str(path)).suffix.lower()
    if suffix == ".eprj3":
        sync_hint = (
            "在嘉立创中保存后，.eprj3 磁盘文件会自动更新；"
            "回到 boarddiff 执行 projects 即可读取最新内容。"
        )
    elif suffix in {".epro2", ".epro"}:
        sync_hint = (
            "这是打包工程，适合在嘉立创中查看/另存；"
            "需要 CLI 对比时先运行 boarddiff projects，"
            "再执行 extract <编号> --list 提取 PCB。"
        )
    elif suffix == ".eprj2":
        sync_hint = (
            "这是旧版工程；需要 CLI 对比时可执行 "
            "extract-eprj2 <文件> 转为 .eprj3。"
        )
    else:
        sync_hint = "保存后回到 boarddiff 重新扫描即可读取最新文件。"
    lines = [
        f"✓ 已在嘉立创EDA 打开（{mode}）",
        f"  工程：{path}",
        f"  会话：{session}",
        f"  提示：{sync_hint}",
    ]
    return "\n".join(lines)
