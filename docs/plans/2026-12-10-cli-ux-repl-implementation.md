# boarddiff CLI 视觉与交互升级实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `boarddiff` 的终端报告升级为 Claude Code 风格的清晰视觉语言，并增加“命令式 + 可选 AI 问答”的 REPL 与统一模型接入通道。

**Architecture:** 新增 `ui/` 视觉层（主题、组件、渲染器），`report.py` 与 `repl.py` 共用；REPL 只负责解析命令与维护会话状态，审查仍调用现有 `diff / check / bom / lcsc`；模型只接收结构化摘要，不参与确定性判定。

**Tech Stack:** Python 3.10+、Typer、Rich、prompt_toolkit、pytest。

**Spec:** `docs/specs/2026-12-10-cli-ux-repl-design.md`

## Global Constraints

- Python 版本下限：`>=3.10`（与 `pyproject.toml` 保持一致）。
- 运行时依赖：保留 `typer>=0.12`、`rich>=13`，新增 `prompt_toolkit>=3.0`；不新增其他运行时依赖。
- 核心 `diff / check / bom / lcsc` 不依赖任何模型或网络；未配置模型时全部可用。
- 模型只接收结构化摘要和用户问题，不接收 `.esch2` / `.epcb2` 原文，不执行命令、不写文件。
- 不修改源工程；报告只写用户指定的 `--output` 路径。
- `--format markdown` 与 `--format json` 的输出内容保持不变。
- 所有面向用户的提示以中文为主；常见技术内容中英结合，术语首次出现给中文释义。
- 保留现有未提交改动，不回滚 `parser.py`、`project.py`、`report.py` 等文件的当前内容。
- 不主动更新 `README.md`、`docs/demo-script.md`、`docs/assets/demo.svg`；文档同步需用户另行确认。
- 不自动执行 `git commit`；每个任务以测试和 `git diff --stat` 作为检查点，提交需用户明确要求。
- 当前基线：`python -m pytest tests -q` 为 `67 passed`，升级后必须保持通过。
- 未安装 `lceda-pro` 时，所有演示命令加 `--skip-validate`。

---

## 文件结构

新增：

| 文件 | 职责 |
| --- | --- |
| `src/boarddiff/ui/__init__.py` | 视觉层导出 |
| `src/boarddiff/ui/theme.py` | 颜色、符号、风险等级、中文文案常量 |
| `src/boarddiff/ui/components.py` | 摘要卡、分区、风险表、状态栏等 Rich 组件 |
| `src/boarddiff/ui/renderer.py` | `ReportView` 与完整/摘要/分域/检查渲染 |
| `src/boarddiff/config.py` | 预设、配置优先级、读取/保存、Key 打码 |
| `src/boarddiff/repl.py` | 命令解析、会话状态、执行、输入循环、模型命令 |
| `tests/test_ui_renderer.py` | 视觉层测试 |
| `tests/test_config.py` | 配置与 `config` 子命令测试 |
| `tests/test_repl.py` | REPL 解析、执行、模型命令测试 |
| `tests/test_ai_stream.py` | SSE、流式降级、连接测试 |
| `tests/test_cli_ux.py` | CLI 颜色、输出文件、非 TTY 行为 |

修改：

| 文件 | 改动 |
| --- | --- |
| `pyproject.toml` | 新增 `prompt_toolkit>=3.0` |
| `src/boarddiff/report.py` | `render_terminal` 委托给 `ui/renderer.py` |
| `src/boarddiff/cli.py` | `--verbose`、`--no-color`、REPL 入口、`config` 子命令 |
| `src/boarddiff/ai.py` | `AiConfig` 扩展、流式问答、连接测试 |
| `src/boarddiff/check.py` | 抽出 `changed_designators()` 供 CLI 与 REPL 共用 |
| `src/boarddiff/lcsc.py` | 抽出 `collect_parts()` 供 CLI 与 REPL 共用 |
| `.gitignore` | 忽略项目级 `.boarddiff.json` |

---

### Task 1: 视觉主题与依赖

**Files:**
- Modify: `pyproject.toml:5-7`
- Create: `src/boarddiff/ui/__init__.py`
- Create: `src/boarddiff/ui/theme.py`
- Test: `tests/test_ui_renderer.py`

**Interfaces:**
- Consumes: 无。
- Produces:
  - `Symbols`、`Theme`、`THEME`、`ASCII_THEME`
  - `symbols_for(ascii_symbols: bool) -> Symbols`
  - `severity_label(severity: str) -> str`
  - `severity_style(severity: str) -> str`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_ui_renderer.py
from boarddiff.ui.theme import severity_label, symbols_for


def test_severity_labels_are_bilingual():
    assert severity_label("high") == "高风险（HIGH）"
    assert severity_label("medium") == "中风险（MED）"
    assert severity_label("low") == "低风险（LOW）"


def test_ascii_symbols_fallback():
    assert symbols_for(True).tool == "*"
    assert symbols_for(True).result == "|"
    assert symbols_for(False).tool == "⏺"
    assert symbols_for(False).result == "⎿"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: FAIL，`ModuleNotFoundError: No module named 'boarddiff.ui'`。

- [ ] **Step 3: 写最小实现**

```toml
# pyproject.toml
dependencies = ["typer>=0.12", "rich>=13", "prompt_toolkit>=3.0"]
```

```python
# src/boarddiff/ui/__init__.py
"""boarddiff 终端视觉层。"""
```

```python
# src/boarddiff/ui/theme.py
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Symbols:
    tool: str = "⏺"
    result: str = "⎿"
    ai: str = "✻"
    prompt: str = "❯"
    ok: str = "✓"
    fail: str = "✗"
    warn: str = "⚠"
    added: str = "+"
    removed: str = "-"
    modified: str = "~"


ASCII_SYMBOLS = Symbols(
    tool="*",
    result="|",
    ai="*",
    prompt=">",
    ok="OK",
    fail="X",
    warn="!",
    added="+",
    removed="-",
    modified="~",
)


@dataclass(frozen=True)
class Theme:
    accent: str = "#D97757"
    success: str = "#3FB950"
    danger: str = "#F85149"
    warning: str = "#D29922"
    muted: str = "#8B949E"
    symbols: Symbols = field(default_factory=Symbols)


THEME = Theme()
ASCII_THEME = Theme(symbols=ASCII_SYMBOLS)

_SEVERITY = {
    "high": ("高风险（HIGH）", "bold #F85149"),
    "medium": ("中风险（MED）", "bold #D29922"),
    "low": ("低风险（LOW）", "#8B949E"),
}


def symbols_for(ascii_symbols: bool) -> Symbols:
    return ASCII_SYMBOLS if ascii_symbols else THEME.symbols


def severity_label(severity: str) -> str:
    return _SEVERITY.get(severity.lower(), (severity, ""))[0]


def severity_style(severity: str) -> str:
    return _SEVERITY.get(severity.lower(), ("", ""))[1]
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 原有 67 个测试全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: 只出现 `pyproject.toml` 与新增的 `ui/`、测试文件；不提交。

---

### Task 2: 摘要卡、风险表与分区组件

**Files:**
- Create: `src/boarddiff/ui/components.py`
- Test: `tests/test_ui_renderer.py`

**Interfaces:**
- Consumes: `Symbols`、`THEME`、`severity_label`、`severity_style`。
- Produces:
  - `summary_panel(title: str, lines: list[str], symbols: Symbols) -> Panel`
  - `domain_block(title: str, summary: str, lines: list[str], symbols: Symbols, overflow: int = 0, hint: str = "") -> Group`
  - `risk_table(findings: list[RiskFinding], symbols: Symbols) -> Table`

- [ ] **Step 1: 追加失败测试**

```python
# tests/test_ui_renderer.py
from io import StringIO

from rich.console import Console

from boarddiff.risk import RiskFinding
from boarddiff.ui.components import domain_block, risk_table, summary_panel
from boarddiff.ui.theme import THEME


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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: FAIL，`ImportError` 或 `ModuleNotFoundError` 指向 `boarddiff.ui.components`。

- [ ] **Step 3: 写最小实现**

