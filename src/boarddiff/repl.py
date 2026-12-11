import os
import shlex
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from rich import box
from rich.console import Console
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from boarddiff.ai import AiConfig, build_prompt, chat_reply, test_connection
from boarddiff.bom import build_bom, diff_bom
from boarddiff.check import CheckFinding, changed_designators, run_checks, run_editor_check
from boarddiff.config import PRESETS, load_ai_settings, mask_key
from boarddiff.discovery import candidate_location, discover_projects
from boarddiff.diff import DiffResult, diff_projects
from boarddiff.eprj2 import extract_eprj2
from boarddiff.errors import BoarddiffError
from boarddiff.gitref import resolve_ref
from boarddiff.lceda import open_hint, open_project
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
    "open",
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
    "--headless",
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


def _resolve_ref_arg(value: str) -> str:
    """Allow /diff and /check to accept a projects index or a path."""
    if not value.strip().isdigit():
        return value
    index = int(value)
    candidates = discover_projects(Path.cwd())
    candidate = next((item for item in candidates if item.index == index), None)
    if candidate is None:
        raise BoarddiffError(
            f"工程编号无效：{index}（可用范围 1-{len(candidates)}）"
        )
    if candidate.format == "eprj3":
        return str(candidate.path)
    if candidate.format == "eprj2":
        return str(extract_eprj2(candidate.path))
    raise BoarddiffError(
        f"{candidate.format} 不能直接 /diff；"
        "请先运行 boarddiff extract <编号> --full 或 --uuid。"
    )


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
    old_path = resolve_ref(_resolve_ref_arg(old))
    new_path = resolve_ref(_resolve_ref_arg(new))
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
    old_path = resolve_ref(_resolve_ref_arg(old))
    new_path = resolve_ref(_resolve_ref_arg(new))
    old_project = load_project(old_path)
    new_project = load_project(new_path)
    result = diff_projects(old_project, new_project)
    findings = run_checks(new_project, changed_designators(result))
    if with_editor:
        findings.append(run_editor_check(new_path))
    state.check_findings = findings
    return render_check(findings, color=True)


def execute_open(value: str, *, headless: bool = False) -> str:
    candidates = discover_projects(Path.cwd())
    if value.isdigit():
        index = int(value)
        candidate = next(
            (item for item in candidates if item.index == index),
            None,
        )
        if candidate is None:
            raise BoarddiffError(
                f"工程编号无效：{index}（可用范围 1-{len(candidates)}）"
            )
        target = candidate.path
    else:
        target = Path(value)
    return open_hint(open_project(target, headless=headless))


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
        "使用流程（按顺序执行）\n\n"
        "① 扫描工程\n"
        "  boarddiff projects\n"
        "  条件：在包含工程文件的目录运行。\n\n"
        "② 读取 / 提取工程\n"
        "  boarddiff extract <编号>\n"
        "    .eprj3：显示工程目录；.eprj2：自动转 .eprj3。\n"
        "  boarddiff extract <编号> --list\n"
        "    .epro2 专用：先列出 PCB、uuid、走线数和状态。\n"
        "  boarddiff extract <编号> --uuid <uuid> --name <名称> --out tmp_compare\n"
        "    .epro2 专用：提取指定 PCB，生成可打开的 .eprj3。\n"
        "  boarddiff extract <编号> --full\n"
        "    .epro2 专用：提取整工程（原理图 + PCB + 面板）。\n"
        "  boarddiff extract-eprj2 <文件>\n"
        "    从 .eprj2 提取 .eprj3；适合已知文件路径时直接使用。\n\n"
        "③ 选择并对比\n"
        "  boarddiff compare --pick\n"
        "    交互选择两个工程并对比。\n"
        "  boarddiff compare --old <编号> --new <编号>\n"
        "    已知编号时直接对比。\n\n"
        "④ 回到嘉立创EDA\n"
        "  boarddiff open <编号>\n"
        "    用嘉立创EDA 打开工程，继续编辑；保存后磁盘文件自动更新。\n"
        "  boarddiff open --path <工程文件或目录> [--headless]\n"
        "    直接指定路径；--headless 表示后台打开。\n\n"
        "⑤ 可选：AI 问答\n"
        "  先 /diff，再 /model 配置模型，最后 /ai <问题>。\n\n"
        "命令与使用条件\n\n"
        "CLI 工程选择（在系统终端执行）：\n"
        "  boarddiff projects                  扫描并列出当前目录工程\n"
        "  boarddiff extract <编号>            读取工程（.eprj2 自动转 .eprj3）\n"
        "  boarddiff extract <编号> --list     查看 .epro2 中的 PCB 和 uuid\n"
        "  boarddiff extract-eprj2 <文件>      从 .eprj2 提取 .eprj3\n"
        "  boarddiff compare --pick            交互选择两个工程并对比\n"
        "  boarddiff compare --old <编号> --new <编号>  直接按编号对比\n"
        "  boarddiff open <编号>               在嘉立创EDA 中打开工程\n"
        "  boarddiff open --path <路径>        按路径打开，支持 .eprj3/.eprj2/.epro2\n\n"
        "/diff <旧|编号> <新|编号> [--bom] [--lcsc] [--skip-validate]\n"
        "  用途：对比两个 .eprj3 工程。\n"
        "  条件：旧/新可以是工程目录、projects 编号，或 git 引用。\n"
        "        .epro2 先运行 extract <编号> --full（整工程），\n"
        "        或 extract <编号> --uuid（单块 PCB）。\n"
        "        未安装 lceda-pro / easyeda-pro 时加 --skip-validate。\n"
        "  示例：/diff 2 3 或 /diff tmp_compare/pcbA tmp_compare/pcbB\n\n"
        "/check <旧|编号> <新|编号> [--with-editor]\n"
        "  用途：对变更范围执行 C1-C4 回归检查。\n"
        "  条件：工程目录、projects 编号或 git 引用；"
        "--with-editor 需要 lceda-pro。\n"
        "  示例：/check tmp_compare/pcbA tmp_compare/pcbB\n\n"
        "/open <编号|路径> [--headless]\n"
        "  用途：在嘉立创EDA 中打开当前工程，继续编辑并双向同步。\n"
        "  条件：已安装嘉立创EDA专业版；编号来自 boarddiff projects。\n"
        "  示例：/open 4 或 /open tmp_compare/pcbB\n\n"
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


