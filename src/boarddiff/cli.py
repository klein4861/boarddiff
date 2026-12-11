import importlib.metadata
import json
import os
import string
import sys
import time
from functools import wraps
from dataclasses import asdict
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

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
from boarddiff.discovery import (
    ProjectCandidate,
    candidate_location,
    discover_projects,
    display_path,
)
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.epro2 import extract_pcb as extract_epro2_pcb
from boarddiff.epro2 import extract_project as extract_epro2_project
from boarddiff.epro2 import list_pcbs as list_epro2_pcbs
from boarddiff.eprj2 import extract_eprj2
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lceda import open_hint, open_project
from boarddiff.lcsc import PartInfo, collect_parts
from boarddiff.project import load_project
from boarddiff.provenance import read_provenance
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


def _print_candidates(candidates: list[ProjectCandidate]) -> None:
    table = Table(
        box=None,
        show_header=True,
        header_style="bold",
        pad_edge=False,
        padding=(0, 1),
    )
    table.add_column("编号", justify="right", no_wrap=True)
    table.add_column("工程", no_wrap=True)
    table.add_column("格式", no_wrap=True)
    table.add_column("状态", no_wrap=True)
    table.add_column("来源 / 位置", overflow="fold")
    for item in candidates:
        if item.format == "eprj2":
            status = "可对比（自动转）"
        elif item.supported:
            status = "可对比"
        else:
            status = "需先提取 PCB"
        location = candidate_location(item)
        origin = f"{item.source}\n{location}" if item.source else location
        table.add_row(
            str(item.index),
            item.label,
            item.format,
            status,
            origin,
        )
    typer.echo("当前目录可用工程：")
    Console().print(table)
    if any(item.format == "eprj2" for item in candidates):
        typer.echo()
        typer.echo(
            "提示：boarddiff extract <编号> 可导出 .eprj2；"
            "boarddiff compare --pick 可直接选择对比。"
        )


def _notice_candidate_index(target: Path) -> None:
    resolved = Path(target).resolve()
    for item in discover_projects(Path.cwd()):
        if item.path.resolve() == resolved:
            typer.echo(f"已加入工程列表：编号 {item.index}")
            return
    typer.echo("重新运行 boarddiff projects，可在编号列表中看到这个工程。")


def _auto_export_name(out_root: Path, source: Path, uuid: str) -> str:
    root = Path(out_root)
    if root.exists():
        for child in root.iterdir():
            if not child.is_dir():
                continue
            data = read_provenance(child)
            if (
                data.get("source") == str(source.resolve())
                and data.get("source_uuid") == uuid
            ):
                return child.name
    for letter in string.ascii_uppercase:
        name = f"pcb{letter}"
        if not (root / name).exists():
            return name
    return f"pcb_{uuid[:8]}"


def _print_pcb_docs(docs) -> None:
    table = Table(
        box=None,
        show_header=True,
        header_style="bold",
        pad_edge=False,
        padding=(0, 1),
    )
    table.add_column("UUID", no_wrap=True)
    table.add_column("行数", justify="right")
    table.add_column("走线", justify="right")
    table.add_column("标题", overflow="fold")
    table.add_column("状态", no_wrap=True)
    for doc in docs:
        table.add_row(
            doc.uuid,
            str(doc.rows),
            str(doc.tracks),
            doc.title or "未命名",
            doc.status,
        )
    Console().print(table)


def _pick_candidate(
    candidates: list[ProjectCandidate], index: int | None, label: str
) -> ProjectCandidate:
    if index is None:
        raise BoarddiffError(f"请提供{label}编号，或使用 --pick 交互选择")
    for item in candidates:
        if item.index == index:
            return item
    raise BoarddiffError(
        f"{label}编号无效：{index}（可用范围 1-{len(candidates)}）"
    )


def _resolve_candidate(candidate: ProjectCandidate) -> Path:
    if candidate.format == "eprj3":
        return candidate.path
    if candidate.format == "eprj2":
        target = extract_eprj2(candidate.path)
        typer.echo(f"已转换 .eprj2：{display_path(candidate.path)} -> {target}")
        return target
    raise BoarddiffError(
        f"{candidate.format} 暂不支持直接对比：{candidate.note}"
    )


@app.command()
def projects() -> None:
    """列出当前目录下可用的 .eprj3 / .eprj2 / .epro2。"""
    candidates = discover_projects(Path.cwd())
    if not candidates:
        typer.echo("当前目录未找到 .eprj3 / .eprj2 / .epro2 工程。")
        return
    _print_candidates(candidates)


