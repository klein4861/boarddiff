import importlib.metadata
import json
from dataclasses import asdict
from io import StringIO
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from boarddiff import lcsc as lcsc_module
from boarddiff.ai import config_from_env, summarize
from boarddiff.bom import build_bom, diff_bom
from boarddiff.check import CheckFinding, run_checks, run_editor_check
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lcsc import PartInfo, fetch_part
from boarddiff.model import Project
from boarddiff.project import load_project
from boarddiff.report import render_json, render_markdown, render_terminal
from boarddiff.risk import analyze
from boarddiff.validate import validate_project

app = typer.Typer(name="boarddiff", help="嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具")
LCSC_CACHE_DIR = Path.home() / ".boarddiff" / "lcsc-cache"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(importlib.metadata.version("boarddiff"))
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True),
) -> None:
    """boarddiff 命令行入口。"""


@app.command()
def diff(
    old: str,
    new: str,
    format: str = typer.Option("terminal", "--format", help="输出格式: terminal | markdown | json"),
    output: Path | None = typer.Option(None, "--output", help="输出文件路径，默认输出到 stdout"),
    skip_validate: bool = typer.Option(False, "--skip-validate", help="跳过 lceda-pro 校验"),
    bom: bool = typer.Option(False, "--bom", help="追加 BOM 对比表"),
    lcsc: bool = typer.Option(False, "--lcsc", help="追加器件商城信息（需安装 [lcsc] 依赖）"),
    ai_summary: bool = typer.Option(
        False, "--ai-summary", help="追加 AI 变更摘要（需设置 BOARDDIFF_AI_* 环境变量）"
    ),
) -> None:
    """对比两个工程并输出变更报告。"""
    old_path = resolve_ref(old)
    new_path = resolve_ref(new)

    if not skip_validate:
        problems = validate_project(old_path) + validate_project(new_path)
        if problems:
            for problem in problems:
                typer.echo(problem, err=True)
            raise typer.Exit(code=1)

    try:
        old_project = load_project(old_path)
    except (FileNotFoundError, StopIteration) as exc:
        raise BoarddiffError(f"无法加载旧工程: {old}") from exc

    try:
        new_project = load_project(new_path)
    except (FileNotFoundError, StopIteration) as exc:
        raise BoarddiffError(f"无法加载新工程: {new}") from exc

    result = diff_projects(old_project, new_project)
    findings = analyze(result, old_project, new_project)

    bom_rows = diff_bom(build_bom(old_project), build_bom(new_project)) if bom else []
    lcsc_parts, lcsc_degraded = _collect_lcsc(new_project) if lcsc else ({}, [])

    ai_text = None
    if ai_summary:
        try:
            ai_text = summarize(result, config_from_env())
        except BoarddiffError as exc:
            typer.echo(f"警告：{exc}；已跳过 AI 摘要。", err=True)

    if format == "terminal":
        text = render_terminal(result, findings, ai_summary=ai_text)
        if bom:
            text += _render_bom_terminal(bom_rows)
        if lcsc:
            text += _render_lcsc_terminal(lcsc_parts, lcsc_degraded)
    elif format == "markdown":
        text = render_markdown(result, findings, ai_summary=ai_text)
        if bom:
            text += _render_bom_markdown(bom_rows)
        if lcsc:
            text += _render_lcsc_markdown(lcsc_parts, lcsc_degraded)
    elif format == "json":
        text = render_json(result, ai_summary=ai_text)
        if bom or lcsc:
            text = _render_json_extended(
                result,
                bom_rows,
                lcsc_parts,
                lcsc_degraded,
                include_bom=bom,
                include_lcsc=lcsc,
                ai_summary=ai_text,
            )
    else:
        raise BoarddiffError(f"未知输出格式: {format}（可用 terminal/markdown/json）")

    if output is None:
        typer.echo(text)
        return

    if output.parent and not output.parent.exists():
        raise BoarddiffError(f"输出目录不存在: {output.parent}")
    output.write_text(text, encoding="utf-8")


@app.command()
def check(
    old: str,
    new: str,
    with_editor: bool = typer.Option(
        False,
        "--with-editor",
        help="追加 C5：经 lceda-pro invoke 调用 sch_Drc.check",
    ),
) -> None:
    """对两个工程的变更范围执行 C1-C4 回归检查。"""
    old_path = resolve_ref(old)
    new_path = resolve_ref(new)

    try:
        old_project = load_project(old_path)
    except (FileNotFoundError, StopIteration) as exc:
        raise BoarddiffError(f"无法加载旧工程: {old}") from exc

    try:
        new_project = load_project(new_path)
    except (FileNotFoundError, StopIteration) as exc:
        raise BoarddiffError(f"无法加载新工程: {new}") from exc

    result = diff_projects(old_project, new_project)
    changed = _changed_designators(result)
    findings = run_checks(new_project, changed)

    if with_editor:
        findings.append(run_editor_check(new_path))

    _render_check(findings)