```python
# src/boarddiff/ui/components.py
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from boarddiff.risk import RiskFinding
from boarddiff.ui.theme import THEME, Symbols, severity_label, severity_style

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def summary_panel(title: str, lines: list[str], symbols: Symbols) -> Panel:
    body = Text()
    for index, line in enumerate(lines):
        if index:
            body.append("\n")
        body.append(line)
    return Panel(
        body,
        title=f"[bold]{symbols.tool} {title}[/bold]",
        border_style=THEME.accent,
        padding=(0, 1),
    )


def domain_block(
    title: str,
    summary: str,
    lines: list[str],
    symbols: Symbols,
    overflow: int = 0,
    hint: str = "",
) -> Group:
    head = Text()
    head.append(f"{symbols.tool} ", style=THEME.accent)
    head.append(title, style="bold")
    if summary:
        head.append(f"  {summary}", style=THEME.muted)

    items = [head]
    for line in lines or ["无"]:
        items.append(Text(f"  {symbols.result} {line}"))
    if overflow:
        items.append(Text(f"    另有 {overflow} 项，{hint}", style=THEME.muted))
    return Group(*items)


def risk_table(findings: list[RiskFinding], symbols: Symbols) -> Table:
    table = Table(box=None, show_header=True, header_style="bold", pad_edge=False)
    table.add_column("等级", no_wrap=True)
    table.add_column("规则", no_wrap=True)
    table.add_column("说明")
    table.add_column("对象", style=THEME.muted)

    if not findings:
        table.add_row(
            Text(f"{symbols.ok} 未发现风险", style=THEME.success),
            "",
            "",
            "",
        )
        return table

    for finding in sorted(
        findings,
        key=lambda item: _SEVERITY_ORDER.get(item.severity.lower(), 99),
    ):
        table.add_row(
            Text(severity_label(finding.severity), style=severity_style(finding.severity)),
            Text(f"[{finding.rule}]"),
            finding.message,
            ", ".join(finding.designators) or "-",
        )
    return table
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: 新增组件与测试；不提交。

---

### Task 3: 完整报告、摘要、分域与检查渲染

**Files:**
- Create: `src/boarddiff/ui/renderer.py`
- Test: `tests/test_ui_renderer.py`

**Interfaces:**
- Consumes: `summary_panel`、`domain_block`、`risk_table`、`Symbols`、`THEME`；`DiffResult`、`RiskFinding`、`CheckFinding`、`PartInfo`。
- Produces:
  - `ReportView`（字段：`result`、`findings`、`old_label`、`new_label`、`verbose`、`overflow_hint`、`bom_rows`、`lcsc_parts`、`lcsc_degraded`、`elapsed`、`validate_status`、`ai_summary`）
  - `render_report(view: ReportView, *, color: bool = False, width: int = 120, ascii_symbols: bool = False) -> str`
  - `render_summary(view: ReportView, *, color: bool = False, width: int = 120, ascii_symbols: bool = False) -> str`
  - `render_domain(view: ReportView, domain: str, *, color: bool = False, width: int = 120, ascii_symbols: bool = False) -> str`
  - `render_check(findings: list[CheckFinding], *, color: bool = False, width: int = 120) -> str`

- [ ] **Step 1: 追加失败测试**

```python
# tests/test_ui_renderer.py
from boarddiff.check import CheckFinding
from boarddiff.diff import Change, ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.model import Component
from boarddiff.ui.renderer import ReportView, render_check, render_domain, render_report, render_summary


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
    assert "风险提示" in text
    assert "sch/SCH_2.esch2" not in text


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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: FAIL，`ModuleNotFoundError: No module named 'boarddiff.ui.renderer'`。

- [ ] **Step 3: 写实现**

```python
# src/boarddiff/ui/renderer.py
from dataclasses import dataclass, field
from io import StringIO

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


def _console(buffer: StringIO, color: bool, width: int) -> Console:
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
    lines.append(
        " · ".join(
            [
                f"{len(result.files_added) + len(result.files_removed)} 文件",
                "元件 "
                + _delta(
                    len(result.components.added),
                    len(result.components.removed),
                    len(result.components.modified),
                ),
                "网络 "
                + _delta(
                    len(result.nets.added),
                    len(result.nets.removed),
                    len(result.nets.modified),
                ),
                f"风险 {len(view.findings)}",
            ]
        )
    )
    return lines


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
        text = f"{symbols.added} 新增 {component.designator} {component.device_name} {component.footprint}"
        lines.append(" ".join(text.split()))
    for component in result.components.removed:
        text = f"{symbols.removed} 删除 {component.designator} {component.device_name} {component.footprint}"
        lines.append(" ".join(text.split()))
    for change in result.components.modified:
        for name, (old_value, new_value) in change.fields.items():
            lines.append(f"{symbols.modified} 修改 {change.designator} {name}: {old_value} → {new_value}")
    return lines


def _component_section(view: ReportView, symbols):
    result = view.result
    lines = _component_lines(result, symbols)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "元件变更",
        f"新增 {len(result.components.added)} · 删除 {len(result.components.removed)} · 修改 {len(result.components.modified)}",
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
            f"新增引脚 {len(item.get('pins_added', []))} · 删除引脚 {len(item.get('pins_removed', []))}"
        )
    return lines


def _net_section(view: ReportView, symbols):
    result = view.result
    lines = _net_lines(result, symbols)
    shown, overflow = _limit(lines, view)
    return components.domain_block(
        "网络变更",
        f"新增 {len(result.nets.added)} · 删除 {len(result.nets.removed)} · 修改 {len(result.nets.modified)}",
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
        f"走线 +{result.pcb.tracks_added}/-{result.pcb.tracks_removed} · "
        f"过孔 +{result.pcb.vias_added}/-{result.pcb.vias_removed}",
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
            "有货",
            f"{part.price:.4f}" if part.price is not None else "-",
        )
    return table


def render_report(
    view: ReportView,
    *,
    color: bool = False,
    width: int = 120,
    ascii_symbols: bool = False,
) -> str:
    buffer = StringIO()
    console = _console(buffer, color, width)
    symbols = symbols_for(ascii_symbols)

    console.print(components.summary_panel("boarddiff · 工程变更审查", _summary_lines(view), symbols))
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
                    "离线降级，无法获取商城信息：" + ", ".join(view.lcsc_degraded),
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
    width: int = 120,
    ascii_symbols: bool = False,
) -> str:
    buffer = StringIO()
    console = _console(buffer, color, width)
    symbols = symbols_for(ascii_symbols)
    result = view.result

    console.print(components.summary_panel("boarddiff · 工程变更审查", _summary_lines(view), symbols))
    console.print()
    console.print(_risk_section(view, symbols))
    console.print()
    overview = Text()
    overview.append("变更概览\n", style="bold")
    overview.append(
        f"文件：{len(result.files_added)} 新增 · {len(result.files_removed)} 删除\n"
    )
    overview.append(
        f"元件：{len(result.components.added)} 新增 · {len(result.components.removed)} 删除 · "
        f"{len(result.components.modified)} 修改\n"
    )
    overview.append(
        f"网络：{len(result.nets.added)} 新增 · {len(result.nets.removed)} 删除 · "
        f"{len(result.nets.modified)} 修改\n"
    )
    overview.append(
        f"PCB：走线 +{result.pcb.tracks_added}/-{result.pcb.tracks_removed} · "
        f"过孔 +{result.pcb.vias_added}/-{result.pcb.vias_removed}"
    )
    console.print(overview)
    console.print()
    console.print(Text("输入 /show all 查看完整报告。", style=THEME.muted))
    return buffer.getvalue()


def render_domain(
    view: ReportView,
    domain: str,
    *,
    color: bool = False,
    width: int = 120,
    ascii_symbols: bool = False,
) -> str:
    if domain in {"all", "report"}:
        return render_report(view, color=color, width=width, ascii_symbols=ascii_symbols)
    if domain in {"overview", ""}:
        return render_summary(view, color=color, width=width, ascii_symbols=ascii_symbols)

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
    width: int = 120,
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
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_ui_renderer.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: 渲染器与测试新增；不提交。

---

### Task 4: 接入 `report.py` 与 CLI 终端选项

**Files:**
- Modify: `src/boarddiff/report.py:11-89`
- Modify: `src/boarddiff/cli.py:1-240`
- Test: `tests/test_cli_ux.py`
- Test: `tests/test_report.py:20-27`

**Interfaces:**
- Consumes: `ReportView`、`render_report`、`render_check`、`render_domain`。
- Produces:
  - `report.render_terminal(result, findings=None, ai_summary=None, *, verbose=False, color=False, ascii_symbols=False, old_label="", new_label="", elapsed=None, validate_status="", bom_rows=None, lcsc_parts=None, lcsc_degraded=None, include_bom=False, include_lcsc=False) -> str`
  - CLI 新选项：`--verbose`、`--no-color`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_cli_ux.py
from pathlib import Path

from typer.testing import CliRunner

from boarddiff.cli import app

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"


def test_help_lists_verbose_and_no_color():
    result = runner.invoke(app, ["diff", "--help"])
    assert result.exit_code == 0
    assert "--verbose" in result.stdout
    assert "--no-color" in result.stdout


def test_diff_terminal_is_plain_without_ansi():
    result = runner.invoke(
        app,
        ["diff", str(BASE), str(BASE), "--skip-validate", "--no-color"],
    )
    assert result.exit_code == 0
    assert "工程变更审查" in result.stdout
    assert "\x1b[" not in result.stdout


def test_output_file_has_no_ansi(tmp_path):
    output = tmp_path / "report.txt"
    result = runner.invoke(
        app,
        [
            "diff",
            str(BASE),
            str(BASE),
            "--skip-validate",
            "--output",
            str(output),
        ],
    )
    assert result.exit_code == 0
    text = output.read_text(encoding="utf-8")
    assert "\x1b[" not in text
    assert "工程变更审查" in text


def test_no_color_env_is_respected(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    result = runner.invoke(
        app,
        ["diff", str(BASE), str(BASE), "--skip-validate"],
    )
    assert result.exit_code == 0
    assert "\x1b[" not in result.stdout
```

