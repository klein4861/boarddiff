import subprocess
import sys
import zipfile
import os
import json
from pathlib import Path
from boarddiff.epro2 import extract_pcb, extract_project, list_pcbs
from boarddiff.cli import app
from typer.testing import CliRunner

SCRIPT = Path(__file__).parents[1] / "scripts" / "epro2_pcb_extract.py"


def test_list_pcbs_shows_uuid_tracks_and_status(tmp_path):
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1,"id":"d1"}||{"docType":"PCB","uuid":"p1","title":"板A"}|',
            '{"type":"LINE","ticket":2,"id":"l1"}||{"netName":"GND"}|',
            '{"type":"LINE","ticket":3,"id":"l2"}||{"netName":"VCC"}|',
            '{"type":"DOCHEAD","ticket":4,"id":"d2"}||{"docType":"PCB","uuid":"p2","title":"旧板"}|',
            '{"type":"DELETE_DOC","ticket":5,"id":"x"}||{"isDelete":true}|',
        ]
    )
    archive = tmp_path / "demo.epro2"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo.epru", epru)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(archive), "--list"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )

    assert result.returncode == 0, result.stderr
    assert "p1" in result.stdout
    assert "板A" in result.stdout
    assert "2 条走线" in result.stdout
    assert "可对比" in result.stdout
    assert "p2" in result.stdout
    assert "已删除/空" in result.stdout


def test_epro2_module_lists_and_extracts_pcb(tmp_path):
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1,"id":"d1"}||{"docType":"PCB","uuid":"p1","title":"板A"}|',
            '{"type":"LINE","ticket":2,"id":"l1"}||{"netName":"GND"}|',
            '{"type":"LINE","ticket":3,"id":"l2"}||{"netName":"VCC"}|',
        ]
    )
    archive = tmp_path / "demo.epro2"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo.epru", epru)

    docs = list_pcbs(archive)
    assert len(docs) == 1
    assert docs[0].uuid == "p1"
    assert docs[0].tracks == 2

    rows, tracks, target = extract_pcb(archive, "p1", "pcbA", tmp_path / "out")
    assert rows == 2
    assert tracks == 2
    assert (target / "pcb" / "pcbA.epcb2").is_file()
    pcb_text = (target / "pcb" / "pcbA.epcb2").read_text(encoding="utf-8")
    assert pcb_text.startswith('{"type":"DOCHEAD"')
    assert (target / "boarddiff.json").is_file()
    manifest = json.loads((target / "pcbA.eprj3").read_text(encoding="utf-8"))
    assert manifest["name"] == "pcbA"
    assert manifest["format"] == "folder"

    rows2, tracks2, target2 = extract_pcb(
        archive, "p1", "pcbA", tmp_path / "out"
    )
    assert (rows2, tracks2, target2) == (rows, tracks, target)


def test_extract_epro2_auto_names_and_appears_in_projects(tmp_path, monkeypatch):
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1,"id":"d1"}||{"docType":"PCB","uuid":"p1","title":"板A"}|',
            '{"type":"LINE","ticket":2,"id":"l1"}||{"netName":"GND"}|',
        ]
    )
    archive = tmp_path / "demo.epro2"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo.epru", epru)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        app,
        ["extract", "1", "--uuid", "p1", "--out", "tmp_compare"],
    )

    assert result.exit_code == 0
    assert "自动命名：pcbA" in result.stdout
    assert "已加入工程列表" in result.stdout
    assert (tmp_path / "tmp_compare" / "pcbA" / "pcbA.eprj3").is_file()


def test_extract_full_project_uses_official_folder_layout(tmp_path):
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1}||'
            '{"docType":"BOARD","uuid":"b1","version":"1","updateTime":1,'
            '"user":{"uuid":"u1"}}|',
            '{"type":"META","ticket":2,"id":"META"}||'
            '{"title":"Board1","zIndex":1}|',
            '{"type":"DOCHEAD","ticket":3}||'
            '{"docType":"SCH","uuid":"s1","version":"2","updateTime":2,'
            '"user":{"uuid":"u1"}}|',
            '{"type":"META","ticket":4,"id":"META"}||'
            '{"title":"MainSch","board":"b1","zIndex":null}|',
            '{"type":"DOCHEAD","ticket":5}||'
            '{"docType":"SCH_PAGE","uuid":"p1","version":"3","updateTime":3,'
            '"user":{"uuid":"u1"}}|',
            '{"type":"META","ticket":6,"id":"META"}||'
            '{"title":"Page1","schematic":"s1","zIndex":1}|',
            '{"type":"COMPONENT","ticket":7,"id":"c1"}||'
            '{"attrs":{"DeviceName":"{\\"uuid\\":\\"d1\\"}"}}|',
            '{"type":"DOCHEAD","ticket":8}||'
            '{"docType":"PCB","uuid":"pcb1","version":"4","updateTime":4,'
            '"user":{"uuid":"u1"}}|',
            '{"type":"META","ticket":9,"id":"META"}||'
            '{"title":"MainPCB","board":"b1","parent":"","zIndex":null}|',
            '{"type":"DOCHEAD","ticket":10}||'
            '{"docType":"PANEL","uuid":"n1","version":"5","updateTime":5,'
            '"user":{"uuid":"u1"}}|',
            '{"type":"META","ticket":11,"id":"META"}||'
            '{"title":"Panel1","zIndex":null}|',
        ]
    )
    archive = tmp_path / "demo.epro2"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo.epru", epru)

    sch_count, pcb_count, target = extract_project(
        archive,
        tmp_path / "out",
        name="Demo",
        uuid="project1",
    )

    assert (sch_count, pcb_count) == (1, 1)
    assert (target / "sch" / "MainSch" / "Page1.esch2").is_file()
    assert (target / "sch" / "MainSch" / "MainSch.ecfg").is_file()
    assert (target / "pcb" / "MainPCB.epcb2").is_file()
    assert (target / "panel" / "Panel1.epan2").is_file()

    manifest = json.loads((target / "Demo.eprj3").read_text(encoding="utf-8"))
    assert manifest["uuid"] == "project1"
    profile = manifest["profile"]
    assert profile["boards"]["b1"]["title"] == "Board1"
    assert profile["schematics"]["s1"]["board"] == "b1"
    assert profile["sheets"]["p1"]["schematic_uuid"] == "s1"
    assert profile["pcbs"]["pcb1"]["title"] == "MainPCB"

    again = extract_project(archive, tmp_path / "out", name="Demo")
    assert again == (1, 1, target)


def test_extract_full_cli_command(tmp_path, monkeypatch):
    epru = "\n".join(
        [
            '{"type":"DOCHEAD","ticket":1}||'
            '{"docType":"SCH","uuid":"s1","version":"1","updateTime":1}|',
            '{"type":"META","ticket":2,"id":"META"}||'
            '{"title":"MainSch","board":"","zIndex":null}|',
            '{"type":"DOCHEAD","ticket":3}||'
            '{"docType":"PCB","uuid":"pcb1","version":"2","updateTime":2}|',
            '{"type":"META","ticket":4,"id":"META"}||'
            '{"title":"MainPCB","board":"","parent":"","zIndex":null}|',
        ]
    )
    archive = tmp_path / "demo.epro2"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo.epru", epru)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        app,
        ["extract", "1", "--full", "--out", "dist"],
    )

    assert result.exit_code == 0, result.stdout
    assert "已提取整工程" in result.stdout
    assert (tmp_path / "dist" / "demo" / "pcb" / "MainPCB.epcb2").is_file()
