from boarddiff.diff import Change, ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.model import Component, Project, Schematic
from boarddiff.report import render_markdown, render_terminal
from boarddiff.risk import analyze


def test_r1_power_cap_removed():
    old = Project("P")
    new = Project("P")
    removed = Component(
        designator="C10", lcsc="C14663", device_name="0.1uF", footprint="C0603"
    )
    result = DiffResult(
        components=ComponentDiff(removed=[removed]), nets=NetDiff(), pcb=PcbDiff()
    )
    findings = analyze(result, old, new)
    assert any(f.rule == "R1" and "C10" in f.designators for f in findings)


def test_r1_no_false_positive():
    result = DiffResult(
        components=ComponentDiff(
            removed=[Component(designator="U1", device_name="buffer")]
        ),
        nets=NetDiff(),
        pcb=PcbDiff(),
    )
    assert analyze(result, Project("P"), Project("P")) == []

    result = DiffResult(
        components=ComponentDiff(
            removed=[Component(designator="U2", device_name="capture")]
        ),
        nets=NetDiff(),
        pcb=PcbDiff(),
    )
    assert analyze(result, Project("P"), Project("P")) == []


def test_r2_footprint_changed():
    change = Change(
        kind="modified", designator="R1", fields={"footprint": ("R0805", "R0603")}
    )
    result = DiffResult(
        components=ComponentDiff(modified=[change]), nets=NetDiff(), pcb=PcbDiff()
    )
    findings = analyze(result, Project("P"), Project("P"))
    assert any(f.rule == "R2" for f in findings)


def test_no_findings_when_nothing_changed():
    result = DiffResult(
        components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff()
    )
    assert analyze(result, Project("P"), Project("P")) == []


def test_r3_net_pins_removed():
    result = DiffResult(
        components=ComponentDiff(),
        nets=NetDiff(
            modified=[
                {
                    "name": "VCC",
                    "pins_added": [],
                    "pins_removed": [("C1", "1")],
                }
            ]
        ),
        pcb=PcbDiff(),
    )
    findings = analyze(result, Project("P"), Project("P"))
    assert any(f.rule == "R3" and "VCC" in f.designators for f in findings)


def test_r4_duplicate_designator():
    schematic = Schematic(
        name="s1",
        components=[Component(designator="C1"), Component(designator="C1")],
    )
    new = Project("P", schematics={"s1": schematic})
    result = DiffResult(
        components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff()
    )
    findings = analyze(result, Project("P"), new)
    assert any(f.rule == "R4" and "C1" in f.designators for f in findings)


def test_r5_param_replaced():
    change = Change(
        kind="modified", designator="C1", fields={"lcsc": ("C123", "C456")}
    )
    result = DiffResult(
        components=ComponentDiff(modified=[change]), nets=NetDiff(), pcb=PcbDiff()
    )
    findings = analyze(result, Project("P"), Project("P"))
    assert any(f.rule == "R5" and "C1" in f.designators for f in findings)


def test_render_terminal_risk_section():
    result = DiffResult(
        components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff()
    )
    text = render_terminal(result)
    assert "风险提示" in text and "无" in text


def test_render_markdown_risk_section():
    result = DiffResult(
        components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff()
    )
    md = render_markdown(result)
    assert "风险提示" in md and "无" in md
