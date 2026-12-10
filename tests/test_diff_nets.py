from boarddiff.diff import diff_nets
from boarddiff.model import Net


def test_net_added_and_removed():
    d = diff_nets(
        [Net("VCC", [("R1", "1")])],
        [Net("VCC", [("R1", "1")]), Net("GND", [("R1", "2")])],
    )
    assert d.added == ["GND"]
    d2 = diff_nets([Net("VCC", []), Net("GND", [])], [Net("VCC", [])])
    assert d2.removed == ["GND"]


def test_pin_changes():
    old = [Net("VCC", [("R1", "1"), ("C1", "1")])]
    new = [Net("VCC", [("C1", "1")])]
    d = diff_nets(old, new)
    assert d.modified[0]["name"] == "VCC"
    assert d.modified[0]["pins_removed"] == [("R1", "1")]
