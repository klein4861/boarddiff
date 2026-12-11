from dataclasses import dataclass, field
from io import StringIO

from rich import box
from rich.console import Console, Group
from rich.table import Table
from rich.text import Text

from boarddiff.check import CheckFinding
from boarddiff.diff import DiffResult
from boarddiff.lcsc import PartInfo
from boarddiff.risk import RiskFinding
from boarddiff.ui import components
from boarddiff.ui.theme import THEME, symbols_for

MAX_ITEMS = 8


@dataclass
class ReportView:
    result: DiffResult
    findings: list[RiskFinding] = field(default_factory=list)
    old_label: str = ""
    new_label: str = ""
    verbose: bool = False
    overflow_hint: str = "使用 --verbose 展开"
    bom_rows: list[dict] = field(default_factory=list)
    lcsc_parts: dict[str, PartInfo] = field(default_factory=dict)
    lcsc_degraded: list[str] = field(default_factory=list)
    include_bom: bool = False
    include_lcsc: bool = False
    elapsed: float | None = None
    validate_status: str = ""
    ai_summary: str | None = None


def _console(buffer: StringIO, color: bool, width: int | None) -> Console:
    return Console(
        file=buffer,
        force_terminal=color,
        width=width,
        color_system="truecolor" if color else None,
    )


def _delta(added: int, removed: int, modified: int = 0) -> str:
    parts: list[str] = []
    if added:
        parts.append(f"+{added}")
    if removed:
        parts.append(f"-{removed}")
    if modified:
        parts.append(f"~{modified}")
    return " ".join(parts) or "无变更"


def _summary_lines(view: ReportView) -> list[str]:
    result = view.result
    lines: list[str] = []
    if view.old_label or view.new_label:
        lines.append(f"{view.old_label}  →  {view.new_label}")
    lines.append("文件 / 元件 / 网络 / PCB 四域变更概览")
    return lines


def _brief_values(values: list[str], limit: int = 3) -> str:
    items = [str(item) for item in values if str(item)]
    if not items:
        return "无"
    shown = "、".join(items[:limit])
    return shown + (f" 等 {len(items)} 项" if len(items) > limit else "")


def _summary_table(view: ReportView) -> Table:
    result = view.result
    table = Table(
        title="变更汇总",
        title_justify="left",
        box=box.SIMPLE_HEAD,
        show_edge=False,
        pad_edge=False,
        expand=False,
    )
    table.add_column("领域", no_wrap=True)
    table.add_column("新增", justify="right", no_wrap=True)
    table.add_column("删除", justify="right", no_wrap=True)
    table.add_column("修改", justify="right", no_wrap=True)
    table.add_column("摘要", overflow="fold")

    component_values = [component.designator for component in result.components.added]
    component_values += [component.designator for component in result.components.removed]
    component_values += [change.designator for change in result.components.modified]
    net_values = list(result.nets.added) + list(result.nets.removed)
    net_values += [str(item.get("name", "")) for item in result.nets.modified]
    pcb_summary = (
        f"走线 +{result.pcb.tracks_added}/-{result.pcb.tracks_removed} · "
        f"过孔 +{result.pcb.vias_added}/-{result.pcb.vias_removed}"
    )
    risk_counts = {"high": 0, "medium": 0, "low": 0}
    for finding in view.findings:
        risk_counts[finding.severity.lower()] = (
            risk_counts.get(finding.severity.lower(), 0) + 1
        )
    risk_summary = (
        f"{len(view.findings)} 条（HIGH {risk_counts['high']} / "
        f"MED {risk_counts['medium']} / LOW {risk_counts['low']}）"
        if view.findings
        else "无"
    )

    table.add_row(
        "文件",
        str(len(result.files_added)),
        str(len(result.files_removed)),
        "-",
        "文件级增删" if result.files_added or result.files_removed else "无",
    )
    table.add_row(
        "元件",
        str(len(result.components.added)),
        str(len(result.components.removed)),
        str(len(result.components.modified)),
        _brief_values(component_values),
    )
    table.add_row(
        "网络",
        str(len(result.nets.added)),
        str(len(result.nets.removed)),
        str(len(result.nets.modified)),
        _brief_values(net_values),
    )
    table.add_row(
        "PCB",
        str(result.pcb.tracks_added + result.pcb.vias_added),
        str(result.pcb.tracks_removed + result.pcb.vias_removed),
        "-",
        pcb_summary,
    )
    table.add_row("风险", "-", "-", "-", risk_summary)
    return table


def _limit(lines: list[str], view: ReportView) -> tuple[list[str], int]:
    if view.verbose:
        return lines, 0
    shown = lines[:MAX_ITEMS]
    return shown, max(0, len(lines) - len(shown))


