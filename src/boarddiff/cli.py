import importlib.metadata
from pathlib import Path

import typer

from boarddiff.check import CheckFinding, run_checks, run_editor_check
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.project import load_project
from boarddiff.report import render_json, render_markdown, render_terminal
from boarddiff.risk import analyze
from boarddiff.validate import validate_project

app = typer.Typer(name="boarddiff", help="嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具")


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

    if format == "terminal":
        text = render_terminal(result, findings)
    elif format == "markdown":
        text = render_markdown(result, findings)
    elif format == "json":
        text = render_json(result)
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
