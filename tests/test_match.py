from boarddiff.match import match_components
from boarddiff.model import Component


def c(des="R1", lcsc="", x=0, y=0, uuid=""):
    return Component(
        designator=des, lcsc=lcsc, page="S1", attrs={"x": x, "y": y}, uuid=uuid
    )


def test_match_by_designator():
    pairs = match_components([c("R1", "C25804", 100, 100)], [c("R1", "C25804", 100, 100)])
    assert len(pairs) == 1 and pairs[0].method == "designator"


def test_match_fallback_lcsc_when_renamed():
    pairs = match_components([c("R1", "C25804", 100, 100)], [c("R2", "C25804", 100, 100)])
    assert pairs[0].method == "lcsc" and pairs[0].old == 0 and pairs[0].new == 0


def test_match_fallback_uuid_when_renamed():
    pairs = match_components(
        [c("R1", "", 100, 100, uuid="d001")],
        [c("R2", "", 100, 100, uuid="d001")],
    )
    assert pairs[0].method == "lcsc" and pairs[0].old == 0 and pairs[0].new == 0


def test_match_fallback_position():
    pairs = match_components([c("R1", "", 100, 100)], [c("R9", "", 110, 105)])
    assert pairs[0].method == "position"


def test_added_and_removed():
    pairs = match_components([c("R1")], [c("R1"), c("C1")])
    methods = {p.method for p in pairs}
    assert "unmatched" in methods