def _file_section(view: ReportView, symbols):
    result = view.result
    lines = [f"{symbols.added} {path}" for path in result.files_added]
    lines += [f"{symbols.removed} {path}" for path in result.files_removed]
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "文件变更",
        _delta(len(result.files_added), len(result.files_removed)),
        shown,
        symbols,
        overflow,
        view.overflow_hint,
    )


def _component_lines(result: DiffResult, symbols) -> list[str]:
    lines: list[str] = []
    for component in result.components.added:
        text = (
            f"{symbols.added} 新增 {component.designator} "
            f"{component.device_name} {component.footprint}"
        )
        lines.append(" ".join(text.split()))
    for component in result.components.removed:
        text = (
            f"{symbols.removed} 删除 {component.designator} "
            f"{component.device_name} {component.footprint}"
        )
        lines.append(" ".join(text.split()))
    for change in result.components.modified:
        for name, (old_value, new_value) in change.fields.items():
            lines.append(
                f"{symbols.modified} 修改 {change.designator} "
                f"{name}: {old_value} → {new_value}"
            )
    return lines


def _component_section(view: ReportView, symbols):
    result = view.result
    lines = _component_lines(result, symbols)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "元件变更",
        (
            f"新增 {len(result.components.added)} · "
            f"删除 {len(result.components.removed)} · "
            f"修改 {len(result.components.modified)}"
        ),
        shown,
        symbols,
        overflow,
        view.overflow_hint,
    )


def _net_lines(result: DiffResult, symbols) -> list[str]:
    lines = [f"{symbols.added} 新增 {name}" for name in result.nets.added]
    lines += [f"{symbols.removed} 删除 {name}" for name in result.nets.removed]
    for item in result.nets.modified:
        lines.append(
            f"{symbols.modified} 修改 {item.get('name', '')}: "
            f"新增引脚 {len(item.get('pins_added', []))} · "
            f"删除引脚 {len(item.get('pins_removed', []))}"
        )
    return lines


def _net_section(view: ReportView, symbols):
    result = view.result
    lines = _net_lines(result, symbols)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "网络变更",
        (
            f"新增 {len(result.nets.added)} · "
            f"删除 {len(result.nets.removed)} · "
            f"修改 {len(result.nets.modified)}"
        ),
        shown,
        symbols,
        overflow,
        view.overflow_hint,
    )


def _pcb_lines(result: DiffResult, symbols) -> list[str]:
    return [
        f"{symbols.modified} {net}: 新增 {added} · 删除 {removed}"
        for net, (added, removed) in sorted(result.pcb.net_stats.items())
    ]


def _pcb_section(view: ReportView, symbols):
    result = view.result
    lines = _pcb_lines(result, symbols)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "PCB 变更",
        (
            f"走线 +{result.pcb.tracks_added}/-{result.pcb.tracks_removed} · "
            f"过孔 +{result.pcb.vias_added}/-{result.pcb.vias_removed}"
        ),
        shown,
        symbols,
        overflow,
        view.overflow_hint,
    )


def _warnings_section(view: ReportView, symbols):
    lines = list(view.result.parse_warnings)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "解析警告",
        f"{len(lines)} 条",
        shown,
        symbols,
        overflow,
        view.overflow_hint,
    )


def _risk_section(view: ReportView, symbols):
    heading = Text(f"{symbols.warn} 风险提示", style=f"bold {THEME.warning}")
    return Group(heading, components.risk_table(view.findings, symbols))


def _status_line(view: ReportView, symbols) -> Text:
    parts: list[str] = []
    if view.elapsed is not None:
        parts.append(f"耗时 {view.elapsed:.2f}s")
    if view.validate_status:
        parts.append(
            f"{symbols.ok} {view.validate_status}"
            if "通过" in view.validate_status
            else view.validate_status
        )
    if view.result.parse_warnings:
        parts.append(f"{symbols.warn} {len(view.result.parse_warnings)} 条解析警告")
    text = Text("   ".join(parts), style=THEME.muted)
    return text


def _bom_section(view: ReportView, symbols) -> Table:
    table = Table(title="BOM 对比", box=None, header_style="bold")
    table.add_column("位号")
    table.add_column("变更")
    table.add_column("字段")
    table.add_column("原值")
    table.add_column("新值")
    labels = {"added": "新增", "removed": "删除", "modified": "修改"}
    for row in view.bom_rows:
        if row["change"] == "modified":
            for name, (old_value, new_value) in row["fields"].items():
                table.add_row(
                    row["designator"],
                    labels[row["change"]],
                    name,
                    str(old_value),
                    str(new_value),
                )
        else:
            table.add_row(row["designator"], labels[row["change"]], "", "", "")
    return table