```python
# tests/test_report.py
def test_render_terminal_accepts_new_display_options():
    text = render_terminal(
        RESULT,
        findings=[],
        verbose=True,
        color=False,
        old_label="basic",
        new_label="case2",
        elapsed=0.1,
        validate_status="合法性校验通过",
    )
    assert "工程变更审查" in text
    assert "basic" in text and "case2" in text
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli_ux.py tests/test_report.py -v`
Expected: FAIL，`--verbose` / `--no-color` 不存在，或 `render_terminal` 不接受新参数。

- [ ] **Step 3: 修改 `report.py`**

把 `render_terminal` 的函数体替换为委托调用，保留 `render_markdown` / `render_json` 不变：

```python
def render_terminal(
    result: DiffResult,
    findings: list[RiskFinding] | None = None,
    ai_summary: str | None = None,
    *,
    verbose: bool = False,
    color: bool = False,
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
    return render_report(view, color=color, width=120, ascii_symbols=ascii_symbols)
```

- [ ] **Step 4: 修改 `cli.py` 的 `diff`**

新增导入与参数：

```python
import os
import sys
import time

from boarddiff.ui.renderer import render_check as render_check_command
```

在 `diff()` 中新增：

```python
verbose: bool = typer.Option(False, "--verbose", help="展开全部变更条目"),
no_color: bool = typer.Option(False, "--no-color", help="禁用颜色输出"),
```

在函数开头记录时间：

```python
started = time.perf_counter()
```

把原来的 terminal 分支替换为：

```python
if format == "terminal":
    text = render_terminal(
        result,
        findings,
        ai_summary=ai_text,
        verbose=verbose,
        color=_use_color(no_color, output),
        ascii_symbols=_use_ascii(),
        old_label=_display_ref(old),
        new_label=_display_ref(new),
        elapsed=time.perf_counter() - started,
        validate_status="已跳过合法性校验" if skip_validate else "合法性校验通过",
        bom_rows=bom_rows,
        lcsc_parts=lcsc_parts,
        lcsc_degraded=lcsc_degraded,
        include_bom=bom,
        include_lcsc=lcsc,
    )
```

删除 `text += _render_bom_terminal(...)` 与 `text += _render_lcsc_terminal(...)`，并删除这两个终端辅助函数；Markdown 辅助函数保留。

新增辅助函数：

```python
def _use_color(no_color: bool, output: Path | None) -> bool:
    if no_color or output is not None:
        return False
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _use_ascii() -> bool:
    encoding = (sys.stdout.encoding or "").lower().replace("-", "")
    return os.name == "nt" and encoding not in {"utf8", "utf_8", "cp65001"}


def _display_ref(ref: str) -> str:
    path = Path(ref)
    return path.name if path.exists() else ref
```

- [ ] **Step 5: 修改 `cli.py` 的 `check`**

把 `_render_check` 改为调用渲染器：

```python
def _render_check(findings: list[CheckFinding], no_color: bool = False) -> None:
    typer.echo(
        render_check_command(findings, color=_use_color(no_color, None)),
        nl=False,
    )
```

为 `check` 增加 `--no-color`：

```python
no_color: bool = typer.Option(False, "--no-color", help="禁用颜色输出"),
```

调用处改为 `_render_check(findings, no_color=no_color)`。

- [ ] **Step 6: 运行测试确认通过**

Run: `python -m pytest tests/test_cli_ux.py tests/test_report.py -v`
Expected: PASS。

- [ ] **Step 7: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过；`test_render_terminal_contains_mm` 仍然通过。

- [ ] **Step 8: 检查点**

Run: `git diff --stat`
Expected: `report.py`、`cli.py`、测试更新；不提交。

---

### Task 5: 配置模块与模型预设

**Files:**
- Modify: `src/boarddiff/ai.py:1-30`
- Create: `src/boarddiff/config.py`
- Modify: `.gitignore`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: `AiConfig`。
- Produces:
  - `AiConfig` 新增字段：`provider: str = "custom"`、`api_key_env: str = ""`、`stream: bool = False`、`timeout: int = 60`、`headers: dict[str, str] = field(default_factory=dict)`
  - `ProviderPreset`、`PRESETS`
  - `user_config_path() -> Path`
  - `project_config_path(start: Path | None = None) -> Path`
  - `mask_key(key: str) -> str`
  - `load_ai_settings(project_dir: Path | None = None, environ: dict | None = None) -> AiConfig | None`
  - `save_ai_settings(config: AiConfig, path: Path | None = None) -> Path`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_config.py
import json
from pathlib import Path

import pytest

from boarddiff.ai import AiConfig
from boarddiff.config import (
    PRESETS,
    load_ai_settings,
    mask_key,
    project_config_path,
    save_ai_settings,
    user_config_path,
)


def test_mask_key_never_returns_full_secret():
    assert mask_key("") == "未设置"
    assert mask_key("short") == "****"
    masked = mask_key("sk-1234567890")
    assert masked.startswith("sk-")
    assert masked.endswith("7890")
    assert "123456" not in masked


def test_presets_include_local_providers():
    assert PRESETS["deepseek"].requires_key is True
    assert PRESETS["ollama"].requires_key is False
    assert PRESETS["ollama"].base_url == "http://localhost:11434/v1"