def _flow_rows() -> list[tuple[str, str, str]]:
    return [
        ("①", "boarddiff projects", "扫描并列出当前目录工程；所有流程的起点。"),
        (
            "②",
            "boarddiff extract <编号> --list",
            "仅 .epro2：列出 PCB、uuid、走线数和状态。",
        ),
        (
            "②",
            "boarddiff extract <编号> --uuid <uuid>",
            "仅 .epro2：提取指定 PCB；--name/--out 可省略。",
        ),
        (
            "②",
            "boarddiff extract <编号> --full",
            "仅 .epro2：整工程提取（原理图 + PCB + 面板）。",
        ),
        (
            "②",
            "boarddiff extract <编号>",
            "读取 .eprj3；.eprj2 会自动转换为 .eprj3。",
        ),
        (
            "②",
            "boarddiff extract-eprj2 <文件>",
            "已知 .eprj2 路径时直接转换。",
        ),
        (
            "③",
            "boarddiff compare --pick",
            "交互选择两个工程并对比；需先完成提取。",
        ),
        (
            "③",
            "boarddiff compare --old <编号> --new <编号>",
            "已知编号时直接对比。",
        ),
        (
            "④",
            "boarddiff open <编号>",
            "在嘉立创EDA 打开；保存后 .eprj3 自动同步。",
        ),
        (
            "④",
            "boarddiff open --path <路径>",
            "按路径打开；支持 .eprj3/.eprj2/.epro2。",
        ),
    ]


def _repl_rows() -> list[tuple[str, str]]:
    return [
        (
            "/diff <旧工程> <新工程>",
            "对比两个 .eprj3 工程；支持编号/路径；"
            "可选 --bom、--lcsc、--skip-validate。",
        ),
        (
            "/open <编号|路径>",
            "在嘉立创EDA 打开并双向编辑；可选 --headless。",
        ),
        (
            "/check <旧> <新>",
            "回归检查；支持编号/路径；可选 --with-editor，需要 lceda-pro。",
        ),
        (
            "/show <领域>",
            "查看上次结果；领域=files/components/nets/pcb/"
            "risks/warnings/all，需先 /diff。",
        ),
        (
            "/ai <问题>",
            "基于上次结果提问；需先 /diff 并配置模型。",
        ),
        (
            "/model [use <预设> | set <键> <值> | test]",
            "查看或切换模型；set 不接受 api_key。",
        ),
        ("/status", "查看目录、工程、模型状态；无前置条件。"),
        ("/help", "显示本帮助；无前置条件。"),
        ("/clear", "清屏并保留会话结果；无前置条件。"),
        ("/exit", "退出 REPL；无前置条件。"),
    ]


def _command_table(
    rows: list[tuple[str, ...]],
    headers: tuple[str, ...],
    *,
    boxed: bool = True,
) -> Table:
    table = Table(
        box=box.ROUNDED if boxed else box.SIMPLE_HEAD,
        show_header=True,
        header_style="bold",
        padding=(0, 1),
        expand=False,
    )
    for index, header in enumerate(headers):
        table.add_column(
            header,
            justify="center" if index == 0 else "left",
            overflow="fold",
        )
    for row in rows:
        table.add_row(*[Text(cell) for cell in row])
    return table


