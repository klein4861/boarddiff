import json
import subprocess
from pathlib import Path

import pytest

from boarddiff.errors import BoarddiffError
from boarddiff.lceda import _parse_payload, open_hint, open_project, project_file


def test_project_file_resolves_eprj3_directory(tmp_path):
    manifest = tmp_path / "demo.eprj3"
    manifest.write_text("{}", encoding="utf-8")
    assert project_file(tmp_path) == manifest


def test_project_file_rejects_unsupported_file(tmp_path):
    other = tmp_path / "demo.txt"
    other.write_text("x", encoding="utf-8")
    with pytest.raises(BoarddiffError, match="不支持"):
        project_file(other)


def test_parse_payload_ignores_log_lines():
    text = 'log line\n{"ok":true,"value":{"sessionId":"s1"}}\n'
    assert _parse_payload(text) == {"ok": True, "value": {"sessionId": "s1"}}


def test_open_hint_explains_package_and_folder_sync():
    package = open_hint({"sessionId": "s1", "path": "demo.epro2"})
    folder = open_hint({"sessionId": "s2", "path": "demo.eprj3"})
    assert "打包工程" in package
    assert "自动更新" in folder


def test_open_project_returns_session(monkeypatch, tmp_path):
    manifest = tmp_path / "demo.eprj3"
    manifest.write_text("{}", encoding="utf-8")
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "ok": True,
                    "value": {
                        "sessionId": "session-1",
                        "path": str(manifest),
                        "headless": True,
                    },
                }
            ),
            stderr="",
        )

    monkeypatch.setattr("boarddiff.lceda.find_lceda_pro", lambda: Path("lceda-pro"))
    monkeypatch.setattr("boarddiff.lceda.subprocess.run", fake_run)

    result = open_project(manifest, headless=True)

    assert result["sessionId"] == "session-1"
    assert calls[0][-1] == "true"
    assert str(manifest) in calls[0]


def test_open_project_reports_cli_error(monkeypatch, tmp_path):
    manifest = tmp_path / "demo.eprj3"
    manifest.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("boarddiff.lceda.find_lceda_pro", lambda: Path("lceda-pro"))
    monkeypatch.setattr(
        "boarddiff.lceda.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0],
            1,
            stdout=json.dumps(
                {
                    "ok": False,
                    "error": {"code": "INVALID_ARGS", "message": "bad path"},
                }
            ),
            stderr="",
        ),
    )
    with pytest.raises(BoarddiffError, match="INVALID_ARGS"):
        open_project(manifest)