def _lcsc_section(view: ReportView, symbols) -> Table:
    table = Table(title="器件商城信息", box=None, header_style="bold")
    table.add_column("LCSC")
    table.add_column("名称")
    table.add_column("封装")
    table.add_column("库存")
    table.add_column("价格")
    for part in view.lcsc_parts.values():
        table.add_row(
            part.lcsc,
            part.name,
            part.package,
            "有货" if part.in_stock else "缺货",
            f"{part.price:.4f}" if part.price is not None else "-",
        )
    return table


def render_report(
    view: ReportView,
    *,
    color: bool = False,
    width: int | None = None,
    ascii_symbols: bool = False,
) -> str:
    buffer = StringIO()
    console = _console(buffer, color, width)
    symbols = symbols_for(ascii_symbols)

    console.print(
        components.summary_panel(
            "boarddiff · 工程变更审查",
            _summary_lines(view),
            symbols,
        )
    )
    console.print()
    console.print(_summary_table(view))
    console.print()
    console.print(_file_section(view, symbols))
    console.print()
    console.print(_component_section(view, symbols))
    console.print()
    console.print(_net_section(view, symbols))
    console.print()
    console.print(_pcb_section(view, symbols))
    console.print()
    console.print(_warnings_section(view, symbols))
    console.print()
    console.print(_risk_section(view, symbols))
    console.print()
    console.print(_status_line(view, symbols))
    if view.include_bom:
        console.print()
        if view.bom_rows:
            console.print(_bom_section(view, symbols))
        else:
            console.print(Text("BOM 对比：无变更", style=THEME.muted))
    if view.include_lcsc:
        console.print()
        if view.lcsc_parts:
            console.print(_lcsc_section(view, symbols))
        else:
            console.print(Text("器件商城信息：无 LCSC 器件", style=THEME.muted))
        if view.lcsc_degraded:
            console.print(
                Text(
                    "离线降级，无法获取商城信息："
                    + ", ".join(view.lcsc_degraded),
                    style=THEME.warning,
                )
            )
    if view.ai_summary:
        console.print()
        console.print(Text("AI（人工智能）变更摘要", style=f"bold {THEME.accent}"))
        console.print(Text(view.ai_summary))
    return buffer.getvalue()


def render_summary(
    view: ReportView,
    *,
    color: bool = False,
    width: int | None = None,
    ascii_symbols: bool = False,
) -> str:
    buffer = StringIO()
    console = _console(buffer, color, width)
    symbols = symbols_for(ascii_symbols)
    result = view.result

    console.print(
        components.summary_panel(
            "boarddiff · 工程变更审查",
            _summary_lines(view),
            symbols,
        )
    )
    console.print()
    console.print(_summary_table(view))
    console.print()
    console.print(_risk_section(view, symbols))
    console.print()
    console.print(Text("输入 /show all 查看完整报告。", style=THEME.muted))
    return buffer.getvalue()


def render_domain(
    view: ReportView,
    domain: str,
    *,
    color: bool = False,
    width: int | None = None,
    ascii_symbols: bool = False,
) -> str:
    if domain in {"all", "report"}:
        return render_report(
            view,
            color=color,
            width=width,
            ascii_symbols=ascii_symbols,
        )
    if domain in {"overview", ""}:
        return render_summary(
            view,
            color=color,
            width=width,
            ascii_symbols=ascii_symbols,
        )

    symbols = symbols_for(ascii_symbols)
    buffer = StringIO()
    console = _console(buffer, color, width)
    renderable = {
        "files": _file_section,
        "components": _component_section,
        "nets": _net_section,
        "pcb": _pcb_section,
        "warnings": _warnings_section,
        "risks": _risk_section,
    }.get(domain)
    if renderable is None:
        raise ValueError(f"未知视图: {domain}")
    console.print(renderable(view, symbols))
    return buffer.getvalue()


def render_check(
    findings: list[CheckFinding],
    *,
    color: bool = False,
    width: int | None = None,
) -> str:
    buffer = StringIO()
    console = _console(buffer, color, width)
    console.print(Text("变更回归检查", style=f"bold {THEME.accent}"))
    if not findings:
        console.print(Text("✓ 未发现问题", style=THEME.success))
        return buffer.getvalue()

    table = Table(box=None, show_header=True, header_style="bold")
    table.add_column("规则", no_wrap=True)
    table.add_column("说明")
    table.add_column("图页", style=THEME.muted)
    table.add_column("对象", style=THEME.muted)
    for finding in findings:
        table.add_row(
            finding.code,
            finding.message,
            finding.page or "-",
            ", ".join(finding.designators) or "-",
        )
    console.print(table)
    return buffer.getvalue()
