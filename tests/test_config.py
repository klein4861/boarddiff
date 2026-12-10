import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from boarddiff.ai import AiConfig
from boarddiff.cli import app
from boarddiff.config import (
    PRESETS,
    load_ai_settings,
    mask_key,
    project_config_path,
    save_ai_settings,
    user_config_path,
)

runner = CliRunner()


def test_mask_key_never_returns_full_secret():
    assert mask_key("") == "未设置"
    assert mask_key("short") == "****"
    masked = mask_key("sk-1234567890")
    assert masked.startswith("sk-")
    assert masked.endswith("7890")
    assert "123456" not in masked


def test_presets_include_local_providers():
    assert PRESETS["deepseek"].requires_key is True
    assert PRESETS["ollama"].requires_key is False
    assert PRESETS["ollama"].base_url == "http://localhost:11434/v1"


def test_config_precedence_user_project_env(tmp_path, monkeypatch):
    user = tmp_path / "home" / ".boarddiff" / "config.json"
    project = tmp_path / "proj" / ".boarddiff.json"
    user.parent.mkdir(parents=True)
    project.parent.mkdir(parents=True)
    user.write_text(
        json.dumps({"ai": {"base_url": "http://user/v1", "model": "user-model"}}),
        encoding="utf-8",
    )
    project.write_text(
        json.dumps({"ai": {"base_url": "http://project/v1"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOARDDIFF_AI_MODEL", "env-model")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: user)

    config = load_ai_settings(project_dir=project.parent)
    assert config is not None
    assert config.base_url == "http://project/v1"
    assert config.model == "env-model"


def test_api_key_env_is_resolved(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({
            "ai": {
                "base_url": "http://local/v1",
                "model": "m",
                "api_key_env": "MY_KEY",
            }
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("MY_KEY", "secret-value")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)
    config = load_ai_settings(
        project_dir=tmp_path / "empty",
        environ={"MY_KEY": "secret-value"},
    )
    assert config is not None
    assert config.api_key == "secret-value"


def test_project_config_never_writes_api_key(tmp_path):
    path = tmp_path / ".boarddiff.json"
    save_ai_settings(
        AiConfig(
            base_url="http://local/v1",
            model="m",
            api_key="secret",
            provider="custom",
        ),
        path=path,
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert "api_key" not in payload["ai"]


def test_corrupt_config_is_ignored(tmp_path, monkeypatch):
    bad = tmp_path / "config.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: bad)
    assert load_ai_settings(project_dir=tmp_path / "empty") is None


def test_non_utf8_config_is_ignored(tmp_path, monkeypatch):
    bad = tmp_path / "config.json"
    bad.write_bytes(b'{"ai": {"base_url": "http://local/v1", "model": "\xff\xfe"}}')
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: bad)
    assert load_ai_settings(project_dir=tmp_path / "empty") is None


def test_config_paths_are_stable():
    assert user_config_path().name == "config.json"
    assert project_config_path().name == ".boarddiff.json"


@pytest.mark.parametrize(
    ("stream_value", "expected"),
    [
        ("false", False),
        (False, False),
        ("true", True),
    ],
)
def test_stream_coercion(tmp_path, monkeypatch, stream_value, expected):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({
            "ai": {
                "base_url": "http://local/v1",
                "model": "m",
                "stream": stream_value,
            }
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)

    config = load_ai_settings(project_dir=tmp_path / "empty")
    assert config is not None
    assert config.stream is expected


def test_invalid_timeout_falls_back(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({
            "ai": {
                "base_url": "http://local/v1",
                "model": "m",
                "timeout": "abc",
            }
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)

    config = load_ai_settings(project_dir=tmp_path / "empty")
    assert config is not None
    assert config.timeout == 60


def test_timeout_overflow_falls_back(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        '{"ai": {"base_url": "http://local/v1", "model": "m", "timeout": 1e999}}',
        encoding="utf-8",
    )
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)

    config = load_ai_settings(project_dir=tmp_path / "empty")
    assert config is not None
    assert config.timeout == 60


def test_non_dict_headers_fall_back(tmp_path, monkeypatch):
    config_file = tmp_path / "config.json"
    config_file.write_text(
        json.dumps({
            "ai": {
                "base_url": "http://local/v1",
                "model": "m",
                "headers": "bad",
            }
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr("boarddiff.config.user_config_path", lambda: config_file)

    config = load_ai_settings(project_dir=tmp_path / "empty")
    assert config is not None
    assert config.headers == {}


def test_config_path_command():
    result = runner.invoke(app, ["config", "path"])
    assert result.exit_code == 0
    assert "config.json" in result.stdout
    assert ".boarddiff.json" in result.stdout


def test_config_show_masks_key(monkeypatch):
    monkeypatch.setattr(
        "boarddiff.cli.load_ai_settings",
        lambda: AiConfig(
            base_url="http://x/v1",
            model="m",
            api_key="sk-1234567890",
            provider="custom",
        ),
    )
    result = runner.invoke(app, ["config", "show"])
    assert result.exit_code == 0
    assert "sk-****7890" in result.stdout
    assert "123456" not in result.stdout


def test_config_test_reports_success(monkeypatch):
    monkeypatch.setattr(
        "boarddiff.cli.load_ai_settings",
        lambda: AiConfig(base_url="http://x/v1", model="m"),
    )
    monkeypatch.setattr("boarddiff.cli.test_connection", lambda config: 0.12)
    result = runner.invoke(app, ["config", "test"])
    assert result.exit_code == 0
    assert "连接成功" in result.stdout


def test_config_init_saves_user_config(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    monkeypatch.setattr("boarddiff.cli.user_config_path", lambda: target)
    monkeypatch.setattr("boarddiff.cli.test_connection", lambda config: 0.12)
    result = runner.invoke(
        app,
        ["config", "init"],
        input="1\n\n\n1\n",
    )
    assert result.exit_code == 0
    assert target.exists()
    payload = target.read_text(encoding="utf-8")
    assert "deepseek" in payload
