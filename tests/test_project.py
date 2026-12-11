from pathlib import Path

import pytest

from boarddiff.project import load_project

FIXTURE = Path(__file__).parent / "fixtures" / "basic"


def test_load_project_components():
    project = load_project(FIXTURE)
    assert project.name == "Basic"
    sch = project.schematics["SCH_1"]
    by_des = {c.designator: c for c in sch.components}
    assert set(by_des) == {"R1", "C1"}
    assert by_des["R1"].lcsc == "C25804"


def test_load_project_nets():
    project = load_project(FIXTURE)
    nets = {n.name: n for n in project.schematics["SCH_1"].nets}
    assert "VCC" in nets


def test_load_project_net_pins_approximate():
    project = load_project(FIXTURE)
    nets = {n.name: n for n in project.schematics["SCH_1"].nets}
    assert set(nets["VCC"].pins) == {("R1", "?"), ("C1", "?")}


def test_load_project_pcb_units_mm():
    project = load_project(FIXTURE)
    assert project.pcb is not None
    track = project.pcb.tracks[0]
    assert track.width_mm == pytest.approx(10 * 0.0254, abs=1e-6)  # 10 mil
    assert project.pcb.vias[0].dia_mm == pytest.approx(24 * 0.0254, abs=1e-6)


def test_load_project_pcb_files():
    project = load_project(FIXTURE)
    assert project.pcb_files == ["pcb/PCB.epcb2"]


def test_load_project_line_group_assigned_to_wire():
    project = load_project(FIXTURE)
    sch = project.schematics["SCH_1"]
    lines = sch._lines_by_wire["w001"]
    assert len(lines) == 1
    assert lines[0].payload["lineGroup"] == "w001"
    assert lines[0].payload["startX"] == 120


def test_load_project_accepts_real_via_fields(tmp_path):
    root = tmp_path / "RealVia"
    root.mkdir()
    (root / "RealVia.eprj3").write_text(
        '{"type":"META","ticket":1,"id":"META"}||{"name":"RealVia","version":"3.0"}|' + "\n",
        encoding="utf-8",
    )
    pcb_dir = root / "pcb"
    pcb_dir.mkdir()
    (pcb_dir / "PCB.epcb2").write_text(
        '{"type":"VIA","ticket":2,"id":"v1"}||{"netName":"+5V","centerX":118.1205,"centerY":-3818.9252,"holeDiameter":118.1102,"viaDiameter":157.4803}|' + "\n",
        encoding="utf-8",
    )
    project = load_project(root)
    via = project.pcb.vias[0]
    assert via.x > 0
    assert via.y < 0
    assert via.dia_mm > 0
    assert via.hole_mm > 0


def test_load_project_reads_pcb_components(tmp_path):
    root = tmp_path / "PcbComponents"
    root.mkdir()
    (root / "PcbComponents.eprj3").write_text("{}", encoding="utf-8")
    pcb_dir = root / "pcb"
    pcb_dir.mkdir()
    (pcb_dir / "PCB.epcb2").write_text(
        "\n".join(
            [
                '{"type":"COMPONENT","ticket":1,"id":"c1"}||'
                '{"x":100,"y":200,"angle":0}|',
                '{"type":"ATTR","ticket":2,"id":"a1"}||'
                '{"parentId":"c1","key":"Designator","value":"C7"}|',
                '{"type":"ATTR","ticket":3,"id":"a2"}||'
                '{"parentId":"c1","key":"Device","value":"dev1"}|',
                '{"type":"ATTR","ticket":4,"id":"a3"}||'
                '{"parentId":"c1","key":"Footprint","value":"fp1"}|',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    project = load_project(root)
    component = project.pcb.components[0]
    assert component.designator == "C7"
    assert component.device_name == "dev1"
    assert component.footprint == "fp1"
    assert component.attrs["x"] == 100
