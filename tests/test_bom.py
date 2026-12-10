from boarddiff.bom import build_bom, diff_bom
from boarddiff.model import Component, Project, Schematic


def test_diff_bom_modified():
    old = {"R1": {"lcsc": "C25804", "device_name": "10k", "footprint": "R0805"}}
    new = {"R1": {"lcsc": "C25804", "device_name": "10k", "footprint": "R0603"}}
    rows = diff_bom(old, new)
    assert rows[0]["change"] == "modified"
    assert rows[0]["fields"]["footprint"] == ("R0805", "R0603")