def _changed_designators(result: DiffResult) -> list[str]:
    changed: set[str] = set()
    for component in result.components.added:
        if component.designator.strip():
            changed.add(component.designator.strip())
    for change in result.components.modified:
        if change.designator.strip():
            changed.add(change.designator.strip())
    return sorted(changed)


def _render_check(findings: list[CheckFinding]) -> None:
    typer.echo("变更回归检查")
    if not findings:
        typer.echo("未发现问题")
        return
    for finding in findings:
        designators = (
            ", ".join(finding.designators) if finding.designators else "-"
        )
        location = f"（{finding.page}）" if finding.page else ""
        typer.echo(
            f"[{finding.code}] {finding.message}{location}：{designators}"
        )


_CHANGE_LABELS = {"added": "新增", "removed": "删除", "modified": "修改"}


def _collect_lcsc(project: Project) -> tuple[dict[str, PartInfo], list[str]]:
    if lcsc_module.requests is None:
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
        part = fetch_part(code, LCSC_CACHE_DIR)
        if part is None or not part.in_stock:
            degraded.append(code)
        else:
            parts[code] = part
    return parts, degraded


def _render_bom_terminal(rows: list[dict]) -> str:
    buffer = StringIO()
    console = Console(file=buffer, force_terminal=False, width=120)
    console.print()
    console.print("## BOM 对比")
    if not rows:
        console.print("  无变更")
        return buffer.getvalue()

    table = Table()
    table.add_column("位号")
    table.add_column("变更")
    table.add_column("字段")
    table.add_column("原值")
    table.add_column("新值")
    for row in rows:
        change = row["change"]
        if change == "modified":
            for field, (old_value, new_value) in row["fields"].items():
                table.add_row(
                    row["designator"],
                    _CHANGE_LABELS[change],
                    field,
                    str(old_value),
                    str(new_value),
                )
        else:
            table.add_row(row["designator"], _CHANGE_LABELS[change], "", "", "")
    console.print(table)
    return buffer.getvalue()


def _render_bom_markdown(rows: list[dict]) -> str:
    lines = ["", "## BOM 对比", ""]
    if not rows:
        lines.append("- 无变更")
        return "\n".join(lines) + "\n"

    lines.append("| 位号 | 变更 | 字段 | 原值 | 新值 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for row in rows:
        change = row["change"]
        if change == "modified":
            for field, (old_value, new_value) in row["fields"].items():
                lines.append(
                    f"| {row['designator']} | {_CHANGE_LABELS[change]} | "
                    f"{field} | {old_value} | {new_value} |"
                )
        else:
            lines.append(
                f"| {row['designator']} | {_CHANGE_LABELS[change]} |  |  |  |"
            )
    return "\n".join(lines) + "\n"


def _render_lcsc_terminal(parts: dict[str, PartInfo], degraded: list[str]) -> str:
    buffer = StringIO()
    console = Console(file=buffer, force_terminal=False, width=120)
    console.print()
    console.print("## 器件商城信息")
    if not parts and not degraded:
        console.print("  无 LCSC 器件")
        return buffer.getvalue()

    if parts:
        table = Table()
        table.add_column("LCSC")
        table.add_column("名称")
        table.add_column("封装")
        table.add_column("库存")
        table.add_column("价格")
        for part in parts.values():
            table.add_row(
                part.lcsc,
                part.name,
                part.package,
                "有货",
                f"{part.price:.4f}" if part.price is not None else "-",
            )
        console.print(table)
    if degraded:
        console.print("离线降级，无法获取商城信息：" + ", ".join(degraded))
    return buffer.getvalue()


def _render_lcsc_markdown(parts: dict[str, PartInfo], degraded: list[str]) -> str:
    lines = ["", "## 器件商城信息", ""]
    if not parts and not degraded:
        lines.append("- 无 LCSC 器件")
        return "\n".join(lines) + "\n"

    if parts:
        lines.append("| LCSC | 名称 | 封装 | 库存 | 价格 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for part in parts.values():
            price = f"{part.price:.4f}" if part.price is not None else "-"
            lines.append(
                f"| {part.lcsc} | {part.name} | {part.package} | 有货 | {price} |"
            )
    if degraded:
        lines.append("离线降级，无法获取商城信息：" + ", ".join(degraded))
    return "\n".join(lines) + "\n"


def _render_json_extended(
    result: DiffResult,
    bom_rows: list[dict],
    lcsc_parts: dict[str, PartInfo],
    lcsc_degraded: list[str],
    include_bom: bool,
    include_lcsc: bool,
    ai_summary: str | None = None,
) -> str:
    payload = asdict(result)
    if ai_summary:
        payload["ai_summary"] = ai_summary
    if include_bom:
        payload["bom"] = bom_rows
    if include_lcsc:
        payload["lcsc"] = {
            "parts": [asdict(part) for part in lcsc_parts.values()],
            "degraded": lcsc_degraded,
        }
    return json.dumps(payload, ensure_ascii=False, indent=2)
