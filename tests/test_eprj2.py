import base64
import gzip
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from boarddiff.eprj2 import extract_eprj2
from boarddiff.errors import BoarddiffError
from boarddiff.project import load_project
from boarddiff.cli import app
from typer.testing import CliRunner

FIXTURES = Path(__file__).parent / "fixtures" / "basic"


def _encoded(text: str) -> str:
    return "base64" + base64.b64encode(gzip.compress(text.encode("utf-8"))).decode()


def _make_eprj2(path: Path) -> None:
    sch = (FIXTURES / "sch" / "SCH_1.esch2").read_text(encoding="utf-8")
    pcb = (FIXTURES / "pcb" / "PCB.epcb2").read_text(encoding="utf-8")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE projects (uuid TEXT, name TEXT)")
    con.execute("INSERT INTO projects VALUES ('p1', 'Demo')")
    con.execute(
        """
        CREATE TABLE documents (
            uuid TEXT, title TEXT, display_title TEXT, description TEXT,
            docType INTEGER, dataStr TEXT, schematic_uuid TEXT, project_uuid TEXT
        )
        """
    )
    con.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("s1", "SCH_1", "SCH_1", "", 1, _encoded(sch), "", "p1"),
    )
    con.execute(
        "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("b1", "PCB", "PCB", "", 3, _encoded(pcb), "", "p1"),
    )
    con.commit()
    con.close()


def _make_encrypted_eprj2(path: Path) -> None:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE projects (uuid TEXT, name TEXT)")
    con.execute("INSERT INTO projects VALUES ('project1', 'Demo')")
    con.execute(
        """
        CREATE TABLE documents (
            uuid TEXT, title TEXT, display_title TEXT, description TEXT,
            docType INTEGER, dataStr TEXT, schematic_uuid TEXT, project_uuid TEXT
        )
        """
    )
    con.commit()
    con.close()


def _write_exported_epro2(path: Path) -> None:
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1}||'
            '{"docType":"BOARD","uuid":"b1","version":"1","updateTime":1}|',
            '{"type":"META","ticket":2,"id":"META"}||'
            '{"title":"Board1","zIndex":1}|',
            '{"type":"DOCHEAD","ticket":3}||'
            '{"docType":"SCH","uuid":"s1","version":"2","updateTime":2}|',
            '{"type":"META","ticket":4,"id":"META"}||'
            '{"title":"MainSch","board":"b1","zIndex":null}|',
            '{"type":"DOCHEAD","ticket":5}||'
            '{"docType":"SCH_PAGE","uuid":"page1","version":"3","updateTime":3}|',
            '{"type":"META","ticket":6,"id":"META"}||'
            '{"title":"Page1","schematic":"s1","zIndex":1}|',
            '{"type":"DOCHEAD","ticket":7}||'
            '{"docType":"PCB","uuid":"pcb1","version":"4","updateTime":4}|',
            '{"type":"META","ticket":8,"id":"META"}||'
            '{"title":"MainPCB","board":"b1","parent":"","zIndex":null}|',
        ]
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Demo.epru", epru)


def test_extract_eprj2_writes_eprj3_folder(tmp_path):
    db = tmp_path / "Demo.eprj2"
    _make_eprj2(db)

    target = extract_eprj2(db, out_root=tmp_path / "converted")

    assert (target / "Demo.eprj3").is_file()
    manifest = json.loads((target / "Demo.eprj3").read_text(encoding="utf-8"))
    assert manifest["name"] == "Demo"
    assert manifest["format"] == "folder"
    assert (target / "sch" / "SCH_1.esch2").is_file()
    assert (target / "pcb" / "PCB.epcb2").is_file()

    project = load_project(target)
    assert project.name == "Demo"
    assert project.schematics["SCH_1"].components


def test_extract_invalid_eprj2_raises(tmp_path):
    bad = tmp_path / "bad.eprj2"
    bad.write_text("not sqlite", encoding="utf-8")
    with pytest.raises(BoarddiffError, match="无法读取"):
        extract_eprj2(bad, out_root=tmp_path / "converted")


def test_extract_command_converts_eprj2(tmp_path, monkeypatch):
    db = tmp_path / "Demo.eprj2"
    _make_eprj2(db)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        app,
        ["extract", "1", "--out", str(tmp_path / "converted")],
    )
    assert result.exit_code == 0
    assert "已生成 .eprj3" in result.stdout
    assert (tmp_path / "converted" / "Demo.eprj3").is_file()


def test_extract_eprj2_command_converts_direct_file(tmp_path):
    db = tmp_path / "Demo.eprj2"
    _make_eprj2(db)
    result = CliRunner().invoke(
        app,
        ["extract-eprj2", str(db), "--out", str(tmp_path / "direct")],
    )
    assert result.exit_code == 0
    assert "正在读取 .eprj2" in result.stdout
    assert "已从 .eprj2 提取 .eprj3" in result.stdout
    assert "原理图" in result.stdout
    assert (tmp_path / "direct" / "Demo.eprj3").is_file()


def test_encrypted_eprj2_falls_back_to_jlceda_export(tmp_path, monkeypatch):
    db = tmp_path / "Demo.eprj2"
    _make_encrypted_eprj2(db)

    def fake_export(session_id, destination, *, name="", project_uuid=""):
        assert session_id == "session-1"
        assert project_uuid == "project1"
        _write_exported_epro2(Path(destination))
        return Path(destination)

    monkeypatch.setattr("boarddiff.eprj2.find_lceda_pro", lambda: Path("lceda-pro"))
    monkeypatch.setattr(
        "boarddiff.eprj2.open_project",
        lambda source, headless=True: {"sessionId": "session-1"},
    )
    monkeypatch.setattr("boarddiff.eprj2.export_project_epro2", fake_export)
    monkeypatch.setattr("boarddiff.eprj2.close_session", lambda session_id: None)

    target = extract_eprj2(db, out_root=tmp_path / "converted")

    assert (target / "Demo.eprj3").is_file()
    manifest = json.loads((target / "Demo.eprj3").read_text(encoding="utf-8"))
    assert manifest["uuid"] == "project1"
    assert manifest["profile"]["schematics"]["s1"]["board"] == "b1"
    assert (target / "sch" / "MainSch" / "Page1.esch2").is_file()
    assert (target / "pcb" / "MainPCB.epcb2").is_file()
