from boarddiff.diff import diff_projects
from boarddiff.model import Pcb, Project


def test_pcb_file_changes_use_real_names():
    old = Project("old", pcb=Pcb(), pcb_files=["pcb/PCB.epcb2"])
    new = Project("new", pcb=Pcb(), pcb_files=["pcb/MainBoard.epcb2"])
    result = diff_projects(old, new)
    assert "pcb/PCB.epcb2" in result.files_removed
    assert "pcb/MainBoard.epcb2" in result.files_added
