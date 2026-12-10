import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field

from boarddiff.diff import DiffResult
from boarddiff.errors import BoarddiffError

SYSTEM_PROMPT = (
    "你是硬件设计评审助手。根据给定的工程变更摘要，用中文写一段简洁的变更说明（3-6 句），"
    "指出主要改动、可能的风险和需要人工确认的地方。不要编造摘要中没有的信息。"
)


@dataclass
class AiConfig:
    base_url: str
    model: str
    api_key: str = ""
    provider: str = "custom"
    api_key_env: str = ""
    stream: bool = False
    timeout: int = 60
    headers: dict[str, str] = field(default_factory=dict)


def config_from_env() -> AiConfig:
    base_url = os.environ.get("BOARDDIFF_AI_BASE_URL", "").strip()
    model = os.environ.get("BOARDDIFF_AI_MODEL", "").strip()
    api_key = os.environ.get("BOARDDIFF_AI_API_KEY", "").strip()
    if not base_url or not model:
        raise BoarddiffError(
            "未配置 AI 摘要：请设置 BOARDDIFF_AI_BASE_URL 与 BOARDDIFF_AI_MODEL"
            "（可选 BOARDDIFF_AI_API_KEY）"
        )
    return AiConfig(base_url=base_url, model=model, api_key=api_key)


def build_prompt(result: DiffResult) -> str:
    lines = [
        "请根据以下工程变更摘要，用中文写一段简洁的变更说明（3-6 句），指出主要改动和需要注意的风险：",
        "",
        f"文件变更：新增 {len(result.files_added)}，删除 {len(result.files_removed)}",
        "元件变更：新增 {0}，删除 {1}，修改 {2}".format(
            len(result.components.added),
            len(result.components.removed),
            len(result.components.modified),
        ),
    ]
    for component in result.components.added[:10]:
        lines.append(f"  新增 {component.designator} {component.device_name}".rstrip())
    for component in result.components.removed[:10]:
        lines.append(f"  删除 {component.designator} {component.device_name}".rstrip())
    for change in result.components.modified[:10]:
        fields = ", ".join(f"{key} {old}→{new}" for key, (old, new) in change.fields.items())
        lines.append(f"  修改 {change.designator}: {fields}")
    lines.append(f"网络变更：新增 {', '.join(result.nets.added) or '无'}；删除 {', '.join(result.nets.removed) or '无'}")
    for item in result.nets.modified[:10]:
        lines.append(f"  网络 {item['name']} 引脚增减")
    lines.append(
        "PCB 变更：走线 +{0}/-{1}，过孔 +{2}/-{3}".format(
            result.pcb.tracks_added,
            result.pcb.tracks_removed,
            result.pcb.vias_added,
            result.pcb.vias_removed,
        )
    )
    if result.parse_warnings:
        lines.append(f"解析警告：{len(result.parse_warnings)} 条")
    return "\n".join(lines)


def _post_json(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BoarddiffError(f"AI 摘要请求失败：{exc}") from exc
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise BoarddiffError("AI 摘要返回不是合法 JSON") from exc


def summarize(result: DiffResult, config: AiConfig, timeout: int = 60) -> str:
    url = config.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(result)},
        ],
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    data = _post_json(url, payload, headers, timeout)
    try:
        message = data["choices"][0]["message"]
        content = (message.get("content") or message.get("reasoning_content") or "").strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise BoarddiffError("AI 摘要返回结构异常") from exc
    if not content:
        raise BoarddiffError("AI 摘要返回内容为空")
    return content


REPL_SYSTEM_PROMPT = (
    "你是硬件设计评审助手。只根据用户提供的工程变更摘要和风险列表回答，"
    "不要编造摘要中没有的信息，不要执行命令或修改文件。"
    "以中文为主，常见技术术语可以中英结合。"
)


def _iter_sse(lines) -> Iterator[str]:
    for raw in lines:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        line = raw.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            payload = json.loads(data)
        except json.JSONDecodeError:
            continue
        try:
            delta = payload["choices"][0].get("delta", {})
        except (KeyError, IndexError, TypeError):
            continue
        if not isinstance(delta, dict):
            continue
        content = delta.get("content")
        if content:
            yield str(content)


def _headers(config: AiConfig) -> dict:
    headers = {"Content-Type": "application/json"}
    headers.update(config.headers)
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    return headers


def _stream_request(messages: list[dict], config: AiConfig) -> Iterator[str]:
    url = config.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": True,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(config),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            yield from _iter_sse(response)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BoarddiffError(f"流式请求失败：{exc}") from exc


def _complete_request(messages: list[dict], config: AiConfig) -> str:
    url = config.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 800,
        "stream": False,
    }
    data = _post_json(url, payload, _headers(config), config.timeout)
    try:
        message = data["choices"][0]["message"]
        content = (message.get("content") or message.get("reasoning_content") or "").strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise BoarddiffError("AI 返回结构异常") from exc
    if not content:
        raise BoarddiffError("AI 返回内容为空")
    return content


def chat_reply(
    question: str,
    context: str,
    config: AiConfig,
    history: list[dict] | None = None,
) -> Iterator[str]:
    messages = [{"role": "system", "content": REPL_SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-6:])
    messages.append(
        {
            "role": "user",
            "content": f"工程变更摘要：\n{context}\n\n问题：{question}",
        }
    )
    if config.stream:
        try:
            yield from _stream_request(messages, config)
            return
        except BoarddiffError:
            pass
    yield _complete_request(messages, config)


def test_connection(config: AiConfig, timeout: int | None = None) -> float:
    started = time.perf_counter()
    url = config.base_url.rstrip("/") + "/chat/completions"
    _post_json(
        url,
        {
            "model": config.model,
            "messages": [{"role": "user", "content": "ping"}],
            "temperature": 0,
            "max_tokens": 1,
            "stream": False,
        },
        _headers(config),
        timeout or config.timeout,
    )
    return time.perf_counter() - started
