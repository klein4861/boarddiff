import pytest

import boarddiff.ai as ai
from boarddiff.ai import AiConfig, _iter_sse, chat_reply
from boarddiff.errors import BoarddiffError


def test_iter_sse_parses_content_deltas():
    lines = [
        'data: {"choices":[{"delta":{"content":"风险"}}]}\n'.encode("utf-8"),
        'data: {"choices":[{"delta":{"content":"较高"}}]}\n'.encode("utf-8"),
        b"data: [DONE]\n",
    ]
    assert list(_iter_sse(lines)) == ["风险", "较高"]


def test_chat_reply_non_stream(monkeypatch):
    monkeypatch.setattr("boarddiff.ai._post_json", lambda *a, **k: {
        "choices": [{"message": {"content": "这次改板风险较高。"}}]
    })
    config = AiConfig(base_url="http://x/v1", model="m", stream=False)
    assert list(chat_reply("风险？", "摘要", config)) == ["这次改板风险较高。"]


def test_chat_reply_falls_back_when_stream_fails(monkeypatch):
    def broken(*args, **kwargs):
        raise BoarddiffError("stream failed")
        yield ""

    monkeypatch.setattr("boarddiff.ai._stream_request", broken)
    monkeypatch.setattr("boarddiff.ai._complete_request", lambda *a, **k: "回退回答")
    config = AiConfig(base_url="http://x/v1", model="m", stream=True)
    assert list(chat_reply("问题", "摘要", config)) == ["回退回答"]


def test_test_connection_returns_elapsed(monkeypatch):
    monkeypatch.setattr("boarddiff.ai._post_json", lambda *a, **k: {
        "choices": [{"message": {"content": "pong"}}]
    })
    config = AiConfig(base_url="http://x/v1", model="m")
    assert ai.test_connection(config) >= 0


def test_repl_prompt_requires_chinese():
    from boarddiff.ai import REPL_SYSTEM_PROMPT

    assert "中文" in REPL_SYSTEM_PROMPT
    assert "不要编造" in REPL_SYSTEM_PROMPT

def test_iter_sse_skips_null_delta():
    lines = [
        b'data: {"choices":[{"delta":null}]}\n',
        b"data: [DONE]\n",
    ]
    assert list(_iter_sse(lines)) == []

