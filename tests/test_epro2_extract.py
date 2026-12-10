import subprocess
import sys
import zipfile
import os
from pathlib import Path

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