def test_config_precedence_user_project_env(tmp_path, monkeypatch):
    user = tmp_path / "home" / ".boarddiff" / "config.json"
    project = tmp_path / "proj" / ".boarddiff.json"
    user.parent.mkdir(parents=True)
    project.parent.mkdir(parents=True)
    user.write_text(
        json.dumps({"ai": {"base_url": "http://user/v1", "model": "user-model"}}),
        encoding="utf-8",
    )
    project.write_text(
        json.dumps({"ai": {"base_url": "http://project/v1"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOARDDIFF_AI_MODEL", "env-model")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: user)

    config = load_ai_settings(project_dir=project.parent)
    assert config is not None
    assert config.base_url == "http://project/v1"
    assert config.model == "env-model"


def test_api_key_env_is_resolved(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({
            "ai": {
                "base_url": "http://local/v1",
                "model": "m",
                "api_key_env": "MY_KEY",
            }
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("MY_KEY", "secret-value")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)
    config = load_ai_settings(
        project_dir=tmp_path / "empty",
        environ={"MY_KEY": "secret-value"},
    )
    assert config is not None
    assert config.api_key == "secret-value"


def test_project_config_never_writes_api_key(tmp_path):
    path = tmp_path / ".boarddiff.json"
    save_ai_settings(
        AiConfig(
            base_url="http://local/v1",
            model="m",
            api_key="secret",
            provider="custom",
        ),
        path=path,
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert "api_key" not in payload["ai"]


def test_corrupt_config_is_ignored(tmp_path, monkeypatch):
    bad = tmp_path / "config.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: bad)
    assert load_ai_settings(project_dir=tmp_path / "empty") is None


def test_config_paths_are_stable():
    assert user_config_path().name == "config.json"
    assert project_config_path().name == ".boarddiff.json"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL，`ModuleNotFoundError: No module named 'boarddiff.config'`。

- [ ] **Step 3: 扩展 `AiConfig`**

```python
# src/boarddiff/ai.py
from dataclasses import dataclass, field


@dataclass
class AiConfig:
    base_url: str
    model: str
    api_key: str = ""
    provider: str = "custom"
    api_key_env: str = ""
    stream: bool = False
    timeout: int = 60
    headers: dict[str, str] = field(default_factory=dict)
```

- [ ] **Step 4: 写 `config.py`**

```python
# src/boarddiff/config.py
import json
import os
from dataclasses import dataclass
from pathlib import Path

from boarddiff.ai import AiConfig


@dataclass(frozen=True)
class ProviderPreset:
    key: str
    label: str
    base_url: str
    default_model: str
    key_env: str = ""
    requires_key: bool = True


PRESETS: dict[str, ProviderPreset] = {
    "deepseek": ProviderPreset(
        "deepseek", "DeepSeek（深度求索）",
        "https://api.deepseek.com/v1", "deepseek-chat", "DEEPSEEK_API_KEY",
    ),
    "openai": ProviderPreset(
        "openai", "OpenAI",
        "https://api.openai.com/v1", "gpt-4o-mini", "OPENAI_API_KEY",
    ),
    "qwen": ProviderPreset(
        "qwen", "通义千问（DashScope 兼容模式）",
        "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", "DASHSCOPE_API_KEY",
    ),
    "kimi": ProviderPreset(
        "kimi", "Kimi（月之暗面）",
        "https://api.moonshot.cn/v1", "moonshot-v1-8k", "MOONSHOT_API_KEY",
    ),
    "glm": ProviderPreset(
        "glm", "智谱 GLM",
        "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", "ZHIPU_API_KEY",
    ),
    "ollama": ProviderPreset(
        "ollama", "Ollama（本地）",
        "http://localhost:11434/v1", "qwen2.5:7b", "", False,
    ),
    "lmstudio": ProviderPreset(
        "lmstudio", "LM Studio（本地）",
        "http://localhost:1234/v1", "local-model", "", False,
    ),
    "custom": ProviderPreset(
        "custom", "自定义（OpenAI 兼容）",
        "", "", "", False,
    ),
}


def user_config_path() -> Path:
    return Path.home() / ".boarddiff" / "config.json"


def project_config_path(start: Path | None = None) -> Path:
    return (start or Path.cwd()) / ".boarddiff.json"


def mask_key(key: str) -> str:
    if not key:
        return "未设置"
    if len(key) <= 8:
        return "****"
    return f"{key[:3]}****{key[-4:]}"


def _read_ai(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    value = payload.get("ai") if isinstance(payload, dict) else None
    return value if isinstance(value, dict) else {}


def _from_mapping(data: dict, environ: dict) -> AiConfig | None:
    base_url = str(data.get("base_url", "")).strip()
    model = str(data.get("model", "")).strip()
    if not base_url or not model:
        return None
    api_key = str(data.get("api_key", "")).strip()
    api_key_env = str(data.get("api_key_env", "")).strip()
    if not api_key and api_key_env:
        api_key = str(environ.get(api_key_env, "")).strip()
    return AiConfig(
        base_url=base_url,
        model=model,
        api_key=api_key,
        provider=str(data.get("provider", "custom")).strip() or "custom",
        api_key_env=api_key_env,
        stream=bool(data.get("stream", True)),
        timeout=int(data.get("timeout", 60)),
        headers=dict(data.get("headers") or {}),
    )


def load_ai_settings(
    project_dir: Path | None = None,
    environ: dict | None = None,
) -> AiConfig | None:
    env = dict(os.environ if environ is None else environ)
    data: dict = {}
    data.update(_read_ai(user_config_path()))
    data.update(_read_ai(project_config_path(project_dir)))

    if env.get("BOARDDIFF_AI_PROVIDER"):
        data["provider"] = env["BOARDDIFF_AI_PROVIDER"]
    if env.get("BOARDDIFF_AI_BASE_URL"):
        data["base_url"] = env["BOARDDIFF_AI_BASE_URL"]
    if env.get("BOARDDIFF_AI_MODEL"):
        data["model"] = env["BOARDDIFF_AI_MODEL"]
    if env.get("BOARDDIFF_AI_API_KEY"):
        data["api_key"] = env["BOARDDIFF_AI_API_KEY"]
    if env.get("BOARDDIFF_AI_STREAM"):
        data["stream"] = env["BOARDDIFF_AI_STREAM"].lower() not in {"0", "false", "no"}
    if env.get("BOARDDIFF_AI_TIMEOUT"):
        data["timeout"] = env["BOARDDIFF_AI_TIMEOUT"]

    return _from_mapping(data, env)


def save_ai_settings(config: AiConfig, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else user_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "provider": config.provider,
        "base_url": config.base_url,
        "model": config.model,
        "stream": config.stream,
        "timeout": config.timeout,
    }
    if config.headers:
        payload["headers"] = config.headers
    if target.resolve() == user_config_path().resolve():
        if config.api_key:
            payload["api_key"] = config.api_key
        if config.api_key_env:
            payload["api_key_env"] = config.api_key_env
    else:
        if config.api_key_env:
            payload["api_key_env"] = config.api_key_env
    target.write_text(
        json.dumps({"ai": payload}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target
```

```gitignore
# .gitignore
.boarddiff.json
```

- [ ] **Step 5: 运行测试确认通过**

Run: `python -m pytest tests/test_config.py -v`
Expected: PASS。

- [ ] **Step 6: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过；现有 `test_ai.py` 不受 `AiConfig` 新字段影响。

- [ ] **Step 7: 检查点**

Run: `git diff --stat`
Expected: `ai.py`、`config.py`、`.gitignore`、测试更新；不提交。

---

### Task 6: 流式问答与连接测试

**Files:**
- Modify: `src/boarddiff/ai.py`
- Test: `tests/test_ai_stream.py`

**Interfaces:**
- Consumes: `AiConfig`、`_post_json`、`BoarddiffError`。
- Produces:
  - `REPL_SYSTEM_PROMPT`
  - `chat_reply(question: str, context: str, config: AiConfig, history: list[dict] | None = None) -> Iterator[str]`
  - `test_connection(config: AiConfig, timeout: int | None = None) -> float`
  - `_iter_sse(lines) -> Iterator[str]`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_ai_stream.py
import pytest

from boarddiff.ai import AiConfig, _iter_sse, chat_reply, test_connection
from boarddiff.errors import BoarddiffError


def test_iter_sse_parses_content_deltas():
    lines = [
        b'data: {"choices":[{"delta":{"content":"风险"}}]}\n',
        b'data: {"choices":[{"delta":{"content":"较高"}}]}\n',
        b"data: [DONE]\n",
    ]
    assert list(_iter_sse(lines)) == ["风险", "较高"]


def test_chat_reply_non_stream(monkeypatch):
    monkeypatch.setattr("boarddiff.ai._post_json", lambda *a, **k: {
        "choices": [{"message": {"content": "这次改板风险较高。"}}]
    })
    config = AiConfig(base_url="http://x/v1", model="m", stream=False)
    assert list(chat_reply("风险？", "摘要", config)) == ["这次改板风险较高。"]


def test_chat_reply_falls_back_when_stream_fails(monkeypatch):
    def broken(*args, **kwargs):
        raise BoarddiffError("stream failed")
        yield ""

    monkeypatch.setattr("boarddiff.ai._stream_request", broken)
    monkeypatch.setattr("boarddiff.ai._complete_request", lambda *a, **k: "回退回答")
    config = AiConfig(base_url="http://x/v1", model="m", stream=True)
    assert list(chat_reply("问题", "摘要", config)) == ["回退回答"]


def test_test_connection_returns_elapsed(monkeypatch):
    monkeypatch.setattr("boarddiff.ai._post_json", lambda *a, **k: {
        "choices": [{"message": {"content": "pong"}}]
    })
    config = AiConfig(base_url="http://x/v1", model="m")
    assert test_connection(config) >= 0


def test_repl_prompt_requires_chinese():
    from boarddiff.ai import REPL_SYSTEM_PROMPT

    assert "中文" in REPL_SYSTEM_PROMPT
    assert "不要编造" in REPL_SYSTEM_PROMPT
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_ai_stream.py -v`
Expected: FAIL，`_iter_sse` / `chat_reply` 不存在。

- [ ] **Step 3: 写实现**

```python
# src/boarddiff/ai.py
import time
from collections.abc import Iterator

REPL_SYSTEM_PROMPT = (
    "你是硬件设计评审助手。只根据用户提供的工程变更摘要和风险列表回答，"
    "不要编造摘要中没有的信息，不要执行命令或修改文件。"
    "以中文为主，常见技术术语可以中英结合。"
)


def _iter_sse(lines) -> Iterator[str]:
    for raw in lines:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        line = raw.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            payload = json.loads(data)
        except json.JSONDecodeError:
            continue
        try:
            delta = payload["choices"][0].get("delta", {}).get("content")
        except (KeyError, IndexError, TypeError):
            continue
        if delta:
            yield str(delta)


def _headers(config: AiConfig) -> dict:
    headers = {"Content-Type": "application/json"}
    headers.update(config.headers)
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    return headers


def _stream_request(messages: list[dict], config: AiConfig) -> Iterator[str]:
    url = config.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": True,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(config),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            yield from _iter_sse(response)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BoarddiffError(f"流式请求失败：{exc}") from exc


def _complete_request(messages: list[dict], config: AiConfig) -> str:
    url = config.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": False,
    }
    data = _post_json(url, payload, _headers(config), config.timeout)
    try:
        message = data["choices"][0]["message"]
        content = (message.get("content") or message.get("reasoning_content") or "").strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise BoarddiffError("AI 返回结构异常") from exc
    if not content:
        raise BoarddiffError("AI 返回内容为空")
    return content


def chat_reply(
    question: str,
    context: str,
    config: AiConfig,
    history: list[dict] | None = None,
) -> Iterator[str]:
    messages = [{"role": "system", "content": REPL_SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-6:])
    messages.append(
        {
            "role": "user",
            "content": f"工程变更摘要：\n{context}\n\n问题：{question}",
        }
    )
    if config.stream:
        try:
            yield from _stream_request(messages, config)
            return
        except BoarddiffError:
            pass
    yield _complete_request(messages, config)


def test_connection(config: AiConfig, timeout: int | None = None) -> float:
    started = time.perf_counter()
    url = config.base_url.rstrip("/") + "/chat/completions"
    _post_json(
        url,
        {
            "model": config.model,
            "messages": [{"role": "user", "content": "ping"}],
            "temperature": 0,
            "max_tokens": 1,
            "stream": False,
        },
        _headers(config),
        timeout or config.timeout,
    )
    return time.perf_counter() - started
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_ai_stream.py tests/test_ai.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: `ai.py` 与新增测试；不提交。

---

### Task 7: REPL 命令解析与会话状态

**Files:**
- Create: `src/boarddiff/repl.py`（先只放解析与状态）
- Test: `tests/test_repl.py`

**Interfaces:**
- Consumes: `DiffResult`、`RiskFinding`、`CheckFinding`、`PartInfo`、`AiConfig`。
- Produces:
  - `ParsedCommand(name: str, args: list[str], options: set[str])`
  - `parse_command(line: str) -> ParsedCommand`
  - `ReplState`（字段：`old`、`new`、`result`、`findings`、`bom_rows`、`lcsc_parts`、`lcsc_degraded`、`check_findings`、`ai`、`ai_source`）
  - `is_interactive() -> bool`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_repl.py
from boarddiff.repl import ParsedCommand, ReplState, parse_command


def test_parse_diff_with_options():
    command = parse_command("/diff basic case2 --bom --skip-validate")
    assert command.name == "diff"
    assert command.args == ["basic", "case2"]
    assert command.options == {"--bom", "--skip-validate"}


def test_parse_command_without_slash():
    command = parse_command("check HEAD~1 HEAD --with-editor")
    assert command.name == "check"
    assert command.args == ["HEAD~1", "HEAD"]
    assert "--with-editor" in command.options


def test_parse_windows_path_with_spaces():
    command = parse_command('diff "C:\\Users\\a b\\proj" "D:\\new"')
    assert command.args == ["C:\\Users\\a b\\proj", "D:\\new"]


def test_parse_free_text_as_ask():
    command = parse_command("这次改板最大的风险是什么？")
    assert command.name == "ask"
    assert command.args == ["这次改板最大的风险是什么？"]


def test_parse_unknown_slash_command():
    command = parse_command("/foo bar")
    assert command.name == "unknown"
    assert command.args == ["/foo"]


def test_parse_empty_line():
    assert parse_command("   ").name == "empty"


def test_repl_state_starts_empty():
    state = ReplState()
    assert state.result is None
    assert state.ai is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_repl.py -v`
Expected: FAIL，`ModuleNotFoundError: No module named 'boarddiff.repl'`。

- [ ] **Step 3: 写实现**

```python
# src/boarddiff/repl.py
import shlex
import sys
from dataclasses import dataclass, field

from boarddiff.ai import AiConfig
from boarddiff.check import CheckFinding
from boarddiff.diff import DiffResult
from boarddiff.lcsc import PartInfo
from boarddiff.risk import RiskFinding

KNOWN_COMMANDS = {
    "diff", "check", "show", "ai", "model",
    "status", "help", "clear", "exit", "quit",
}
KNOWN_OPTIONS = {
    "--bom", "--lcsc", "--skip-validate", "--with-editor", "--verbose",
}


@dataclass
class ParsedCommand:
    name: str
    args: list[str] = field(default_factory=list)
    options: set[str] = field(default_factory=set)


@dataclass
class ReplState:
    old: str = ""
    new: str = ""
    result: DiffResult | None = None
    findings: list[RiskFinding] = field(default_factory=list)
    bom_rows: list[dict] = field(default_factory=list)
    lcsc_parts: dict[str, PartInfo] = field(default_factory=dict)
    lcsc_degraded: list[str] = field(default_factory=list)
    check_findings: list[CheckFinding] = field(default_factory=list)
    ai: AiConfig | None = None
    ai_source: str = "未配置"


def _split(text: str) -> list[str]:
    tokens = shlex.split(text, posix=False)
    return [
        token[1:-1]
        if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'"
        else token
        for token in tokens
    ]


def parse_command(line: str) -> ParsedCommand:
    text = line.strip()
    if not text:
        return ParsedCommand("empty")

    tokens = _split(text)
    first = tokens[0]
    has_slash = first.startswith("/")
    name = first[1:] if has_slash else first
    if name in KNOWN_COMMANDS:
        args: list[str] = []
        options: set[str] = set()
        for token in tokens[1:]:
            if token in KNOWN_OPTIONS:
                options.add(token)
            else:
                args.append(token)
        return ParsedCommand(name, args, options)
    if has_slash:
        return ParsedCommand("unknown", [first])
    return ParsedCommand("ask", tokens)


def is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_repl.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: `repl.py` 与测试新增；不提交。

---

### Task 8: REPL 执行、渲染、输入循环与 CLI 入口

**Files:**
- Modify: `src/boarddiff/repl.py`
- Modify: `src/boarddiff/check.py`
- Modify: `src/boarddiff/lcsc.py`
- Modify: `src/boarddiff/cli.py`
- Test: `tests/test_repl.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `resolve_ref`、`validate_project`、`load_project`、`diff_projects`、`analyze`、`build_bom`、`diff_bom`、`collect_parts`、`run_checks`、`run_editor_check`、`render_summary`、`render_domain`、`render_check`。
- Produces:
  - `check.changed_designators(result: DiffResult) -> list[str]`
  - `lcsc.collect_parts(project: Project, cache_dir: Path) -> tuple[dict[str, PartInfo], list[str]]`
  - `execute_diff(state, old, new, *, bom=False, lcsc=False, skip_validate=False) -> str`
  - `execute_check(state, old, new, *, with_editor=False) -> str`
  - `show_domain(state, domain: str) -> str`
  - `run_repl(*, console: Console | None = None, prompt_func=None) -> int`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_repl.py
from io import StringIO
from pathlib import Path

from rich.console import Console

from boarddiff.repl import execute_diff, execute_check, run_repl, show_domain

BASE = Path(__file__).parent / "fixtures" / "basic"
CASE2 = Path(__file__).parent / "fixtures" / "basic_v2" / "case2"


def test_execute_diff_updates_state_and_renders_risk():
    state = ReplState()
    text = execute_diff(state, str(BASE), str(CASE2), skip_validate=True)
    assert state.result is not None
    assert state.findings
    assert "风险提示" in text
    assert "R3" in text


def test_execute_check_renders_check_section():
    state = ReplState()
    text = execute_check(state, str(BASE), str(CASE2))
    assert "变更回归检查" in text
    assert state.check_findings is not None


def test_show_domain_requires_previous_result():
    state = ReplState()
    try:
        show_domain(state, "risks")
    except Exception as exc:
        assert "请先执行" in str(exc)
    else:
        raise AssertionError("应提示先执行 /diff")


def test_show_domain_reuses_result():
    state = ReplState()
    execute_diff(state, str(BASE), str(CASE2), skip_validate=True)
    text = show_domain(state, "risks")
    assert "R3" in text


def test_run_repl_help_and_exit():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    lines = iter(["/help", "/exit"])
    code = run_repl(console=console, prompt_func=lambda _: next(lines))
    assert code == 0
    assert "常用命令" in output.getvalue()
```

```python
# tests/test_cli.py
def test_no_args_in_non_tty_prints_help():
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "diff" in result.stdout
    assert "repl" in result.stdout
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_repl.py tests/test_cli.py -v`
Expected: FAIL，`execute_diff` / `run_repl` 不存在，或 CLI 无参数未返回帮助。

- [ ] **Step 3: 抽出共用函数**

在 `check.py` 末尾新增：

```python
def changed_designators(result) -> list[str]:
    changed: set[str] = set()
    for component in result.components.added:
        if component.designator.strip():
            changed.add(component.designator.strip())
    for change in result.components.modified:
        if change.designator.strip():
            changed.add(change.designator.strip())
    return sorted(changed)
```

在 `lcsc.py` 新增：

```python
from boarddiff.errors import BoarddiffError
from boarddiff.model import Project


def collect_parts(
    project: Project,
    cache_dir: Path,
) -> tuple[dict[str, PartInfo], list[str]]:
    if requests is None:
        raise BoarddiffError('未安装 requests 依赖，请先执行: pip install -e ".[lcsc]"')
    codes = sorted(
        {
            component.lcsc.strip()
            for schematic in project.schematics.values()
            for component in schematic.components
            if component.lcsc.strip()
        }
    )
    parts: dict[str, PartInfo] = {}
    degraded: list[str] = []
    for code in codes:
        part = fetch_part(code, cache_dir)
        if part is None or not part.in_stock:
            degraded.append(code)
        else:
            parts[code] = part
    return parts, degraded
```

把 `cli.py` 中的 `_collect_lcsc` 替换为导入 `collect_parts`，并删除 `_changed_designators` / `_collect_lcsc`。

- [ ] **Step 4: 实现 REPL 执行与循环**

```python
# src/boarddiff/repl.py
import time
from pathlib import Path

from rich.console import Console

from boarddiff.ai import config_from_env
from boarddiff.bom import build_bom, diff_bom
from boarddiff.check import changed_designators, run_checks, run_editor_check
from boarddiff.config import load_ai_settings
from boarddiff.diff import diff_projects
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lcsc import collect_parts
from boarddiff.project import load_project
from boarddiff.report import render_terminal
from boarddiff.risk import analyze
from boarddiff.ui.renderer import (
    ReportView,
    render_check,
    render_domain,
    render_summary,
)
from boarddiff.validate import validate_project

LCSC_CACHE_DIR = Path.home() / ".boarddiff" / "lcsc-cache"


def _display_ref(ref: str) -> str:
    path = Path(ref)
    return path.name if path.exists() else ref


def _view(state: ReplState, elapsed: float | None = None, validate_status: str = "") -> ReportView:
    return ReportView(
        result=state.result,
        findings=state.findings,
        old_label=_display_ref(state.old),
        new_label=_display_ref(state.new),
        bom_rows=state.bom_rows,
        lcsc_parts=state.lcsc_parts,
        lcsc_degraded=state.lcsc_degraded,
        elapsed=elapsed,
        validate_status=validate_status,
        overflow_hint="使用 /show all 展开",
    )


def execute_diff(
    state: ReplState,
    old: str,
    new: str,
    *,
    bom: bool = False,
    lcsc: bool = False,
    skip_validate: bool = False,
) -> str:
    started = time.perf_counter()
    old_path = resolve_ref(old)
    new_path = resolve_ref(new)
    if not skip_validate:
        problems = validate_project(old_path) + validate_project(new_path)
        if problems:
            raise BoarddiffError("\n".join(problems))
    old_project = load_project(old_path)
    new_project = load_project(new_path)
    result = diff_projects(old_project, new_project)
    findings = analyze(result, old_project, new_project)
    bom_rows = diff_bom(build_bom(old_project), build_bom(new_project)) if bom else []
    lcsc_parts, lcsc_degraded = (
        collect_parts(new_project, LCSC_CACHE_DIR) if lcsc else ({}, [])
    )
    state.old, state.new = old, new
    state.result, state.findings = result, findings
    state.bom_rows = bom_rows
    state.lcsc_parts, state.lcsc_degraded = lcsc_parts, lcsc_degraded
    status = "已跳过合法性校验" if skip_validate else "合法性校验通过"
    return render_summary(
        _view(state, time.perf_counter() - started, status),
        color=True,
    )


def execute_check(
    state: ReplState,
    old: str,
    new: str,
    *,
    with_editor: bool = False,
) -> str:
    old_path = resolve_ref(old)
    new_path = resolve_ref(new)
    old_project = load_project(old_path)
    new_project = load_project(new_path)
    result = diff_projects(old_project, new_project)
    findings = run_checks(new_project, changed_designators(result))
    if with_editor:
        findings.append(run_editor_check(new_path))
    state.check_findings = findings
    return render_check(findings, color=True)


def show_domain(state: ReplState, domain: str) -> str:
    if state.result is None:
        raise BoarddiffError("请先执行 /diff <旧工程> <新工程>。")
    return render_domain(_view(state), domain or "overview", color=True)


def _help_text() -> str:
    return (
        "常用命令（Commands）\n"
        "  /diff <旧> <新> [--bom] [--lcsc] [--skip-validate]\n"
        "  /check <旧> <新> [--with-editor]\n"
        "  /show files|components|nets|pcb|risks|warnings|all\n"
        "  /ai <问题>    基于上次 diff 提问\n"
        "  /model        查看或切换模型\n"
        "  /status       查看当前会话状态\n"
        "  /help /clear /exit"
    )


def _print_welcome(console: Console, state: ReplState) -> None:
    console.print("[bold #D97757]✻ boarddiff[/bold #D97757]")
    console.print("  嘉立创 EDA 工程变更审查工具")
    console.print(f"  当前目录：{Path.cwd()}", markup=False)
    if state.ai is None:
        console.print("  AI（人工智能）问答：未配置（核心功能可用） · 输入 /model 配置")
    else:
        console.print(f"  AI（人工智能）问答：{state.ai_source}")
    console.print("  输入 /diff <旧工程> <新工程> 开始，/help 查看全部命令")


def _make_prompt():
    from prompt_toolkit import PromptSession
    from prompt_toolkit.completion import PathCompleter, WordCompleter, merge_completers
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.patch_stdout import patch_stdout

    history_path = Path.home() / ".boarddiff" / "history"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    completer = merge_completers(
        [
            WordCompleter(sorted(KNOWN_COMMANDS), ignore_case=True),
            PathCompleter(expanduser=True),
        ]
    )
    session = PromptSession(
        history=FileHistory(str(history_path)),
        completer=completer,
        complete_while_typing=False,
    )
    def prompt(_prompt: str) -> str:
        with patch_stdout():
            return session.prompt("❯ ")

    return prompt


def run_repl(
    *,
    console: Console | None = None,
    prompt_func=None,
) -> int:
    console = console or Console()
    state = ReplState()
    try:
        state.ai = load_ai_settings()
        if state.ai is not None:
            state.ai_source = f"{state.ai.provider} / {state.ai.model}"
    except BoarddiffError as exc:
        console.print(f"[yellow]⚠ 配置读取失败：{exc}[/yellow]")
    _print_welcome(console, state)
    prompt_func = prompt_func or _make_prompt()

    while True:
        try:
            line = prompt_func("❯ ")
        except (EOFError, KeyboardInterrupt, StopIteration):
            console.print("\n再见。")
            return 0
        command = parse_command(line)
        try:
            if command.name == "empty":
                continue
            if command.name in {"exit", "quit"}:
                console.print("再见。")
                return 0
            if command.name == "help":
                console.print(_help_text(), markup=False)
            elif command.name == "clear":
                console.clear()
            elif command.name == "diff":
                if len(command.args) < 2:
                    raise BoarddiffError("用法：/diff <旧工程> <新工程> [--bom] [--lcsc] [--skip-validate]")
                console.print(
                    execute_diff(
                        state,
                        command.args[0],
                        command.args[1],
                        bom="--bom" in command.options,
                        lcsc="--lcsc" in command.options,
                        skip_validate="--skip-validate" in command.options,
                    ),
                    markup=False,
                )
            elif command.name == "check":
                if len(command.args) < 2:
                    raise BoarddiffError("用法：/check <旧工程> <新工程> [--with-editor]")
                console.print(
                    execute_check(
                        state,
                        command.args[0],
                        command.args[1],
                        with_editor="--with-editor" in command.options,
                    ),
                    markup=False,
                )
            elif command.name == "show":
                domain = command.args[0] if command.args else "overview"
                console.print(show_domain(state, domain), markup=False)
            elif command.name == "status":
                console.print(f"当前工程：{state.old or '未设置'} → {state.new or '未设置'}")
                console.print(f"上次结果：{'有' if state.result else '无'}")
                console.print(f"AI 配置：{state.ai_source}")
            elif command.name == "unknown":
                console.print(f"未知命令：{command.args[0]}。输入 /help 查看命令。")
            else:
                console.print("该命令尚未启用。输入 /help 查看可用命令。")
        except BoarddiffError as exc:
            console.print(f"[red]✗[/red] {exc}")
        except Exception as exc:
            console.print(f"[red]✗ 未预期错误：{exc}[/red]")
```

- [ ] **Step 5: 修改 `cli.py` 入口**

```python
app = typer.Typer(
    name="boarddiff",
    help="嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具",
    no_args_is_help=False,
)
```

```python
@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True),
) -> None:
    """boarddiff 命令行入口。"""
    if ctx.invoked_subcommand is None and not version:
        from boarddiff.repl import is_interactive, run_repl

        if is_interactive():
            raise typer.Exit(run_repl())
        typer.echo(ctx.get_help())
        raise typer.Exit(0)


@app.command()
def repl() -> None:
    """进入交互式会话（REPL）。"""
    from boarddiff.repl import run_repl

    raise typer.Exit(run_repl())
```

- [ ] **Step 6: 运行测试确认通过**

Run: `python -m pytest tests/test_repl.py tests/test_cli.py -v`
Expected: PASS。

- [ ] **Step 7: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 8: 检查点**

Run: `git diff --stat`
Expected: `repl.py`、`cli.py`、`check.py`、`lcsc.py`、测试更新；不提交。

---

### Task 9: REPL 模型命令与 AI 问答

**Files:**
- Modify: `src/boarddiff/repl.py`
- Test: `tests/test_repl.py`

**Interfaces:**
- Consumes: `PRESETS`、`load_ai_settings`、`chat_reply`、`build_prompt`、`test_connection`。
- Produces:
  - `handle_model(state: ReplState, args: list[str], console: Console) -> None`
  - `ask_ai(state: ReplState, question: str, console: Console) -> None`
  - `run_repl` 增加对 `/model`、`/ai` 与自由文本的分发。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_repl.py
import pytest

from boarddiff.errors import BoarddiffError
from boarddiff.repl import ReplState, ask_ai, handle_model


def test_model_status_when_unconfigured():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    handle_model(ReplState(), [], console)
    assert "未配置" in output.getvalue()


def test_model_use_ollama_sets_session_config():
    state = ReplState()
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    handle_model(state, ["use", "ollama"], console)
    assert state.ai is not None
    assert state.ai.provider == "ollama"
    assert state.ai.base_url == "http://localhost:11434/v1"
    assert state.ai.api_key == ""
    assert "仅当前会话" in output.getvalue()


def test_model_set_rejects_api_key():
    with pytest.raises(BoarddiffError, match="api_key"):
        handle_model(ReplState(), ["set", "api_key", "sk-123"], Console())


def test_ask_ai_requires_diff_result():
    with pytest.raises(BoarddiffError, match="请先执行"):
        ask_ai(ReplState(), "风险？", Console())


def test_ask_ai_streams_reply(monkeypatch):
    from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
    from boarddiff.ai import AiConfig

    state = ReplState(
        result=DiffResult(ComponentDiff(), NetDiff(), PcbDiff()),
        ai=AiConfig(base_url="http://x/v1", model="m", stream=True),
    )
    monkeypatch.setattr("boarddiff.repl.chat_reply", lambda *a, **k: iter(["风险", "较高"]))
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    ask_ai(state, "风险？", console)
    text = output.getvalue()
    assert "AI 回答" in text
    assert "风险较高" in text
    assert "人工确认" in text
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_repl.py -v`
Expected: FAIL，`handle_model` / `ask_ai` 不存在。

- [ ] **Step 3: 写实现**

```python
# src/boarddiff/repl.py 追加
from boarddiff.ai import build_prompt, chat_reply, test_connection
from boarddiff.config import PRESETS, load_ai_settings, mask_key


def _print_model_status(state: ReplState, console: Console) -> None:
    if state.ai is None:
        console.print("AI 问答：未配置（核心功能可用）")
        console.print("输入 /model use deepseek 或运行 boarddiff config init 配置。")
        return
    console.print(f"服务商（provider）：{state.ai.provider}")
    console.print(f"模型（model）：{state.ai.model}")
    console.print(f"接口地址（base_url）：{state.ai.base_url}")
    console.print(f"API Key：{mask_key(state.ai.api_key)}")
    console.print(f"流式（stream）：{'开启' if state.ai.stream else '关闭'}")


def handle_model(state: ReplState, args: list[str], console: Console) -> None:
    if not args:
        _print_model_status(state, console)
        return

    action = args[0]
    if action == "use":
        if len(args) < 2:
            raise BoarddiffError("用法：/model use <预设>，例如 /model use deepseek")
        preset = PRESETS.get(args[1])
        if preset is None:
            raise BoarddiffError(
                "未知预设：" + args[1] + "；可用：" + ", ".join(sorted(PRESETS))
            )
        import os

        api_key = os.environ.get(preset.key_env, "") if preset.key_env else ""
        state.ai = AiConfig(
            base_url=preset.base_url,
            model=preset.default_model,
            api_key=api_key,
            provider=preset.key,
            api_key_env=preset.key_env,
            stream=True,
        )
        state.ai_source = f"{preset.label} / {preset.default_model}"
        console.print(
            f"✓ 已切换模型：{preset.label} / {preset.default_model}（仅当前会话）"
        )
        return

    if action == "set":
        if len(args) < 3:
            raise BoarddiffError("用法：/model set <键> <值>")
        key, value = args[1], args[2]
        if key == "api_key":
            raise BoarddiffError(
                "为保护密钥，/model set 不接受 api_key；请使用 boarddiff config init "
                "或环境变量。"
            )
        if state.ai is None:
            state.ai = AiConfig(base_url="", model="")
        if key == "stream":
            state.ai.stream = value.lower() not in {"0", "false", "no", "off"}
        elif key == "timeout":
            state.ai.timeout = int(value)
        elif key in {"model", "base_url", "provider"}:
            setattr(state.ai, key, value)
        else:
            raise BoarddiffError("不支持的配置项：" + key)
        console.print(f"✓ 已更新 {key}（仅当前会话）")
        return

    if action == "test":
        if state.ai is None:
            raise BoarddiffError("尚未配置模型；先执行 /model use <预设>。")
        elapsed = test_connection(state.ai)
        console.print(f"✓ 连接成功（耗时 {elapsed:.2f}s）")
        return

    raise BoarddiffError("用法：/model [use <预设> | set <键> <值> | test]")


def ask_ai(state: ReplState, question: str, console: Console) -> None:
    if not question.strip():
        raise BoarddiffError("请输入问题，例如：/ai 这次改板最大的风险是什么？")
    if state.result is None:
        raise BoarddiffError("请先执行 /diff <旧工程> <新工程>。")
    if state.ai is None:
        raise BoarddiffError("AI 问答未配置；核心功能可用，输入 /model 配置。")

    context = build_prompt(state.result)
    if state.findings:
        context += "\n风险提示：\n" + "\n".join(
            f"[{item.rule}] {item.severity} {item.message}"
            f"（{', '.join(item.designators) or '-'}）"
            for item in state.findings
        )

    console.print("✻ AI 回答：")
    try:
        for chunk in chat_reply(question, context, state.ai):
            console.print(chunk, end="", markup=False)
        console.print("\n[dim]AI 生成内容，请结合报告人工确认。[/dim]")
    except BoarddiffError as exc:
        console.print(f"[yellow]⚠ 模型请求失败，已保留会话：{exc}[/yellow]")
```

- [ ] **Step 4: 在 `run_repl` 中分发**

把 `run_repl` 的 `else` 分支替换为：

```python
elif command.name == "model":
    handle_model(state, command.args, console)
elif command.name == "ai":
    ask_ai(state, " ".join(command.args), console)
elif command.name == "ask":
    ask_ai(state, " ".join(command.args), console)
else:
    console.print("该命令尚未启用。输入 /help 查看可用命令。")
```

- [ ] **Step 5: 运行测试确认通过**

Run: `python -m pytest tests/test_repl.py -v`
Expected: PASS。

- [ ] **Step 6: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 7: 检查点**

Run: `git diff --stat`
Expected: `repl.py` 与测试更新；不提交。

---

### Task 10: `config` 子命令

**Files:**
- Modify: `src/boarddiff/cli.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: `PRESETS`、`load_ai_settings`、`save_ai_settings`、`user_config_path`、`project_config_path`、`mask_key`、`test_connection`。
- Produces:
  - `boarddiff config init`
  - `boarddiff config show`
  - `boarddiff config test`
  - `boarddiff config path`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_config.py
from typer.testing import CliRunner

from boarddiff.cli import app
from boarddiff.ai import AiConfig

runner = CliRunner()


def test_config_path_command():
    result = runner.invoke(app, ["config", "path"])
    assert result.exit_code == 0
    assert "config.json" in result.stdout
    assert ".boarddiff.json" in result.stdout


def test_config_show_masks_key(monkeypatch):
    monkeypatch.setattr(
        "boarddiff.cli.load_ai_settings",
        lambda: AiConfig(
            base_url="http://x/v1",
            model="m",
            api_key="sk-1234567890",
            provider="custom",
        ),
    )
    result = runner.invoke(app, ["config", "show"])
    assert result.exit_code == 0
    assert "sk-****7890" in result.stdout
    assert "123456" not in result.stdout


def test_config_test_reports_success(monkeypatch):
    monkeypatch.setattr(
        "boarddiff.cli.load_ai_settings",
        lambda: AiConfig(base_url="http://x/v1", model="m"),
    )
    monkeypatch.setattr("boarddiff.cli.test_connection", lambda config: 0.12)
    result = runner.invoke(app, ["config", "test"])
    assert result.exit_code == 0
    assert "连接成功" in result.stdout


def test_config_init_saves_user_config(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    monkeypatch.setattr("boarddiff.cli.user_config_path", lambda: target)
    monkeypatch.setattr("boarddiff.cli.test_connection", lambda config: 0.12)
    result = runner.invoke(
        app,
        ["config", "init"],
        input="1\n\n\n1\n",
    )
    assert result.exit_code == 0
    assert target.exists()
    payload = target.read_text(encoding="utf-8")
    assert "deepseek" in payload
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL，`config` 子命令不存在。

- [ ] **Step 3: 在 `cli.py` 中加 `config` 子应用**

```python
from boarddiff.ai import test_connection
from boarddiff.config import (
    PRESETS,
    load_ai_settings,
    mask_key,
    project_config_path,
    save_ai_settings,
    user_config_path,
)

config_app = typer.Typer(help="模型配置（Model）")
app.add_typer(config_app, name="config")


@config_app.command("path")
def config_path() -> None:
    """显示用户配置与项目配置路径。"""
    typer.echo(f"用户配置：{user_config_path()}")
    typer.echo(f"项目配置：{project_config_path()}")


@config_app.command("show")
def config_show() -> None:
    """查看当前生效配置（Key 打码）。"""
    settings = load_ai_settings()
    if settings is None:
        typer.echo("未配置模型；核心功能可用。运行 boarddiff config init 配置。")
        return
    typer.echo(f"服务商（provider）：{settings.provider}")
    typer.echo(f"模型（model）：{settings.model}")
    typer.echo(f"接口地址（base_url）：{settings.base_url}")
    typer.echo(f"API Key：{mask_key(settings.api_key)}")
    typer.echo(f"流式（stream）：{'开启' if settings.stream else '关闭'}")


@config_app.command("test")
def config_test() -> None:
    """发送最小请求测试连通性。"""
    settings = load_ai_settings()
    if settings is None:
        typer.echo("未配置模型；先运行 boarddiff config init。", err=True)
        raise typer.Exit(1)
    try:
        elapsed = test_connection(settings)
    except BoarddiffError as exc:
        typer.echo(f"✗ 连接失败：{exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"✓ 连接成功（耗时 {elapsed:.2f}s）")


@config_app.command("init")
def config_init() -> None:
    """引导式配置：选预设 → 填地址/模型/Key → 测试连接 → 保存。"""
    choices = list(PRESETS.items())
    typer.echo("选择模型服务商（provider）：")
    for index, (_, preset) in enumerate(choices, start=1):
        typer.echo(f"  {index}. {preset.label}")
    raw = typer.prompt("请输入序号", default="1")
    try:
        preset = choices[int(raw) - 1][1]
    except (ValueError, IndexError):
        typer.echo("序号无效。", err=True)
        raise typer.Exit(1)

    base_url = typer.prompt("接口地址（base_url）", default=preset.base_url)
    model = typer.prompt("模型名称（model）", default=preset.default_model)
    key_source = "1"
    if preset.requires_key:
        typer.echo("API Key 来源：")
        typer.echo("  1. 从环境变量读取（推荐）")
        typer.echo("  2. 直接输入（将保存到本机配置文件）")
        key_source = typer.prompt("请选择", default="1")

    api_key = ""
    api_key_env = preset.key_env
    if key_source == "2":
        api_key = typer.prompt("API Key", hide_input=True)

    settings = AiConfig(
        base_url=base_url,
        model=model,
        api_key=api_key,
        provider=preset.key,
        api_key_env=api_key_env,
        stream=True,
    )
    try:
        elapsed = test_connection(settings)
        typer.echo(f"正在测试连接…… ✓ 连接成功（耗时 {elapsed:.2f}s）")
    except BoarddiffError as exc:
        typer.echo(f"⚠ 连接测试失败：{exc}")
        if not typer.confirm("仍要保存配置吗？", default=False):
            raise typer.Exit(1)

    path = save_ai_settings(settings)
    typer.echo(f"配置已保存到 {path}")
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_config.py -v`
Expected: PASS。

- [ ] **Step 5: 跑全量回归**

Run: `python -m pytest tests -q`
Expected: 全部通过。

- [ ] **Step 6: 检查点**

Run: `git diff --stat`
Expected: `cli.py`、`config.py`、测试更新；不提交。

---

### Task 11: 回归、真实工程冒烟与文档边界

**Files:**
- 验证：`tests/`、`src/boarddiff/`、`tmp_compare/`
- 不修改：`README.md`、`docs/demo-script.md`、`docs/assets/demo.svg`

**Interfaces:**
- Consumes: 前面所有任务。
- Produces: 可交付的验证记录（写在执行回复中，不新建 README）。

- [ ] **Step 1: 全量测试**

Run: `python -m pytest tests -q`
Expected: 全部通过，数量不少于 67。

- [ ] **Step 2: 检查中文摘要与颜色降级**

Run:

```powershell
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --skip-validate
```

Expected: 出现“工程变更审查”“文件变更”“元件变更”“网络变更”“PCB 变更”“风险提示”“高风险（HIGH）”。

- [ ] **Step 3: 检查无颜色与文件输出**

Run:

```powershell
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --skip-validate --no-color
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --skip-validate --output tmp_report.txt
```

Expected: 屏幕输出无 ANSI；`tmp_report.txt` 无 ANSI，包含中文摘要。
检查后清理：`Remove-Item tmp_report.txt -ErrorAction SilentlyContinue`。

- [ ] **Step 4: 检查非 TTY 不进入 REPL**

Run:

```powershell
"" | boarddiff
```

Expected: 输出中文帮助，退出码 0，不挂起。

- [ ] **Step 5: 真实工程冒烟**

Run:

```powershell
boarddiff diff tmp_compare/verA tmp_compare/verB --skip-validate --no-color
```

Expected: 正常输出 PCB 走线/过孔统计，不崩溃。

- [ ] **Step 6: 检查 Markdown/JSON 未变**

Run:

```powershell
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --skip-validate --bom
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format json --skip-validate
```

Expected: Markdown 仍含“## 元件变更”“## 风险提示”“## BOM 对比”；JSON 可被 `json.loads` 解析。

- [ ] **Step 7: 检查工作区**

Run: `git status --short`
Expected: 只出现本次计划涉及的文件与原有的未提交改动；没有 README / demo SVG 变更。

- [ ] **Step 8: 交付说明**

在回复中说明：

- 已完成的视觉层、REPL、模型接入；
- 未配置 API 时核心功能可用；
- 新增依赖 `prompt_toolkit`；
- 测试数量与真实工程冒烟结果；
- 未提交 git，提交需用户明确要求。

---

## 自审

### Spec 覆盖检查

| Spec 章节 | 对应任务 |
| --- | --- |
| 4. 视觉语言、配色、符号、文案规范 | Task 1–4 |
| 4.3 单次命令输出结构 | Task 3–4 |
| 4.4 中文/中英结合文案 | Task 1–10（所有文案常量与提示） |
| 5.1–5.2 REPL 入口与欢迎屏 | Task 8 |
| 5.3 命令集 | Task 7–9 |
| 5.4 会话状态 | Task 7–9 |
| 5.5 输入体验（历史/补全/快捷键） | Task 8 |
| 5.6 REPL 报告呈现 | Task 8 |
| 6.1–6.2 模型原则与优先级 | Task 5 |
| 6.3–6.4 配置结构与预设 | Task 5 |
| 6.5 配置命令 | Task 10 |
| 6.6 REPL 内配置 | Task 9 |
| 6.7 问答流程 | Task 6、Task 9 |
| 6.8 安全与隐私 | Task 5、Task 9 |
| 7. 错误处理 | Task 4、Task 8、Task 9 |
| 8. 兼容性 | Task 4、Task 8、Task 11 |
| 9. 测试策略 | Task 1–11 |
| 10. 分阶段实施 | Task 1–4（阶段 1）、Task 7–8（阶段 2）、Task 5–6、9–10（阶段 3）、Task 11（阶段 4） |

### 占位符扫描

- 未使用 `TBD`、`TODO`、`implement later`、`fill in details`。
- 每个代码步骤都给出了实际函数、参数或测试断言。
- 未使用“类似 Task N”省略代码；需要的接口在各任务中重复给出。

### 类型与接口一致性

- `ReportView` 字段在 Task 3 定义，Task 4、Task 8 使用同一组字段。
- `AiConfig` 在 Task 5 扩展，Task 6、Task 9 使用 `stream`、`timeout`、`provider`、`api_key_env`。
- `ReplState` 在 Task 7 定义，Task 8、Task 9 使用同一组字段。
- `collect_parts` 在 Task 8 定义，`cli.py` 与 `repl.py` 共用。
- `changed_designators` 在 Task 8 定义，`cli.py` 与 `repl.py` 共用。
- `render_check` 在 Task 3 定义，Task 4、Task 8 使用。

### 已知边界

- REPL 的 `prompt_toolkit` 输入框在真实终端才启用；测试通过注入 `prompt_func` 覆盖循环逻辑。
- `config init` 的交互使用 `typer.prompt`，Key 使用 `hide_input=True`；测试通过 `CliRunner` 输入驱动。
- 本次不更新 README、演示脚本与 `demo.svg`；如需要同步，另行确认。
