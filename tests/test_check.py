from pathlib import Path

import pytest

from boarddiff.check import _parse_drc_passed, run_checks, run_editor_check
from boarddiff.errors import BoarddiffError
from boarddiff.model import Component, Net, Project, Schematic


def test_c1_single_pin_net():
    sch = Schematic("S1", components=[], nets=[Net("VCC", [("R1", "1")])])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C1" for f in findings)


def test_c2_duplicate_designator():
    sch = Schematic("S1", components=[Component("R1"), Component("R1")])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C2" for f in findings)


def test_c3_invalid_net_name():
    sch = Schematic("S1", components=[], nets=[Net("A B", [("R1", "1")])])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C3" for f in findings)


def test_c4_missing_lcsc():
    sch = Schematic("S1", components=[Component("R1", lcsc="")])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C4" for f in findings)


def test_run_checks_does_not_emit_c5():
    sch = Schematic("S1", components=[Component("R1")], nets=[Net("VCC", [("R1", "1")])])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert all(f.code != "C5" for f in findings)


def test_c1_filtered_by_changed():
    sch = Schematic("S1", components=[], nets=[Net("VCC", [("R1", "1")])])
    project = Project("P", schematics={"S1": sch})
    assert run_checks(project, ["R9"]) == []


def test_changed_with_page_prefix_matches():
    sch = Schematic("S1", components=[Component("R1", lcsc="")])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["S1:R1"])
    assert any(f.code == "C4" for f in findings)


def test_c5_editor_unavailable_raises():
    with pytest.raises(BoarddiffError, match="--with-editor"):
        run_editor_check(Path("."), lceda_pro="boarddiff-no-such-editor")


def test_c5_parse_drc_passed():
    assert _parse_drc_passed(True) is True
    assert _parse_drc_passed(False) is False
    assert _parse_drc_passed("true") is True
    assert _parse_drc_passed("false") is False
    assert _parse_drc_passed("0") is False
    assert _parse_drc_passed("no") is False
    assert _parse_drc_passed("anything else") is True
