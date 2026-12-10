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
