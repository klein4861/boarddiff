import json

from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.report import render_json, render_markdown, render_terminal

RESULT = DiffResult(
    components=ComponentDiff(added=[], removed=[], modified=[]),
    nets=NetDiff(added=["GND"], removed=[]),
    pcb=PcbDiff(tracks_added=0, tracks_removed=1),
    files_added=[], files_removed=[],
)


def test_render_json_roundtrip():
    data = json.loads(render_json(RESULT))
    assert data["nets"]["added"] == ["GND"]


def test_render_markdown_contains_net_section():
    md = render_markdown(RESULT)
    assert "## 网络变更" in md and "GND" in md


def test_render_terminal_contains_mm():
    text = render_terminal(RESULT)
    assert "走线" in text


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


def test_empty_component_tables_render_none_not_blank_row():
    from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
    from boarddiff.report import render_markdown

    result = DiffResult(components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff())
    text = render_markdown(result, findings=[])
    assert "|  |  |  |  |  |  |" not in text
    assert "### 新增元件\n- 无" in text