def _print_help(console: Console) -> None:
    console.print(Text("常用命令（Commands）与使用条件", style="bold"))
    console.print(Text("使用流程：按 ① → ② → ③ → ④ 的顺序执行。"))
    console.print(
        _command_table(_flow_rows(), ("步骤", "命令", "作用 / 使用条件"))
    )
    console.print()
    console.print(Text("REPL 命令", style="bold"))
    console.print(_command_table(_repl_rows(), ("命令", "作用 / 使用条件")))
    console.print()
    console.print("自由文本：等同 /ai，需要先执行 /diff 且已配置模型。")


def _print_welcome(console: Console, state: ReplState) -> None:
    console.print("[bold #D97757]✻ boarddiff[/bold #D97757]")
    console.print("  嘉立创 EDA 工程变更审查工具")
    console.print("  当前模式：REPL（/help 查看命令，/exit 返回系统终端）")
    console.print(f"  当前目录：{Path.cwd()}", markup=False)
    if state.ai is None:
        console.print("  AI（人工智能）问答：未配置（核心功能可用） · 输入 /model 配置")
    else:
        console.print(f"  AI（人工智能）问答：{state.ai_source}")
    candidates = discover_projects(Path.cwd())
    if candidates:
        console.print(Text(f"  当前目录发现 {len(candidates)} 个工程：", style="bold"))
        table = Table.grid(padding=(0, 1))
        table.add_column(justify="right", no_wrap=True)
        table.add_column(no_wrap=True)
        table.add_column(no_wrap=True)
        table.add_column(no_wrap=True)
        table.add_column(overflow="fold")
        table.add_row(
            Text("编号", style="bold"),
            Text("工程", style="bold"),
            Text("格式", style="bold"),
            Text("状态", style="bold"),
            Text("来源 / 位置", style="bold"),
        )
        for item in candidates[:8]:
            if item.format == "eprj2":
                status = "可对比（自动转）"
            elif item.supported:
                status = "可对比"
            else:
                status = "需先提取 PCB"
            location = candidate_location(item)
            origin = f"{item.source}\n{location}" if item.source else location
            table.add_row(
                Text(str(item.index)),
                Text(item.label),
                Text(item.format),
                Text(status),
                Text(origin),
            )
        console.print(Padding(table, (0, 0, 0, 2)))
        if len(candidates) > 8:
            console.print(
                f"    ……另有 {len(candidates) - 8} 个，运行 boarddiff projects 查看"
            )
    else:
        console.print("  当前目录未发现 .eprj3 / .eprj2 / .epro2 工程")

    console.print(Text("  推荐流程（按 ① → ② → ③ → ④ 执行）：", style="bold"))
    console.print(
        Padding(
            _command_table(
                _flow_rows(),
                ("步骤", "命令（在系统终端运行）", "作用 / 使用条件"),
            ),
            (0, 0, 0, 2),
        )
    )

    console.print(Text("  REPL 常用命令：", style="bold"))
    console.print(
        Padding(
            _command_table(
                _repl_rows()[:4],
                ("命令", "作用 / 使用条件"),
            ),
            (0, 0, 0, 2),
        )
    )

    console.print(Text("  提示：", style="bold"))
    console.print("    • REPL 里请用 / 开头的命令；boarddiff xxx 请先 /exit 到系统终端执行")
    console.print(
        "    • .epro2 顺序：projects → extract --list → extract --full/--uuid → compare"
    )
    console.print("    • 导出后可 /open 用嘉立创EDA 检查；保存会同步回磁盘")
    console.print("    • 未安装 lceda-pro 时，对比加 --skip-validate")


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
            return session.prompt("REPL ❯ ")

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

        stripped = line.strip()
        if stripped == "boarddiff" or stripped.startswith("boarddiff "):
            console.print("[yellow]⚠ 这是系统终端命令，不是 REPL 命令。[/yellow]")
            console.print("  请先 /exit，然后在 PowerShell 中执行：")
            console.print(f"  {stripped}", markup=False)
            console.print("  提示：<编号> 是占位符，实际输入如 boarddiff extract 1。", markup=False)
            continue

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
                _print_help(console)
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
            elif command.name == "open":
                if len(command.args) < 1:
                    raise BoarddiffError("用法：/open <编号|路径> [--headless]")
                console.print(
                    execute_open(
                        command.args[0],
                        headless="--headless" in command.options,
                    ),
                    markup=False,
                )
            elif command.name == "show":
                domain = command.args[0] if command.args else "overview"
                console.print(show_domain(state, domain), markup=False)
            elif command.name == "status":
                console.print("当前模式：REPL")
                console.print(f"当前工程：{state.old or '未设置'} → {state.new or '未设置'}")
                console.print(f"上次结果：{'有' if state.result else '无'}")
                console.print(f"AI 配置：{state.ai_source}")
                console.print(
                    "嘉立创互通：/open <编号|路径> 可直接打开并双向保存"
                )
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
