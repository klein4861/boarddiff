from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from boarddiff.errors import BoarddiffError
from boarddiff.discovery import ProjectCandidate
from boarddiff.repl import (
    ParsedCommand,
    ReplState,
    _help_text,
    ask_ai,
    execute_check,
    execute_diff,
    execute_open,
    handle_model,
    parse_command,
    run_repl,
    show_domain,
)

BASE = Path(__file__).parent / "fixtures" / "basic"
CASE2 = Path(__file__).parent / "fixtures" / "basic_v2" / "case2"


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


def test_execute_diff_updates_state_and_renders_risk():
    state = ReplState()
    text = execute_diff(state, str(BASE), str(CASE2), skip_validate=True)
    assert state.result is not None
    assert state.findings
    assert "风险提示" in text
    assert "R3" in text


def test_execute_diff_accepts_project_indices(monkeypatch):
    candidates = [
        ProjectCandidate(1, "basic", BASE, "eprj3", True),
        ProjectCandidate(2, "case2", CASE2, "eprj3", True),
    ]
    monkeypatch.setattr(
        "boarddiff.repl.discover_projects",
        lambda _root: candidates,
    )
    state = ReplState()
    text = execute_diff(state, "1", "2", skip_validate=True)
    assert state.old == "1"
    assert state.new == "2"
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


def test_show_domain_all_expands_overflow():
    from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
    from boarddiff.model import Component

    added = [
        Component(designator=f"C{index}", device_name="电容", footprint="0805")
        for index in range(1, 11)
    ]
    state = ReplState(
        result=DiffResult(
            components=ComponentDiff(added=added),
            nets=NetDiff(),
            pcb=PcbDiff(),
        )
    )
    text = show_domain(state, "all")
    assert "C9" in text
    assert "另有" not in text


def test_run_repl_help_and_exit():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    lines = iter(["/help", "/exit"])
    code = run_repl(console=console, prompt_func=lambda _: next(lines))
    assert code == 0
    assert "常用命令" in output.getvalue()


def test_run_repl_handles_unclosed_quote():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    lines = iter(['/diff "unclosed', "/exit"])
    code = run_repl(console=console, prompt_func=lambda _: next(lines))
    assert code == 0
    assert "输入错误" in output.getvalue()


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


def test_model_set_timeout_rejects_non_integer():
    with pytest.raises(BoarddiffError, match="timeout 必须是整数秒数"):
        handle_model(ReplState(), ["set", "timeout", "abc"], Console())


def test_ask_ai_survives_unexpected_error(monkeypatch):
    from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
    from boarddiff.ai import AiConfig

    def _raise_value_error(*args, **kwargs):
        raise ValueError("boom")

    state = ReplState(
        result=DiffResult(ComponentDiff(), NetDiff(), PcbDiff()),
        ai=AiConfig(base_url="http://x/v1", model="m", stream=True),
    )
    monkeypatch.setattr("boarddiff.repl.chat_reply", _raise_value_error)
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=100)
    ask_ai(state, "风险？", console)
    assert "模型请求失败" in output.getvalue()


def test_help_lists_usage_conditions():
    text = _help_text()
    assert "使用条件" in text
    assert "boarddiff projects" in text
    assert "boarddiff extract" in text
    assert "boarddiff extract-eprj2" in text
    assert "扫描并列出当前目录工程" in text
    assert "从 .eprj2 提取 .eprj3" in text
    assert ".epro2" in text
    assert "--list" in text
    assert "--skip-validate" in text
    assert "lceda-pro" in text
    assert "必须先执行过 /diff" in text
    assert "api_key" in text


def test_help_orders_epro2_workflow():
    text = _help_text()
    positions = [
        text.index("boarddiff projects"),
        text.index("extract <编号> --list"),
        text.index("--uuid <uuid>"),
        text.index("extract <编号> --full"),
        text.index("boarddiff compare --pick"),
        text.index("boarddiff open <编号>"),
    ]
    assert positions == sorted(positions)


def test_execute_open_uses_selected_candidate(monkeypatch, tmp_path):
    project = tmp_path / "pcbA"
    project.mkdir()
    (project / "pcbA.eprj3").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "boarddiff.repl.discover_projects",
        lambda _root: [
            type(
                "Candidate",
                (),
                {
                    "index": 1,
                    "path": project,
                },
            )()
        ],
    )
    seen = {}

    def fake_open(path, *, headless=False):
        seen["path"] = Path(path)
        return {
            "sessionId": "s1",
            "path": str(project / "pcbA.eprj3"),
            "headless": headless,
        }

    monkeypatch.setattr("boarddiff.repl.open_project", fake_open)
    text = execute_open("1")

    assert seen["path"] == project
    assert "已在嘉立创EDA 打开" in text


def test_welcome_lists_scan_results_and_commands():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=120)
    lines = iter(["/exit"])
    code = run_repl(console=console, prompt_func=lambda _: next(lines))
    text = output.getvalue()
    assert code == 0
    assert "当前目录发现" in text
    assert "当前模式：REPL" in text
    assert "boarddiff projects" in text
    assert "boarddiff extract" in text
    assert "boarddiff extract-eprj2" in text
    assert "extract <编号> --list" in text
    assert "推荐流程" in text
    assert "作用 / 使用条件" in text
    assert "扫描并列出当前目录工程" in text
    assert "/diff <旧工程> <新工程>" in text
    assert "对比两个 .eprj3 工程" in text
    assert "REPL 里请用 / 开头" in text


def test_repl_explains_cli_command_typo():
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=120)
    lines = iter(["boarddiff extract <1>", "/exit"])
    code = run_repl(console=console, prompt_func=lambda _: next(lines))
    text = output.getvalue()
    assert code == 0
    assert "系统终端命令" in text
    assert "boarddiff extract 1" in text
