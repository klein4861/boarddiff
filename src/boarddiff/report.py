import json
from dataclasses import asdict
from io import StringIO

from rich.console import Console
from rich.table import Table

from boarddiff.diff import DiffResult
from boarddiff.model import Component
from boarddiff.risk import RiskFinding

SCH_COORD_MM = 0.254  # 原理图坐标单位 0.01 inch，换算为 mm


def render_terminal(
    result: DiffResult,
    findings: list[RiskFinding] | None = None,
    ai_summary: str | None = None,
) -> str:
    buffer = StringIO()
    console = Console(file=buffer, force_terminal=False, width=120)

    console.print("# 工程变更报告")
    console.print()

    console.print("## 文件变更")
    _print_file_changes(console, result)
    console.print()

    console.print("## 元件变更")
    console.print(f"新增: {len(result.components.added)}")
    console.print(f"删除: {len(result.components.removed)}")
    console.print(f"修改: {len(result.components.modified)}")
    for change in result.components.modified:
        for field_name, (old_value, new_value) in change.fields.items():
            console.print(
                f"  {change.designator}: {field_name} "
                f"{_format_field_value(field_name, old_value)} -> "
                f"{_format_field_value(field_name, new_value)}"
            )
    console.print()

    console.print("## 网络变更")
    console.print(f"新增: {', '.join(result.nets.added) if result.nets.added else '无'}")
    console.print(f"删除: {', '.join(result.nets.removed) if result.nets.removed else '无'}")
    console.print(f"修改: {len(result.nets.modified)}")
    console.print()

    console.print("## PCB 变更")
    console.print(f"走线新增: {result.pcb.tracks_added}")
    console.print(f"走线删除: {result.pcb.tracks_removed}")
    console.print(f"过孔新增: {result.pcb.vias_added}")
    console.print(f"过孔删除: {result.pcb.vias_removed}")
    for net, (added, removed) in sorted(result.pcb.net_stats.items()):
        console.print(f"  {net}: 新增 {added}, 删除 {removed}")
    console.print()

    console.print("## 解析警告")
    if result.parse_warnings:
        for warning in result.parse_warnings:
            console.print(f"  {warning}")
    else:
        console.print("  无")
    console.print()

    console.print("## 风险提示")
    for finding in findings or []:
        designators = (
            ", ".join(finding.designators) if finding.designators else "-"
        )
        console.print(
            f"  [{finding.rule}] {finding.severity}: "
            f"{finding.message}（{designators}）"
        )
    if not findings:
        console.print("  无")

    if ai_summary:
        console.print()
        console.print("## AI 变更摘要")
        console.print(f"  {ai_summary}")

    return buffer.getvalue()


def render_markdown(
    result: DiffResult,
    findings: list[RiskFinding] | None = None,
    ai_summary: str | None = None,
) -> str:
    lines: list[str] = ["# 工程变更报告", ""]

    lines.append("## 文件变更")
    lines.append("")
    lines.append("### 新增文件")
    lines.extend(_bullet_list(result.files_added))
    lines.append("")
    lines.append("### 删除文件")
    lines.extend(_bullet_list(result.files_removed))
    lines.append("")

    lines.append("## 元件变更")
    lines.append("")
    lines.append("### 新增元件")
    lines.extend(_component_table(
        ["位号", "LCSC", "器件", "封装", "X (mm)", "Y (mm)"],
        result.components.added,
    ))
    lines.append("")
    lines.append("### 删除元件")
    lines.extend(_component_table(
        ["位号", "LCSC", "器件", "封装", "X (mm)", "Y (mm)"],
        result.components.removed,
    ))
    lines.append("")
    lines.append("### 修改元件")
    lines.extend(_modified_table(result))
    lines.append("")

    lines.append("## 网络变更")
    lines.append("")
    lines.append("### 新增网络")
    lines.extend(_bullet_list(result.nets.added))
    lines.append("")
    lines.append("### 删除网络")
    lines.extend(_bullet_list(result.nets.removed))
    lines.append("")
    lines.append("### 修改网络")
    if result.nets.modified:
        lines.extend(
            f"- {item['name']}: 新增引脚 {len(item['pins_added'])}, "
            f"删除引脚 {len(item['pins_removed'])}"
            for item in result.nets.modified
        )
    else:
        lines.append("- 无")
    lines.append("")

    lines.append("## PCB 变更")
    lines.append("")
    lines.append(f"- 新增走线: {result.pcb.tracks_added}")
    lines.append(f"- 删除走线: {result.pcb.tracks_removed}")
    lines.append(f"- 新增过孔: {result.pcb.vias_added}")
    lines.append(f"- 删除过孔: {result.pcb.vias_removed}")
    for net, (added, removed) in sorted(result.pcb.net_stats.items()):
        lines.append(f"- 网络 {net}: 新增 {added}, 删除 {removed}")
    lines.append("")

    lines.append("## 解析警告")
    lines.append("")
    lines.extend(_bullet_list(result.parse_warnings))
    lines.append("")

    lines.append("## 风险提示")
    lines.append("")
    for finding in findings or []:
        designators = (
            ", ".join(finding.designators) if finding.designators else "-"
        )
        lines.append(
            f"- **[{finding.rule}] {finding.severity}** "
            f"{finding.message}（{designators}）"
        )
    if not findings:
        lines.append("- 无")

    if ai_summary:
        lines.append("")
        lines.append("## AI 变更摘要")
        lines.append("")
        lines.append(ai_summary)

    return "\n".join(lines).rstrip() + "\n"


def render_json(result: DiffResult, ai_summary: str | None = None) -> str:
    data = asdict(result)
    if ai_summary:
        data["ai_summary"] = ai_summary
    return json.dumps(data, ensure_ascii=False, indent=2)


def _print_file_changes(console: Console, result: DiffResult) -> None:
    console.print("新增:")
    for path in result.files_added:
        console.print(f"  {path}")
    if not result.files_added:
        console.print("  无")
    console.print("删除:")
    for path in result.files_removed:
        console.print(f"  {path}")
    if not result.files_removed:
        console.print("  无")


def _component_table(headers: list[str], components: list[Component]) -> list[str]:
    lines: list[str] = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for component in components:
        x_mm = _coord_mm(component.attrs.get("x"))
        y_mm = _coord_mm(component.attrs.get("y"))
        lines.append(
            "| "
            + " | ".join(
                [
                    component.designator,
                    component.lcsc,
                    component.device_name,
                    component.footprint,
                    x_mm,
                    y_mm,
                ]
            )
            + " |"
        )
    if not components:
        lines.append("| " + " | ".join("" for _ in headers) + " |")
    return lines


def _modified_table(result: DiffResult) -> list[str]:
    headers = ["位号", "字段", "原值", "新值"]
    lines: list[str] = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for change in result.components.modified:
        for field_name, (old_value, new_value) in change.fields.items():
            lines.append(
                "| "
                + " | ".join(
                    [
                        change.designator,
                        field_name,
                        _format_field_value(field_name, old_value),
                        _format_field_value(field_name, new_value),
                    ]
                )
                + " |"
            )
    if not result.components.modified:
        lines.append("| " + " | ".join("" for _ in headers) + " |")
    return lines


def _bullet_list(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items] if items else ["- 无"]


def _coord_mm(value) -> str:
    if value is None:
        return ""
    try:
        return f"{float(value) * SCH_COORD_MM:.3f} mm"
    except (TypeError, ValueError):
        return str(value)


def _format_field_value(field_name: str, value: str) -> str:
    if field_name in ("attrs.x", "attrs.y"):
        return _coord_mm(value)
    return value
