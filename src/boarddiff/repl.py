import os
import shlex
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console

from boarddiff.ai import AiConfig, build_prompt, chat_reply, test_connection
from boarddiff.bom import build_bom, diff_bom
from boarddiff.check import CheckFinding, changed_designators, run_checks, run_editor_check
from boarddiff.config import PRESETS, load_ai_settings, mask_key
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lcsc import PartInfo, collect_parts
from boarddiff.project import load_project
from boarddiff.risk import RiskFinding, analyze
from boarddiff.ui.renderer import (
    ReportView,
    render_check,
    render_domain,
    render_summary,
)
from boarddiff.validate import validate_project

LCSC_CACHE_DIR = Path.home() / ".boarddiff" / "lcsc-cache"

KNOWN_COMMANDS = {
    "diff",
    "check",
    "show",
    "ai",
    "model",
    "status",
    "help",
    "clear",
    "exit",
    "quit",
}
KNOWN_OPTIONS = {
    "--bom",
    "--lcsc",
    "--skip-validate",
    "--with-editor",
    "--verbose",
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


def _display_ref(ref: str) -> str:
    path = Path(ref)
    return path.name if path.exists() else ref


def _view(
    state: ReplState,
    elapsed: float | None = None,
    validate_status: str = "",
) -> ReportView:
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
    view = _view(state)
    view.verbose = domain in {"all", "report"}
    return render_domain(view, domain or "overview", color=True)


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
            try:
                state.ai.timeout = int(value)
            except ValueError:
                raise BoarddiffError("timeout 必须是整数秒数") from None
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
    except Exception as exc:
        console.print(f"[yellow]⚠ 模型请求失败，已保留会话：{exc}[/yellow]")


def _help_text() -> str:
    return (
        "常用命令（Commands）与使用条件\n\n"
        "/diff <旧> <新> [--bom] [--lcsc] [--skip-validate]\n"
        "  用途：对比两个 .eprj3 工程。\n"
        "  条件：旧/新必须是包含 .eprj3 的目录，或 git 引用（如 HEAD~1）。\n"
        "        .epro2 不能直接传；先运行 scripts/epro2_pcb_extract.py ... --list\n"
        "        查看 PCB，再按提示提取。未安装 lceda-pro 时加 --skip-validate。\n"
        "  示例：/diff tmp_compare/pcbA tmp_compare/pcbB --skip-validate\n\n"
        "/check <旧> <新> [--with-editor]\n"
        "  用途：对变更范围执行 C1-C4 回归检查。\n"
        "  条件：两个工程目录或 git 引用；--with-editor 需要 lceda-pro。\n"
        "  示例：/check tmp_compare/pcbA tmp_compare/pcbB\n\n"
        "/show [files|components|nets|pcb|risks|warnings|all]\n"
        "  用途：查看上一次 /diff 的结果；all 展开全部条目。\n"
        "  条件：必须先执行过 /diff。\n"
        "  示例：/show risks 或 /show all\n\n"
        "/ai <问题>\n"
        "  用途：基于上一次 /diff 的摘要提问。\n"
        "  条件：必须先执行过 /diff，并已配置模型。\n"
        "  示例：/ai 这次改板最大的风险是什么？\n\n"
        "/model [use <预设> | set <键> <值> | test]\n"
        "  用途：查看或切换当前会话模型。\n"
        "  条件：use 需要预设名；set 不接受 api_key；test 需要已配置模型。\n"
        "  示例：/model use ollama 或 /model set stream false\n\n"
        "/status   查看当前目录、工程和模型状态；无前置条件。\n"
        "/help     显示本帮助；无前置条件。\n"
        "/clear    清屏并保留会话结果；无前置条件。\n"
        "/exit     退出；无前置条件。\n\n"
        "自由文本：等同 /ai，需要先执行 /diff 且已配置模型。"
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

        try:
            command = parse_command(line)
        except ValueError as exc:
            console.print(f"[red]✗ 输入错误：{exc}[/red]")
            continue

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
                    raise BoarddiffError(
                        "用法：/diff <旧工程> <新工程> [--bom] [--lcsc] [--skip-validate]"
                    )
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
            elif command.name == "model":
                handle_model(state, command.args, console)
            elif command.name == "ai":
                ask_ai(state, " ".join(command.args), console)
            elif command.name == "ask":
                ask_ai(state, " ".join(command.args), console)
            elif command.name == "unknown":
                console.print(f"未知命令：{command.args[0]}。输入 /help 查看命令。")
            else:
                console.print("该命令尚未启用。输入 /help 查看可用命令。")
        except BoarddiffError as exc:
            console.print(f"[red]✗[/red] {exc}")
        except Exception as exc:
            console.print(f"[red]✗ 未预期错误：{exc}[/red]")
