import importlib.metadata
import json
import os
import sys
import time
from functools import wraps
from dataclasses import asdict
from pathlib import Path

import typer

from boarddiff.ai import AiConfig, config_from_env, summarize, test_connection
from boarddiff.bom import build_bom, diff_bom
from boarddiff.check import CheckFinding, changed_designators, run_checks, run_editor_check
from boarddiff.config import (
    PRESETS,
    load_ai_settings,
    mask_key,
    project_config_path,
    save_ai_settings,
    user_config_path,
)
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lcsc import PartInfo, collect_parts
from boarddiff.project import load_project
from boarddiff.report import render_json, render_markdown, render_terminal
from boarddiff.risk import analyze
from boarddiff.ui.renderer import render_check as render_check_command
from boarddiff.validate import validate_project

app = typer.Typer(
    name="boarddiff",
    help="嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具",
    no_args_is_help=False,
)
LCSC_CACHE_DIR = Path.home() / ".boarddiff" / "lcsc-cache"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(importlib.metadata.version("boarddiff"))
        raise typer.Exit()


def _cli_error_handler(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except BoarddiffError as exc:
            typer.echo(f"错误：{exc}", err=True)
            raise typer.Exit(1) from exc

    return wrapper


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


@app.command()
@_cli_error_handler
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
    verbose: bool = typer.Option(False, "--verbose", help="展开全部变更条目"),
    no_color: bool = typer.Option(False, "--no-color", help="禁用颜色输出"),
) -> None:
    """对比两个工程并输出变更报告。"""
    started = time.perf_counter()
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
    lcsc_parts, lcsc_degraded = (
        collect_parts(new_project, LCSC_CACHE_DIR) if lcsc else ({}, [])
    )

    ai_text = None
    if ai_summary:
        try:
            ai_text = summarize(result, config_from_env())
        except BoarddiffError as exc:
            typer.echo(f"警告：{exc}；已跳过 AI 摘要。", err=True)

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
@_cli_error_handler
def check(
    old: str,
    new: str,
    with_editor: bool = typer.Option(
        False,
        "--with-editor",
        help="追加 C5：经 lceda-pro invoke 调用 sch_Drc.check",
    ),
    no_color: bool = typer.Option(False, "--no-color", help="禁用颜色输出"),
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
    changed = changed_designators(result)
    findings = run_checks(new_project, changed)

    if with_editor:
        findings.append(run_editor_check(new_path))

    _render_check(findings, no_color=no_color)

def _render_check(findings: list[CheckFinding], no_color: bool = False) -> None:
    typer.echo(
        render_check_command(findings, color=_use_color(no_color, None)),
        nl=False,
    )


_CHANGE_LABELS = {"added": "新增", "removed": "删除", "modified": "修改"}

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

    path = save_ai_settings(settings, path=user_config_path())
    typer.echo(f"配置已保存到 {path}")