@app.command("open")
@_cli_error_handler
def open_command(
    target: str | None = typer.Argument(
        None,
        help="工程编号，或工程文件/目录路径",
    ),
    path: Path | None = typer.Option(None, "--path", help="直接指定工程文件或目录"),
    headless: bool = typer.Option(
        False, "--headless", help="后台打开，不显示嘉立创EDA 窗口"
    ),
) -> None:
    """在嘉立创EDA 中打开工程，继续双向编辑。"""
    if path is not None:
        selected = path
    elif target is not None and not target.isdigit():
        selected = Path(target)
    else:
        candidates = discover_projects(Path.cwd())
        if not candidates:
            raise BoarddiffError("当前目录未找到可打开的工程。")
        _print_candidates(candidates)
        index = int(target) if target is not None else typer.prompt(
            "要打开的工程编号",
            type=int,
        )
        selected = _pick_candidate(candidates, index, "工程").path

    result = open_project(selected, headless=headless)
    typer.echo(open_hint(result))


@app.command()
@_cli_error_handler
def extract(
    index: int = typer.Argument(..., help="projects 列表中的工程编号"),
    out: Path | None = typer.Option(None, "--out", help="导出目录（默认使用本地缓存）"),
    list_only: bool = typer.Option(False, "--list", help="列出 .epro2 中的 PCB"),
    uuid: str | None = typer.Option(None, "--uuid", help=".epro2 中的 PCB uuid"),
    name: str | None = typer.Option(None, "--name", help=".epro2 PCB 导出名称"),
    force: bool = typer.Option(False, "--force", help="覆盖同名且来源不同的导出目录"),
    full: bool = typer.Option(
        False,
        "--full",
        help=".epro2 整工程提取（原理图 + PCB + 面板）",
    ),
) -> None:
    """读取并导出指定工程；.eprj2 会自动转换为 .eprj3。"""
    candidates = discover_projects(Path.cwd())
    if not candidates:
        raise BoarddiffError("当前目录未找到可读取的工程。")
    _print_candidates(candidates)
    candidate = _pick_candidate(candidates, index, "工程")
    if candidate.format == "eprj3":
        typer.echo(f"工程目录：{candidate.path}")
        typer.echo("可直接打开：boarddiff open " + str(candidate.index))
        typer.echo("可直接对比：boarddiff diff <旧目录> <新目录>")
        return
    if candidate.format == "eprj2":
        typer.echo(f"正在读取 .eprj2：{candidate.path}")
        target = extract_eprj2(candidate.path, out_root=out)
        sch_count = len(list((target / "sch").rglob("*.esch2"))) if (target / "sch").exists() else 0
        pcb_count = len(list((target / "pcb").glob("*.epcb2"))) if (target / "pcb").exists() else 0
        typer.echo(f"✓ 已生成 .eprj3：{target}")
        typer.echo(f"  原理图 {sch_count} 个，PCB {pcb_count} 个")
        typer.echo(f"  来源：{candidate.path}")
        _notice_candidate_index(target)
        typer.echo("下一步：")
        typer.echo(f"  boarddiff open \"{target}\"")
        typer.echo(f"  boarddiff diff \"{target}\" <另一个工程目录>")
        return
    if candidate.format == "epro2":
        if full:
            output_root = out or Path("tmp_compare")
            target_name = name or candidate.path.stem
            target = output_root / target_name
            sch_count, pcb_count, target = extract_epro2_project(
                candidate.path,
                target,
                name=target_name,
                force=force,
            )
            panel_count = (
                len(list((target / "panel").glob("*.epan2")))
                if (target / "panel").exists()
                else 0
            )
            typer.echo(f"✓ 已提取整工程：{target}")
            typer.echo(
                f"  原理图 {sch_count} 个，PCB {pcb_count} 个，"
                f"面板 {panel_count} 个"
            )
            typer.echo(f"  来源：{candidate.path}")
            _notice_candidate_index(target)
            typer.echo(f"下一步：boarddiff open \"{target}\"")
            return
        if uuid:
            output_root = out or Path("tmp_compare")
            target_name = name or _auto_export_name(
                output_root, candidate.path, uuid
            )
            if not name:
                typer.echo(f"未指定 --name，自动命名：{target_name}")
            rows, tracks, target = extract_epro2_pcb(
                candidate.path, uuid, target_name, output_root, force=force
            )
            typer.echo(f"✓ 已导出 PCB：{target}")
            typer.echo(f"  {rows} 行，{tracks} 条走线")
            typer.echo(f"  来源：{candidate.path.name} # {uuid}")
            _notice_candidate_index(target)
            typer.echo(f"下一步：boarddiff open \"{target}\"")
            typer.echo(f"对比：boarddiff diff \"{target}\" <另一个工程目录>")
            return
        docs = list_epro2_pcbs(candidate.path)
        if not docs:
            raise BoarddiffError("该 .epro2 中没有找到 PCB 文档。")
        typer.echo(f"{candidate.path.name} 中的 PCB：")
        _print_pcb_docs(docs)
        valid = [doc for doc in docs if not doc.deleted]
        if valid:
            typer.echo("下一步：")
            for offset, doc in enumerate(valid[:2]):
                suffix = "A" if offset == 0 else "B"
                typer.echo(
                    f"  boarddiff extract {index} --uuid {doc.uuid} "
                    f"--name pcb{suffix} --out tmp_compare"
                )
            typer.echo("导出后运行 boarddiff projects，再用 boarddiff compare --old/--new 对比。")
        return
    raise BoarddiffError(
        f"{candidate.format} 不能直接读取；"
        "请先用 python scripts/epro2_pcb_extract.py ... --list 提取 PCB。"
    )


