from io import StringIO

from rich.cells import cell_len
from rich.console import Console

from boarddiff.check import CheckFinding
from boarddiff.diff import Change, ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.lcsc import PartInfo
from boarddiff.model import Component
from boarddiff.risk import RiskFinding
from boarddiff.ui.components import domain_block, risk_table, summary_panel
from boarddiff.ui.renderer import (
    ReportView,
    render_check,
    render_domain,
    render_report,
    render_summary,
)
from boarddiff.ui.theme import THEME, severity_label, symbols_for


def test_severity_labels_are_bilingual():
    assert severity_label("high") == "高风险（HIGH）"
    assert severity_label("medium") == "中风险（MED）"
    assert severity_label("low") == "低风险（LOW）"


def test_ascii_symbols_fallback():
    assert symbols_for(True).tool == "*"
    assert symbols_for(True).result == "|"
    assert symbols_for(False).tool == "⏺"
    assert symbols_for(False).result == "⎿"


def _plain(renderable) -> str:
    buffer = StringIO()
    Console(file=buffer, force_terminal=False, width=100).print(renderable)
    return buffer.getvalue()


def test_summary_panel_contains_title_and_lines():
    text = _plain(summary_panel(
        "boarddiff · 工程变更审查",
        ["basic  →  case2", "2 文件 · 元件 -1 · 风险 2"],
        THEME.symbols,
    ))
    assert "boarddiff" in text
    assert "工程变更审查" in text
    assert "元件 -1" in text


def test_risk_table_is_bilingual_and_sorted():
    findings = [
        RiskFinding("R3", "high", "网络断开/引脚失连", ["VCC"]),
        RiskFinding("R2", "medium", "封装变化", ["R1"]),
    ]
    text = _plain(risk_table(findings, THEME.symbols))
    assert "高风险（HIGH）" in text
    assert "中风险（MED）" in text
    assert "[R3]" in text
    assert text.index("高风险（HIGH）") < text.index("中风险（MED）")


def test_domain_block_uses_tool_and_result_symbols():
    text = _plain(domain_block(
        "文件变更",
        "+1  -1",
        ["+ sch/SCH_1.esch2", "- pcb/PCB.epcb2"],
        THEME.symbols,
    ))
    assert "⏺ 文件变更" in text
    assert "⎿ + sch/SCH_1.esch2" in text


def _result_with_changes() -> DiffResult:
    return DiffResult(
        components=ComponentDiff(
            added=[Component("C2", device_name="0.1uF", footprint="0603")],
            removed=[Component("C1", device_name="10uF", footprint="0603")],
            modified=[Change("modified", "R1", {"footprint": ("f001", "f003")})],
        ),
        nets=NetDiff(added=["GND"], removed=["VCC"]),
        pcb=PcbDiff(
            tracks_added=2,
            tracks_removed=1,
            vias_added=1,
            vias_removed=1,
            net_stats={"VCC": (1, 1)},
        ),
        files_added=["sch/SCH_2.esch2"],
        files_removed=["sch/SCH_1.esch2"],
        parse_warnings=["line 3: 跳过无法解析的行"],
    )


def _view() -> ReportView:
    return ReportView(
        result=_result_with_changes(),
        findings=[
            RiskFinding("R3", "high", "网络断开/引脚失连", ["VCC"]),
            RiskFinding("R2", "medium", "封装变化", ["R1"]),
        ],
        old_label="basic",
        new_label="case2",
        elapsed=0.42,
        validate_status="合法性校验通过",
    )


def test_render_report_contains_all_domains_without_ansi():
    text = render_report(_view(), color=False, width=100)
    assert "\x1b[" not in text
    for keyword in ("工程变更审查", "文件变更", "元件变更", "网络变更", "PCB 变更", "风险提示", "走线"):
        assert keyword in text
    assert "高风险（HIGH）" in text
    assert "中风险（MED）" in text


def test_render_report_uses_auto_width_when_width_omitted():
    text = render_report(_view(), color=False)
    assert "boarddiff · 工程变更审查" in text
    assert max(cell_len(line) for line in text.splitlines()) <= 80


def test_render_report_color_adds_ansi():
    text = render_report(_view(), color=True, width=100)
    assert "\x1b[" in text


def test_render_report_ascii_fallback():
    text = render_report(_view(), color=False, width=100, ascii_symbols=True)
    assert "⏺" not in text
    assert "* 文件变更" in text
    assert "| + sch/SCH_2.esch2" in text


def test_render_report_verbose_expands_overflow():
    result = _result_with_changes()
    result.components.added = [Component(f"C{i}", device_name="0.1uF") for i in range(10)]
    view = ReportView(result=result, findings=[])
    plain = render_report(view, color=False, width=100)
    verbose = render_report(
        ReportView(result=result, findings=[], verbose=True),
        color=False,
        width=100,
    )
    assert "另有" in plain
    assert "C9" not in plain
    assert "C9" in verbose


def test_render_summary_is_short():
    text = render_summary(_view(), color=False, width=100)
    assert "工程变更审查" in text
    assert "变更汇总" in text
    assert "风险提示" in text
    assert "sch/SCH_2.esch2" not in text


def test_render_report_has_aligned_summary_table():
    text = render_report(_view(), color=False, width=100)
    assert "变更汇总" in text
    assert "领域" in text and "新增" in text and "删除" in text and "修改" in text
    assert "文件" in text and "元件" in text and "网络" in text and "PCB" in text
    assert "HIGH" in text


def test_render_domain_returns_requested_domain():
    text = render_domain(_view(), "risks", color=False, width=100)
    assert "风险提示" in text
    assert "R3" in text
    assert "文件变更" not in text


def test_render_check_contains_finding():
    text = render_check(
        [CheckFinding("C1", "单引脚网络: VCC", "SCH_1", ["R1"])],
        color=False,
        width=100,
    )
    assert "变更回归检查" in text
    assert "C1" in text
    assert "单引脚网络" in text


def test_render_report_respects_bom_and_lcsc_toggles():
    hidden = render_report(_view(), color=False, width=100)
    assert "BOM 对比" not in hidden
    assert "器件商城信息" not in hidden

    view = ReportView(
        result=_result_with_changes(),
        include_bom=True,
        include_lcsc=True,
    )
    empty = render_report(view, color=False, width=100)
    assert "BOM 对比：无变更" in empty
    assert "器件商城信息：无 LCSC 器件" in empty


def test_render_report_renders_bom_lcsc_and_degraded_state():
    view = ReportView(
        result=_result_with_changes(),
        include_bom=True,
        include_lcsc=True,
        bom_rows=[
            {
                "change": "modified",
                "designator": "R1",
                "fields": {"footprint": ("f001", "f003")},
            }
        ],
        lcsc_parts={
            "C123": PartInfo("C123", "0.1uF", "0603", True, 0.0123),
        },
        lcsc_degraded=["C456"],
    )
    text = render_report(view, color=False, width=100)
    assert "BOM 对比" in text
    assert "f001" in text
    assert "f003" in text
    assert "器件商城信息" in text
    assert "C123" in text
    assert "0.0123" in text
    assert "离线降级，无法获取商城信息：C456" in text


def test_render_report_uses_lcsc_stock_status():
    view = ReportView(
        result=_result_with_changes(),
        include_lcsc=True,
        lcsc_parts={
            "C123": PartInfo("C123", "0.1uF", "0603", True, 0.0123),
            "C456": PartInfo("C456", "1uF", "0603", False, 0.0234),
        },
    )
    text = render_report(view, color=False, width=100)
    assert "C123" in text
    assert "C456" in text
    assert "有货" in text
    assert "缺货" in text
