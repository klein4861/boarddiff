import json
import os
from dataclasses import dataclass
from pathlib import Path

from boarddiff.ai import AiConfig


@dataclass(frozen=True)
class ProviderPreset:
    key: str
    label: str
    base_url: str
    default_model: str
    key_env: str = ""
    requires_key: bool = True


PRESETS: dict[str, ProviderPreset] = {
    "deepseek": ProviderPreset(
        "deepseek", "DeepSeek（深度求索）",
        "https://api.deepseek.com/v1", "deepseek-chat", "DEEPSEEK_API_KEY",
    ),
    "openai": ProviderPreset(
        "openai", "OpenAI",
        "https://api.openai.com/v1", "gpt-4o-mini", "OPENAI_API_KEY",
    ),
    "qwen": ProviderPreset(
        "qwen", "通义千问（DashScope 兼容模式）",
        "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", "DASHSCOPE_API_KEY",
    ),
    "kimi": ProviderPreset(
        "kimi", "Kimi（月之暗面）",
        "https://api.moonshot.cn/v1", "moonshot-v1-8k", "MOONSHOT_API_KEY",
    ),
    "glm": ProviderPreset(
        "glm", "智谱 GLM",
        "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash", "ZHIPU_API_KEY",
    ),
    "ollama": ProviderPreset(
        "ollama", "Ollama（本地）",
        "http://localhost:11434/v1", "qwen2.5:7b", "", False,
    ),
    "lmstudio": ProviderPreset(
        "lmstudio", "LM Studio（本地）",
        "http://localhost:1234/v1", "local-model", "", False,
    ),
    "custom": ProviderPreset(
        "custom", "自定义（OpenAI 兼容）",
        "", "", "", False,
    ),
}


def user_config_path() -> Path:
    return Path.home() / ".boarddiff" / "config.json"


def project_config_path(start: Path | None = None) -> Path:
    return (start or Path.cwd()) / ".boarddiff.json"


def mask_key(key: str) -> str:
    if not key:
        return "未设置"
    if len(key) <= 8:
        return "****"
    return f"{key[:3]}****{key[-4:]}"


_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


def _as_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in _TRUE_VALUES:
            return True
        if normalized in _FALSE_VALUES:
            return False
    return default


def _as_int(value, default: int = 60) -> int:
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _as_headers(value) -> dict:
    return dict(value) if isinstance(value, dict) else {}


def _read_ai(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    value = payload.get("ai") if isinstance(payload, dict) else None
    return value if isinstance(value, dict) else {}


def _from_mapping(data: dict, environ: dict) -> AiConfig | None:
    base_url = str(data.get("base_url", "")).strip()
    model = str(data.get("model", "")).strip()
    if not base_url or not model:
        return None
    api_key = str(data.get("api_key", "")).strip()
    api_key_env = str(data.get("api_key_env", "")).strip()
    if not api_key and api_key_env:
        api_key = str(environ.get(api_key_env, "")).strip()
    return AiConfig(
        base_url=base_url,
        model=model,
        api_key=api_key,
        provider=str(data.get("provider", "custom")).strip() or "custom",
        api_key_env=api_key_env,
        stream=_as_bool(data.get("stream"), default=False),
        timeout=_as_int(data.get("timeout"), default=60),
        headers=_as_headers(data.get("headers")),
    )


def load_ai_settings(
    project_dir: Path | None = None,
    environ: dict | None = None,
) -> AiConfig | None:
    env = dict(os.environ if environ is None else environ)
    data: dict = {}
    data.update(_read_ai(user_config_path()))
    data.update(_read_ai(project_config_path(project_dir)))

    if env.get("BOARDDIFF_AI_PROVIDER"):
        data["provider"] = env["BOARDDIFF_AI_PROVIDER"]
    if env.get("BOARDDIFF_AI_BASE_URL"):
        data["base_url"] = env["BOARDDIFF_AI_BASE_URL"]
    if env.get("BOARDDIFF_AI_MODEL"):
        data["model"] = env["BOARDDIFF_AI_MODEL"]
    if env.get("BOARDDIFF_AI_API_KEY"):
        data["api_key"] = env["BOARDDIFF_AI_API_KEY"]
    if env.get("BOARDDIFF_AI_STREAM"):
        data["stream"] = _as_bool(env.get("BOARDDIFF_AI_STREAM"), default=False)
    if env.get("BOARDDIFF_AI_TIMEOUT"):
        data["timeout"] = env["BOARDDIFF_AI_TIMEOUT"]

    return _from_mapping(data, env)


def save_ai_settings(config: AiConfig, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else user_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "provider": config.provider,
        "base_url": config.base_url,
        "model": config.model,
        "stream": config.stream,
        "timeout": config.timeout,
    }
    if config.headers:
        payload["headers"] = config.headers
    if target.resolve() == user_config_path().resolve():
        if config.api_key:
            payload["api_key"] = config.api_key
        if config.api_key_env:
            payload["api_key_env"] = config.api_key_env
    else:
        if config.api_key_env:
            payload["api_key_env"] = config.api_key_env
    target.write_text(
        json.dumps({"ai": payload}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target
