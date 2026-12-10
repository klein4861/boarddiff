from boarddiff.diff import diff_pcb
from boarddiff.model import Pcb, Track, Via


def test_track_via_counts():
    old = Pcb(tracks=[Track("VCC", 1, 0.254, 0, 0, 100, 0)], vias=[Via("VCC", 100, 0, 0.6, 0.3)])
    new = Pcb(tracks=[], vias=[Via("VCC", 100, 0, 0.6, 0.3)])
    d = diff_pcb(old, new)
    assert (d.tracks_removed, d.tracks_added) == (1, 0)
    assert d.vias_added == 0
    assert d.net_stats["VCC"] == (0, 1)


def test_none_pcb():
    d = diff_pcb(None, None)
    assert d.tracks_added == 0
