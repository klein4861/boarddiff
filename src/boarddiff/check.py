import json
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from boarddiff.diff import DiffResult
from boarddiff.errors import BoarddiffError
from boarddiff.model import Project

_EDITOR_CONNECT_ERROR = "无法连接编辑器，建议去掉 --with-editor"
_INVALID_NET_CHARS = frozenset({" ", ","})


@dataclass
class CheckFinding:
    code: str
    message: str
    page: str
    designators: list[str] = field(default_factory=list)


def run_checks(project: Project, changed: list[str]) -> list[CheckFinding]:
    """对变更相关范围执行 C1-C4 文件级回归检查。"""
    findings: list[CheckFinding] = []
    changed_set = _normalize_changed(changed)

    for page, schematic in project.schematics.items():
        for net in schematic.nets:
            if len(net.pins) != 1:
                continue
            designator = net.pins[0][0]
            if not _in_changed(designator, page, changed_set):
                continue
            findings.append(
                CheckFinding(
                    code="C1",
                    message=f"单引脚网络: {net.name}",
                    page=page,
                    designators=[designator],
                )
            )

    findings.extend(_check_designators(project, changed_set))

    for page, schematic in project.schematics.items():
        for net in schematic.nets:
            if not _net_name_invalid(net.name):
                continue
            changed_pins = sorted(
                {
                    designator
                    for designator, _pin in net.pins
                    if _in_changed(designator, page, changed_set)
                }
            )
            if not changed_pins:
                continue
            findings.append(
                CheckFinding(
                    code="C3",
                    message=f"网络名非法: {net.name!r}",
                    page=page,
                    designators=changed_pins,
                )
            )

    for page, schematic in project.schematics.items():
        for component in schematic.components:
            if component.lcsc:
                continue
            if not _in_changed(component.designator, page, changed_set):
                continue
            findings.append(
                CheckFinding(
                    code="C4",
                    message=f"元件 {component.designator} 缺少 LCSC 号",
                    page=page,
                    designators=[component.designator],
                )
            )

    return findings


def changed_designators(result: DiffResult) -> list[str]:
    """从 DiffResult 收集发生变更的位号。"""
    changed: set[str] = set()
    for component in result.components.added:
        if component.designator.strip():
            changed.add(component.designator.strip())
    for change in result.components.modified:
        if change.designator.strip():
            changed.add(change.designator.strip())
    return sorted(changed)


def run_editor_check(path: Path, lceda_pro: str = "lceda-pro") -> CheckFinding:
    """经 ``lceda-pro invoke`` 调用 ``sch_Drc.check``，返回 C5 门禁结果。"""
    exe = shutil.which(lceda_pro)
    if exe is None:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    project_file = _project_file(path)
    session = _open_session(exe, project_file)
    try:
        passed = _invoke_sch_drc(exe, session)
    finally:
        _close_session(exe, session)
    return CheckFinding(
        code="C5",
        message="编辑器 DRC 通过" if passed else "编辑器 DRC 未通过",
        page="",
        designators=[],
    )


def _project_file(path: Path) -> Path:
    path = Path(path)
    if path.is_file():
        return path
    matches = sorted(path.glob("*.eprj3"))
    if not matches:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    return matches[0]


def _check_designators(
    project: Project, changed_set: set[str]
) -> list[CheckFinding]:
    findings: list[CheckFinding] = []

    # 位号缺失无法与 changed 位号建立对应关系，故直接报告。
    for page, schematic in project.schematics.items():
        missing = [
            component
            for component in schematic.components
            if not component.designator.strip()
        ]
        if missing:
            findings.append(
                CheckFinding(
                    code="C2",
                    message=f"元件位号为空（{len(missing)} 个）",
                    page=page,
                    designators=[],
                )
            )

    counts = Counter(
        component.designator.strip()
        for schematic in project.schematics.values()
        for component in schematic.components
        if component.designator.strip()
    )
    duplicated = sorted(
        designator for designator, count in counts.items() if count > 1
    )
    for designator in duplicated:
        pages = sorted(
            page
            for page, schematic in project.schematics.items()
            if any(
                component.designator.strip() == designator
                for component in schematic.components
            )
        )
        if not any(
            _in_changed(designator, page, changed_set) for page in pages
        ):
            continue
        findings.append(
            CheckFinding(
                code="C2",
                message=f"位号重复: {designator}",
                page=",".join(pages),
                designators=[designator],
            )
        )

    return findings


def _normalize_changed(changed: list[str]) -> set[str]:
    result: set[str] = set()
    for item in changed:
        designator = str(item).strip()
        if not designator:
            continue
        result.add(designator)
        if ":" in designator:
            result.add(designator.split(":", 1)[1])
    return result


def _in_changed(designator: str, page: str, changed_set: set[str]) -> bool:
    if not designator:
        return False
    if designator in changed_set:
        return True
    if page and f"{page}:{designator}" in changed_set:
        return True
    return False


def _net_name_invalid(name: str) -> bool:
    if not name:
        return True
    return any(char in _INVALID_NET_CHARS for char in name)


def _open_session(exe: str, path: Path) -> str:
    try:
        proc = subprocess.run(
            [exe, "open", "--path", str(path), "--headless", "true"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise BoarddiffError(_EDITOR_CONNECT_ERROR) from None

    data = _parse_envelope(proc)
    if data.get("ok") is not True:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    value = data.get("value") or {}
    session = value.get("sessionId")
    if not session:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    return str(session)


def _invoke_sch_drc(exe: str, session: str) -> bool:
    code = "return await eda.sch_Drc.check(true, false, false);"
    try:
        proc = subprocess.run(
            [exe, "invoke", "--session", session, "--code", code],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise BoarddiffError(_EDITOR_CONNECT_ERROR) from None

    data = _parse_envelope(proc)
    if data.get("ok") is not True:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    return _parse_drc_passed(data.get("value"))


def _parse_drc_passed(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.strip().lower() in {"false", "0", "no"}:
            return False
        return True
    return bool(value)


def _close_session(exe: str, session: str) -> None:
    try:
        subprocess.run(
            [exe, "session", "close", "--session", session],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def _parse_envelope(proc: subprocess.CompletedProcess) -> dict:
    if proc.returncode != 0:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise BoarddiffError(_EDITOR_CONNECT_ERROR) from None
    if not isinstance(data, dict):
        raise BoarddiffError(_EDITOR_CONNECT_ERROR)
    return data
