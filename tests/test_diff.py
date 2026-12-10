from boarddiff.diff import diff_components
from boarddiff.model import Component


def c(des, lcsc="C1", dev="R0805", fp="R0805"):
    return Component(designator=des, lcsc=lcsc, device_name=dev, footprint=fp, page="S1")


def test_added_removed():
    d = diff_components([c("R1")], [c("R1"), c("C1", lcsc="C2", dev="CAP")])
    assert d.added[0].designator == "C1"
    d2 = diff_components([c("R1"), c("C1")], [c("R1")])
    assert d2.removed[0].designator == "C1"


def test_modified_fields():
    old = c("R1", lcsc="C25804")
    new = c("R1", lcsc="C25804", dev="R0603", fp="R0603")
    d = diff_components([old], [new])
    assert len(d.modified) == 1
    assert d.modified[0].fields["device_name"] == ("R0805", "R0603")
