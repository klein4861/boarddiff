import json

import pytest

from boarddiff.ai import AiConfig, build_prompt, config_from_env, summarize
from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.errors import BoarddiffError

RESULT = DiffResult(
    components=ComponentDiff(added=[], removed=[], modified=[]),
    nets=NetDiff(added=["GND"], removed=["VCC"]),
    pcb=PcbDiff(tracks_added=1, tracks_removed=0),
    files_added=["pcb/PCB.epcb2"],
    files_removed=[],
)


def test_config_from_env_reads_values(monkeypatch):
    monkeypatch.setenv("BOARDDIFF_AI_BASE_URL", "http://127.0.0.1:15721/v1")
    monkeypatch.setenv("BOARDDIFF_AI_MODEL", "deepseek-v4-flash")
    monkeypatch.setenv("BOARDDIFF_AI_API_KEY", "local")
    config = config_from_env()
    assert config.base_url == "http://127.0.0.1:15721/v1"
    assert config.model == "deepseek-v4-flash"
    assert config.api_key == "local"


def test_config_from_env_missing_raises(monkeypatch):
    monkeypatch.delenv("BOARDDIFF_AI_BASE_URL", raising=False)
    monkeypatch.delenv("BOARDDIFF_AI_MODEL", raising=False)
    with pytest.raises(BoarddiffError, match="BOARDDIFF_AI_BASE_URL"):
        config_from_env()


def test_build_prompt_lists_diff_domains():
    prompt = build_prompt(RESULT)
    assert "元件" in prompt
    assert "网络" in prompt
    assert "GND" in prompt
    assert "VCC" in prompt
    assert "PCB" in prompt


def test_summarize_returns_content(monkeypatch):
    def fake_post(url, payload, headers, timeout):
        assert url == "http://127.0.0.1:15721/v1/chat/completions"
        assert payload["model"] == "deepseek-v4-flash"
        return {"choices": [{"message": {"content": "本次改版删除了 VCC 网络并新增 GND。"}}]}

    monkeypatch.setattr("boarddiff.ai._post_json", fake_post)
    config = AiConfig(base_url="http://127.0.0.1:15721/v1", model="deepseek-v4-flash", api_key="local")
    text = summarize(RESULT, config)
    assert "VCC" in text


def test_summarize_empty_content_raises(monkeypatch):
    monkeypatch.setattr("boarddiff.ai._post_json", lambda *a, **k: {"choices": [{"message": {"content": ""}}]})
    config = AiConfig(base_url="http://127.0.0.1:15721/v1", model="m", api_key="")
    with pytest.raises(BoarddiffError, match="空"):
        summarize(RESULT, config)


def test_markdown_report_contains_ai_section():
    from boarddiff.report import render_markdown

    text = render_markdown(RESULT, findings=[], ai_summary="删除了 VCC 网络。")
    assert "AI 变更摘要" in text
    assert "删除了 VCC 网络。" in text

def test_build_prompt_lists_removed_designators():
    from boarddiff.model import Component

    result = DiffResult(
        components=ComponentDiff(added=[], removed=[Component(designator="C1", device_name="10uF")], modified=[]),
        nets=NetDiff(),
        pcb=PcbDiff(),
    )
    prompt = build_prompt(result)
    assert "C1" in prompt
