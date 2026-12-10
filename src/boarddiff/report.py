import json
from dataclasses import asdict

from boarddiff.diff import DiffResult
from boarddiff.model import Component
from boarddiff.risk import RiskFinding

SCH_COORD_MM = 0.254  # 原理图坐标单位 0.01 inch，换算为 mm


def render_terminal(
    result: DiffResult,
    findings: list[RiskFinding] | None = None,
    ai_summary: str | None = None,
    *,
    verbose: bool = False,
    color: bool = False,
    width: int | None = None,
    ascii_symbols: bool = False,
    old_label: str = "",
    new_label: str = "",
    elapsed: float | None = None,
    validate_status: str = "",
    bom_rows: list[dict] | None = None,
    lcsc_parts: dict | None = None,
    lcsc_degraded: list[str] | None = None,
    include_bom: bool = False,
    include_lcsc: bool = False,
) -> str:
    from boarddiff.ui.renderer import ReportView, render_report

    view = ReportView(
        result=result,
        findings=list(findings or []),
        old_label=old_label,
        new_label=new_label,
        verbose=verbose,
        bom_rows=list(bom_rows or []),
        lcsc_parts=dict(lcsc_parts or {}),
        lcsc_degraded=list(lcsc_degraded or []),
        include_bom=include_bom,
        include_lcsc=include_lcsc,
        elapsed=elapsed,
        validate_status=validate_status,
        ai_summary=ai_summary,
    )
    return render_report(view, color=color, width=width, ascii_symbols=ascii_symbols)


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
        return ["- 无"]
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
        return ["- 无"]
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
