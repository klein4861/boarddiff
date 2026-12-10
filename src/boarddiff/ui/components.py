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