@app.command("extract-eprj2")
@_cli_error_handler
def extract_eprj2_command(
    source: Path = typer.Argument(..., help="要读取的 .eprj2 文件"),
    out: Path | None = typer.Option(None, "--out", help="导出目录（默认使用本地缓存）"),
) -> None:
    """从 .eprj2 中提取 .eprj3 工程目录。"""
    if source.suffix.lower() != ".eprj2":
        raise BoarddiffError(f"不是 .eprj2 文件：{source}")
    typer.echo(f"正在读取 .eprj2：{source}")
    target = extract_eprj2(source, out_root=out)
    sch_count = len(list((target / "sch").rglob("*.esch2"))) if (target / "sch").exists() else 0
    pcb_count = len(list((target / "pcb").glob("*.epcb2"))) if (target / "pcb").exists() else 0
    typer.echo(f"已从 .eprj2 提取 .eprj3：{target}")
    typer.echo(f"  原理图 {sch_count} 个，PCB {pcb_count} 个")
    typer.echo(f"  来源：{source}")
    _notice_candidate_index(target)
    typer.echo(f"下一步：boarddiff open \"{target}\"")
    typer.echo(f"对比：boarddiff diff \"{target}\" <另一个工程目录>")


@app.command()
@_cli_error_handler
def compare(
    ctx: typer.Context,
    old: int | None = typer.Option(None, "--old", help="旧工程编号（从 1 开始）"),
    new: int | None = typer.Option(None, "--new", help="新工程编号（从 1 开始）"),
    pick: bool = typer.Option(False, "--pick", help="交互选择要对比的工程"),
    format: str = typer.Option("terminal", "--format", help="输出格式: terminal | markdown | json"),
    output: Path | None = typer.Option(None, "--output", help="输出文件路径"),
    skip_validate: bool = typer.Option(False, "--skip-validate", help="跳过 lceda-pro 校验"),
    bom: bool = typer.Option(False, "--bom", help="追加 BOM 对比表"),
    lcsc: bool = typer.Option(False, "--lcsc", help="追加器件商城信息"),
    ai_summary: bool = typer.Option(False, "--ai-summary", help="追加 AI 变更摘要"),
    verbose: bool = typer.Option(False, "--verbose", help="展开全部变更条目"),
    no_color: bool = typer.Option(False, "--no-color", help="禁用颜色输出"),
) -> None:
    """用编号选择当前目录中的工程并对比。"""
    candidates = discover_projects(Path.cwd())
    if not candidates:
        raise BoarddiffError("当前目录未找到可对比的工程。")
    _print_candidates(candidates)
    if pick:
        old = typer.prompt("旧工程编号", type=int)
        new = typer.prompt("新工程编号", type=int)
    old_candidate = _pick_candidate(candidates, old, "旧工程")
    new_candidate = _pick_candidate(candidates, new, "新工程")
    old_path = _resolve_candidate(old_candidate)
    new_path = _resolve_candidate(new_candidate)
    ctx.invoke(
        diff,
        old=str(old_path),
        new=str(new_path),
        format=format,
        output=output,
        skip_validate=skip_validate,
        bom=bom,
        lcsc=lcsc,
        ai_summary=ai_summary,
        verbose=verbose,
        no_color=no_color,
    )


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
